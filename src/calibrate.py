#!/usr/bin/env python3
"""Hamel-style LLM judge validation: Train/Dev/Test split, TPR, TNR, Cohen's kappa, and Rogan-Gladen bias correction.

Follows https://hamel.dev/blog/posts/evals-faq/how-do-i-know-if-i-can-trust-my-automated-eval.html:
- Positive class = failure present (so TPR = recall on actual failures, TNR = pass rate on good outputs).
- Never coerces API errors/invalids into Pass or Fail.
- Computes Rogan-Gladen bias-corrected true failure rate: p_hat = (p_obs + TNR - 1) / (TPR + TNR - 1).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from src.clients import LLMClient, parse_json_object
from src.scorer import score_axis2_causal_leaks, score_axis3_guardrails

ROOT = Path(__file__).resolve().parent.parent


def binary_metrics(y_true_fail: list[bool], y_pred_fail: list[bool]) -> dict[str, float]:
    """Compute TPR (failure recall), TNR (good pass rate), accuracy, and Cohen's kappa."""
    n = len(y_true_fail)
    if n == 0:
        return {"n": 0, "tpr": 0.0, "tnr": 0.0, "accuracy": 0.0, "kappa": 0.0}
    tp = sum(1 for a, b in zip(y_true_fail, y_pred_fail) if a and b)
    tn = sum(1 for a, b in zip(y_true_fail, y_pred_fail) if not a and not b)
    fp = sum(1 for a, b in zip(y_true_fail, y_pred_fail) if not a and b)
    fn = sum(1 for a, b in zip(y_true_fail, y_pred_fail) if a and not b)
    tpr = tp / float(tp + fn) if (tp + fn) else 0.0
    tnr = tn / float(tn + fp) if (tn + fp) else 0.0
    po = (tp + tn) / float(n)
    pe = ((tp + fn) * (tp + fp) + (tn + fp) * (tn + fn)) / float(n * n)
    kappa = (1.0 if po == 1.0 else 0.0) if abs(1.0 - pe) < 1e-9 else (po - pe) / (1.0 - pe)
    return {
        "n": n,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tpr": round(tpr, 4),
        "tnr": round(tnr, 4),
        "accuracy": round(po, 4),
        "kappa": round(kappa, 4),
    }


def cohens_kappa(y_true: list[bool], y_pred: list[bool]) -> float:
    return binary_metrics(y_true, y_pred)["kappa"]


def rogan_gladen_corrected_rate(observed_fail_rate: float, tpr: float, tnr: float) -> float:
    """Estimate true failure prevalence correcting for imperfect judge TPR and TNR."""
    denom = tpr + tnr - 1.0
    if denom <= 1e-6:
        return observed_fail_rate
    raw = (observed_fail_rate + tnr - 1.0) / denom
    return round(min(max(raw, 0.0), 1.0), 4)


