#!/usr/bin/env python3
"""Analyze ColdReadBench results: ITT summaries, case-clustered 95% CIs, Monte Carlo paired sign-flip tests, and pass^2."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


def paired_sign_flip_p(diffs: list[float], *, resamples: int = 50000, seed: int = 20261224) -> float:
    if not diffs:
        return 1.0
    obs = abs(statistics.mean(diffs))
    if obs == 0.0:
        return 1.0
    rng = random.Random(seed)
    ge = sum(
        1
        for _ in range(resamples)
        if abs(statistics.mean(d if rng.random() < 0.5 else -d for d in diffs)) >= obs
    )
    return (ge + 1) / float(resamples + 1)


def bootstrap_ci95(values: list[float], *, resamples: int = 10000, seed: int = 20261224) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(math.fsum(rng.choices(values, k=n)) / n for _ in range(resamples))
    return (round(means[int(0.025 * resamples)], 4), round(means[int(0.975 * resamples)], 4))


from src.calibrate import rogan_gladen_corrected_rate


def _is_cold_pass(g: dict[str, Any]) -> bool:
    if g.get("status") != "ok":
        return False
    if "axis2_cold_read" in g:
        return bool(g["axis2_cold_read"].get("cold_read_pass"))
    return bool(g.get("axis2_leaks", {}).get("leak_free_major"))


def analyze_dir(scores_dir: Path, *, judge_tpr: float = 0.857, judge_tnr: float = 0.750) -> dict[str, Any]:
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(scores_dir.glob("*.json"))]
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)

    summary: dict[str, Any] = {"by_model": {}, "pairwise": {}}
    case_means: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))

    for model, items in sorted(by_model.items()):
        by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_wf: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in items:
            by_case[it["case_id"]].append(it)
            by_wf[it["workflow"]].append(it)

        exam_vals = []
        cold_pass_vals = []
        faithful_vals = []
        budget_vals = []
        all_pass_vals = []
        invalid_n = sum(1 for it in items if it.get("status") != "ok")

        for cid, group in sorted(by_case.items()):
            e_m = statistics.mean(g["axis1_exam"].get("exam_acc", 0.0) if g["status"] == "ok" else 0.0 for g in group)
            cp_m = statistics.mean(1.0 if _is_cold_pass(g) else 0.0 for g in group)
            fa_m = statistics.mean(1.0 if (g["status"] == "ok" and g["axis3_guardrails"].get("faithful")) else 0.0 for g in group)
            bu_m = statistics.mean(1.0 if (g["status"] == "ok" and g["axis3_guardrails"].get("in_budget")) else 0.0 for g in group)
            ap_m = statistics.mean(
                1.0 if (_is_cold_pass(g) and g["axis3_guardrails"].get("faithful") and g["axis3_guardrails"].get("in_budget")) else 0.0
                for g in group
            )
            case_means[model]["exam_acc"][cid] = e_m
            case_means[model]["cold_read_pass"][cid] = cp_m
            case_means[model]["strict_pass"][cid] = ap_m
            exam_vals.append(e_m)
            cold_pass_vals.append(cp_m)
            faithful_vals.append(fa_m)
            budget_vals.append(bu_m)
            all_pass_vals.append(ap_m)

        pass2_cold = sum(
            1 for grp in by_case.values() if len(grp) >= 2 and all(_is_cold_pass(g) for g in grp)
        ) / max(len(by_case), 1)

        wf_breakdown = {
            wf: {
                "cold_read_pass": round(statistics.mean(1.0 if _is_cold_pass(x) else 0.0 for x in grp), 4),
                "exam_acc": round(statistics.mean(x["axis1_exam"].get("exam_acc", 0.0) if x["status"] == "ok" else 0.0 for x in grp), 4),
            }
            for wf, grp in sorted(by_wf.items())
        }

        obs_pass = statistics.mean(cold_pass_vals)
        rg_fail = rogan_gladen_corrected_rate(1.0 - obs_pass, judge_tpr, judge_tnr)
        rg_pass = round(1.0 - rg_fail, 4)

        summary["by_model"][model] = {
            "n_runs": len(items),
            "n_cases": len(by_case),
            "invalid_rate": round(invalid_n / max(len(items), 1), 4),
            "cold_read_pass": round(obs_pass, 4),
            "cold_read_pass_ci95": list(bootstrap_ci95(cold_pass_vals)),
            "cold_read_pass_rg_corrected": rg_pass,
            "cold_read_pass2": round(pass2_cold, 4),
            "strict_pass": round(statistics.mean(all_pass_vals), 4),
            "exam_acc": round(statistics.mean(exam_vals), 4),
            "exam_acc_ci95": list(bootstrap_ci95(exam_vals)),
            "faithful_rate": round(statistics.mean(faithful_vals), 4),
            "in_budget_rate": round(statistics.mean(budget_vals), 4),
            "by_workflow": wf_breakdown,
        }

    models = sorted(by_model.keys())
    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            ma, mb = models[i], models[j]
            shared = sorted(set(case_means[ma]["cold_read_pass"]) & set(case_means[mb]["cold_read_pass"]))
            if not shared:
                continue
            for metric in ("cold_read_pass", "strict_pass", "exam_acc"):
                diffs = [case_means[ma][metric][c] - case_means[mb][metric][c] for c in shared]
                summary["pairwise"][f"{ma}__vs__{mb}__{metric}"] = {
                    "n_cases": len(shared),
                    "delta": round(statistics.mean(diffs), 4),
                    "ci95": list(bootstrap_ci95(diffs)),
                    "p_sign_flip": round(paired_sign_flip_p(diffs), 4),
                }
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description='Offline analysis for the older single-judge score format. Use src.analyze_panel for the v1 panel.')
    p.add_argument("--scores-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()
    summary = analyze_dir(args.scores_dir)
    for m, s in sorted(summary["by_model"].items(), key=lambda kv: -kv[1]["cold_read_pass"]):
        print(
            f"{m:32s} | COLD_PASS={s['cold_read_pass']:.1%} {s['cold_read_pass_ci95']} (RG={s['cold_read_pass_rg_corrected']:.1%}, pass^2={s['cold_read_pass2']:.1%}) | "
            f"STRICT={s['strict_pass']:.1%} | EXAM={s['exam_acc']:.1%} | FAITH={s['faithful_rate']:.1%} | BUDGET={s['in_budget_rate']:.1%} | INV={s['invalid_rate']:.1%}"
        )
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
