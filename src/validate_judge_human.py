#!/usr/bin/env python3
"""Validate candidate binary cold-read judges against human open-coding labels on Train/Dev/Test splits."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from src.calibrate import binary_metrics, rogan_gladen_corrected_rate
from src.clients import LLMClient, parse_json_object

ROOT = Path(__file__).resolve().parent.parent


async def evaluate_models(args: argparse.Namespace) -> None:
    labels = [
        json.loads(ln)
        for ln in args.labels.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    rows = [
        r
        for r in labels
        if r.get("split") == args.split and r.get("verdict") in ("pass", "fail")
    ]
    key = {
        x["blind_id"]: x for x in json.loads(args.blind_key.read_text(encoding="utf-8"))
    }
    cases = {
        c["id"]: c for c in json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    }
    tmpl = args.prompt.read_text(encoding="utf-8")

    notes = (
        {}
        if args.traces_dir
        else {x["key"]: x for x in json.loads(args.notes.read_text(encoding="utf-8"))}
    )
    client = LLMClient()
    all_reports = {}

    for model in args.models:
        y_true_fail: list[bool] = []
        y_pred_fail: list[bool] = []
        details = []
        invalids = 0

        async def eval_row(r: dict) -> tuple[dict, bool, bool | None, str, str]:
            k = key[r["blind_id"]]
            tr = (
                notes[k["key"]]
                if not args.traces_dir
                else json.loads(
                    (args.traces_dir / f"{k['key']}.json").read_text(encoding="utf-8")
                )
            )
            c = cases[r["case_id"]]
            prompt = tmpl.format(target_reader=c["target_reader"], note=tr["note"])
            res = await client.complete(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=6144,
            )
            if res.status != "ok":
                return r, (r["verdict"] == "fail"), None, "", res.error
            obj = parse_json_object(res.text)
            v = str(obj.get("verdict", "")).strip().lower()
            if v not in ("pass", "fail"):
                return (
                    r,
                    (r["verdict"] == "fail"),
                    None,
                    "",
                    f"bad verdict: {res.text[:120]}",
                )
            return (
                r,
                (r["verdict"] == "fail"),
                (v == "fail"),
                str(obj.get("failing_quote", "")),
                str(obj.get("reason", "")),
            )

        outs = await asyncio.gather(*(eval_row(r) for r in rows))
        for r, yt, yp, q, reason in outs:
            if yp is None:
                invalids += 1
                details.append(
                    {"blind_id": r["blind_id"], "status": "invalid", "error": reason}
                )
                continue
            y_true_fail.append(yt)
            y_pred_fail.append(yp)
            details.append(
                {
                    "blind_id": r["blind_id"],
                    "case_id": r["case_id"],
                    "human": "fail" if yt else "pass",
                    "judge": "fail" if yp else "pass",
                    "agree": yt == yp,
                    "human_critique": r.get("critique", ""),
                    "judge_quote": q,
                    "judge_reason": reason,
                }
            )

        m = binary_metrics(y_true_fail, y_pred_fail)
        obs_fail = sum(y_pred_fail) / max(len(y_pred_fail), 1)
        rg = rogan_gladen_corrected_rate(obs_fail, m["tpr"], m["tnr"])
        print(
            f"{model:34s} | split={args.split:4s} (n={m['n']:2d}, inv={invalids}) | "
            f"TPR={m['tpr']:.1%} (fail recall) | TNR={m['tnr']:.1%} (pass rate) | "
            f"acc={m['accuracy']:.1%} | kappa={m['kappa']:.3f} | obs_fail={obs_fail:.1%} -> RG={rg:.1%}"
        )
        for d in details:
            if d.get("status") != "invalid" and not d["agree"]:
                print(
                    f"    DISAGREE {d['blind_id']} ({d['case_id']}): human={d['human']} ({d['human_critique']!r}) vs judge={d['judge']} ({d['judge_reason'][:110]!r})"
                )
        all_reports[model] = {"metrics": m, "invalids": invalids, "details": details}

    await client.close()
    if args.out:
        args.out.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description='Request paid judge votes on separate human-labeled pilot notes. To check the archived votes offline run python3 -S reproduce.py.')
    p.add_argument("--split", choices=["train", "dev", "test"], default="dev")
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument(
        "--prompt", type=Path, default=ROOT / "protocol" / "cold_read_judge_prompt.txt"
    )
    p.add_argument(
        "--labels",
        type=Path,
        default=ROOT / "results" / "open_coding" / "human_labels.jsonl",
    )
    p.add_argument(
        "--blind-key",
        type=Path,
        default=ROOT / "results" / "open_coding" / "blind_key.json",
    )
    p.add_argument(
        "--traces-dir", type=Path, help="Optional directory of separate pilot traces"
    )
    p.add_argument(
        "--notes", type=Path, default=ROOT / "results" / "open_coding" / "notes.json"
    )
    p.add_argument("--cases", type=Path, default=ROOT / "protocol" / "cases.json")
    p.add_argument("--out", type=Path, default=None)
    asyncio.run(evaluate_models(p.parse_args()))


if __name__ == "__main__":
    main()