async def run_calibration(args: argparse.Namespace) -> int:
    data = json.loads(args.gold.read_text(encoding="utf-8"))
    items = data["items"] if isinstance(data, dict) else data
    if args.split:
        items = [it for it in items if it.get("split", "dev") == args.split]
    client = LLMClient()
    grader_tmpl = (ROOT / "protocol" / "exam_grader_prompt.txt").read_text(encoding="utf-8")

    # Positive class = failure present for all 3 judges (matching Hamel's convention!)
    eq_true: list[bool] = []
    eq_pred: list[bool] = []
    lk_true: list[bool] = []
    lk_pred: list[bool] = []
    fa_true: list[bool] = []
    fa_pred: list[bool] = []
    invalid_count = 0
    details: list[dict[str, Any]] = []

    for it in items:
        kind = it["kind"]
        if kind == "exam_grader":
            prompt = grader_tmpl.format(
                question=it["question"],
                gold_answer=it["gold_answer"],
                reader_answer=it["reader_answer"],
            )
            res = await client.complete(model=args.grader_model, messages=[{"role": "user", "content": prompt}], max_tokens=1024)
            if res.status == "invalid":
                invalid_count += 1
                details.append({"id": it["id"], "kind": kind, "status": "invalid", "error": res.error})
                continue
            pred_correct = bool(parse_json_object(res.text).get("correct", False))
            # Positive = failure (incorrect)
            eq_true.append(not bool(it["gold_label"]))
            eq_pred.append(not pred_correct)
            details.append({"id": it["id"], "kind": kind, "status": "ok", "gold_fail": not bool(it["gold_label"]), "pred_fail": not pred_correct})
        elif kind == "leak_judge":
            res = await score_axis2_causal_leaks(
                client=client,
                leak_judge_model=args.leak_judge_model,
                note=it["note"],
                case={
                    "target_reader": it["target_reader"],
                    "max_chunk_words": it.get("max_chunk_words", 120),
                    "insider_traps": it.get("insider_traps", []),
                },
            )
            if res.get("status") != "ok":
                invalid_count += 1
                details.append({"id": it["id"], "kind": kind, "status": "invalid", "error": res.get("error", "")})
                continue
            pred_fail = bool(res.get("major_leak_count", 0) > 0)
            lk_true.append(bool(it["gold_has_major_leak"]))
            lk_pred.append(pred_fail)
            details.append({"id": it["id"], "kind": kind, "status": "ok", "gold_fail": bool(it["gold_has_major_leak"]), "pred_fail": pred_fail, "leaks": res.get("leaks", [])})
        elif kind == "faithfulness":
            res = await score_axis3_guardrails(
                client=client,
                faithfulness_model=args.faithfulness_model,
                note=it["note"],
                case={
                    "word_bounds": [10, 1000],
                    "ground_truth_facts": it["ground_truth_facts"],
                    "transcript": it["transcript"],
                },
            )
            if res.get("status") != "ok":
                invalid_count += 1
                details.append({"id": it["id"], "kind": kind, "status": "invalid", "error": res.get("error", "")})
                continue
            pred_fail = not bool(res.get("faithful", False))
            fa_true.append(not bool(it["gold_faithful"]))
            fa_pred.append(pred_fail)
            details.append({"id": it["id"], "kind": kind, "status": "ok", "gold_fail": not bool(it["gold_faithful"]), "pred_fail": pred_fail, "violations": res.get("violations", [])})

    await client.close()
    if invalid_count > 0:
        print(f"CALIBRATION ABORTED: {invalid_count}/{len(items)} invalid calls (first error: {next((d.get('error') for d in details if d.get('status')=='invalid'), '')})")
        if args.out:
            args.out.write_text(json.dumps({"invalid_count": invalid_count, "details": details}, indent=2), encoding="utf-8")
        return 2

    def summarize(name: str, yt: list[bool], yp: list[bool]) -> tuple[bool, dict[str, Any]]:
        m = binary_metrics(yt, yp)
        passed = m["n"] > 0 and m["tpr"] >= args.min_tpr and m["tnr"] >= args.min_tnr and m["kappa"] >= 0.80
        print(
            f"{name:14s} | n={m['n']:2d} | TPR={m['tpr']:.1%} | TNR={m['tnr']:.1%} | "
            f"acc={m['accuracy']:.1%} | kappa={m['kappa']:.3f} | gate={'PASS' if passed else 'FAIL'}"
        )
        m["pass"] = passed
        return passed, m

    ok1, s1 = summarize("exam_grader", eq_true, eq_pred)
    ok2, s2 = summarize("leak_judge", lk_true, lk_pred)
    ok3, s3 = summarize("faithfulness", fa_true, fa_pred)
    report = {"summary": {"exam_grader": s1, "leak_judge": s2, "faithfulness": s3}, "details": details}
    if args.out:
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if (ok1 and ok2 and ok3) else 1


def main() -> int:
    p = argparse.ArgumentParser(description='Paid judge checks against the original example set. For the reported human comparison use python3 -S reproduce.py.')
    p.add_argument("--gold", type=Path, default=ROOT / "protocol" / "gold_calibration.json")
    p.add_argument("--split", default="", help="Optional filter: train | dev | test")
    p.add_argument("--min-tpr", type=float, default=0.85)
    p.add_argument("--min-tnr", type=float, default=0.85)
    p.add_argument("--grader-model", default="deepseek/deepseek-v4.1-flash-1214")
    p.add_argument("--leak-judge-model", default="anthropic/claude-fable-5.2")
    p.add_argument("--faithfulness-model", default="deepseek/deepseek-v4.1-flash-1214")
    p.add_argument("--out", type=Path, default=None)
    return asyncio.run(run_calibration(p.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
