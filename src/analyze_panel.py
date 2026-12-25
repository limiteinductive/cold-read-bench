#!/usr/bin/env python3
"""Full ColdReadBench v1 2-vendor panel analyzer (consensus + per-judge sensitivity + Rogan-Gladen + sign-flip)."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from src.analyze import bootstrap_ci95, paired_sign_flip_p
from src.calibrate import rogan_gladen_corrected_rate


def analyze_panel(
    panel_scores_dir: Path,
    *,
    panel_tpr: float = 0.857,
    panel_tnr: float = 0.833,
) -> dict[str, Any]:
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(panel_scores_dir.glob("*.json"))]
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)

    # Inter-judge raw agreement across all ok runs where both primary judges succeeded
    def _j2(panel: dict[str, Any]) -> dict[str, Any]:
        return panel.get("judge2") or panel.get("gemini_4_carbon") or {}

    both_ok = [
        r for r in rows
        if r.get("status") == "ok"
        and r["axis2_panel"].get("fable_5_2", {}).get("status") == "ok"
        and _j2(r["axis2_panel"]).get("status") == "ok"
    ]
    j2_label = next(
        (r["axis2_panel"].get("judge2_name") for r in both_ok if r["axis2_panel"].get("judge2_name")),
        "google/gemini-4-carbon",
    )
    tb_label = next(
        (r["axis2_panel"].get("tiebreaker_name") for r in both_ok if r["axis2_panel"].get("tiebreaker_name")),
        "deepseek/deepseek-v4.1-flash-1214",
    )
    raw_agree = sum(1 for r in both_ok if r["axis2_panel"].get("primary_agree"))
    tiebreaks = sum(1 for r in both_ok if not r["axis2_panel"].get("primary_agree"))

    summary: dict[str, Any] = {
        "total_runs": len(rows),
        "judge2_name": j2_label,
        "tiebreaker_name": tb_label,
        "primary_judge_agreement": {
            "n_both_ok": len(both_ok),
            "agreed": raw_agree,
            "disagreed_tiebroken": tiebreaks,
            "rate": round(raw_agree / max(len(both_ok), 1), 4),
        },
        "by_model": {},
        "pairwise": {},
    }
    case_means: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))

    for model, items in sorted(by_model.items()):
        by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_wf: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in items:
            by_case[it["case_id"]].append(it)
            by_wf[it["workflow"]].append(it)

        cold_vals, strict_vals, exam_vals, faith_vals, budg_vals = [], [], [], [], []
        fable_vals, carbon_vals = [], []
        heatmap: dict[str, list[str]] = {}
        invalid_n = sum(1 for it in items if it.get("status") != "ok")

        for cid, grp in sorted(by_case.items()):
            grp = sorted(grp, key=lambda x: x["rep"])
            cp = statistics.mean(1.0 if (g["status"] == "ok" and g["axis2_panel"].get("consensus_pass")) else 0.0 for g in grp)
            fa = statistics.mean(1.0 if (g["status"] == "ok" and g["axis3_guardrails"].get("faithful")) else 0.0 for g in grp)
            bu = statistics.mean(1.0 if (g["status"] == "ok" and g["axis3_guardrails"].get("in_budget")) else 0.0 for g in grp)
            st = statistics.mean(
                1.0 if (
                    g["status"] == "ok"
                    and g["axis2_panel"].get("consensus_pass")
                    and g["axis3_guardrails"].get("faithful")
                    and g["axis3_guardrails"].get("in_budget")
                ) else 0.0
                for g in grp
            )
            ex = statistics.mean(g["axis1_exam"].get("exam_acc", 0.0) if g["status"] == "ok" else 0.0 for g in grp)
            fb = statistics.mean(1.0 if (g["status"] == "ok" and g["axis2_panel"].get("fable_5_2", {}).get("cold_read_pass")) else 0.0 for g in grp)
            cb = statistics.mean(1.0 if (g["status"] == "ok" and _j2(g["axis2_panel"]).get("cold_read_pass")) else 0.0 for g in grp)

            case_means[model]["cold_pass"][cid] = cp
            case_means[model]["strict_pass"][cid] = st
            case_means[model]["exam_acc"][cid] = ex
            case_means[model]["faithful"][cid] = fa

            cold_vals.append(cp)
            strict_vals.append(st)
            exam_vals.append(ex)
            faith_vals.append(fa)
            budg_vals.append(bu)
            fable_vals.append(fb)
            carbon_vals.append(cb)

            cell = []
            for g in grp:
                if g["status"] != "ok":
                    cell.append("INV")
                elif g["axis2_panel"].get("consensus_pass") and g["axis3_guardrails"].get("faithful") and g["axis3_guardrails"].get("in_budget"):
                    cell.append("STRICT")
                elif g["axis2_panel"].get("consensus_pass"):
                    cell.append("COLD_ONLY")
                else:
                    cell.append("FAIL")
            heatmap[cid] = cell

        pass2_cold = sum(1 for grp in by_case.values() if len(grp) >= 2 and all(g["status"] == "ok" and g["axis2_panel"].get("consensus_pass") for g in grp)) / max(len(by_case), 1)
        pass2_strict = sum(
            1 for grp in by_case.values()
            if len(grp) >= 2 and all(
                g["status"] == "ok" and g["axis2_panel"].get("consensus_pass") and g["axis3_guardrails"].get("faithful") and g["axis3_guardrails"].get("in_budget")
                for g in grp
            )
        ) / max(len(by_case), 1)

        obs_cold = statistics.mean(cold_vals)
        rg_pass = round(1.0 - rogan_gladen_corrected_rate(1.0 - obs_cold, panel_tpr, panel_tnr), 4)

        by_wf_out = {
            wf: {
                "strict_pass": round(statistics.mean(
                    1.0 if (x["status"] == "ok" and x["axis2_panel"].get("consensus_pass") and x["axis3_guardrails"].get("faithful") and x["axis3_guardrails"].get("in_budget")) else 0.0
                    for x in grp
                ), 4),
                "cold_pass": round(statistics.mean(1.0 if (x["status"] == "ok" and x["axis2_panel"].get("consensus_pass")) else 0.0 for x in grp), 4),
                "exam_acc": round(statistics.mean(x["axis1_exam"].get("exam_acc", 0.0) if x["status"] == "ok" else 0.0 for x in grp), 4),
                "faithful": round(statistics.mean(1.0 if (x["status"] == "ok" and x["axis3_guardrails"].get("faithful")) else 0.0 for x in grp), 4),
            }
            for wf, grp in sorted(by_wf.items())
        }

        summary["by_model"][model] = {
            "n_runs": len(items),
            "n_cases": len(by_case),
            "invalid_rate": round(invalid_n / max(len(items), 1), 4),
            "strict_pass": round(statistics.mean(strict_vals), 4),
            "strict_pass_ci95": list(bootstrap_ci95(strict_vals)),
            "strict_pass2": round(pass2_strict, 4),
            "cold_pass": round(obs_cold, 4),
            "cold_pass_ci95": list(bootstrap_ci95(cold_vals)),
            "cold_pass_rg": rg_pass,
            "cold_pass2": round(pass2_cold, 4),
            "fable_5_2_cold_pass": round(statistics.mean(fable_vals), 4),
            "gemini_4_carbon_cold_pass": round(statistics.mean(carbon_vals), 4),
            "exam_acc": round(statistics.mean(exam_vals), 4),
            "exam_acc_ci95": list(bootstrap_ci95(exam_vals)),
            "faithful_rate": round(statistics.mean(faith_vals), 4),
            "in_budget_rate": round(statistics.mean(budg_vals), 4),
            "by_workflow": by_wf_out,
            "heatmap": heatmap,
        }

    models = sorted(by_model.keys())
    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            ma, mb = models[i], models[j]
            shared = sorted(set(case_means[ma]["strict_pass"]) & set(case_means[mb]["strict_pass"]))
            for metric in ("strict_pass", "cold_pass", "exam_acc", "faithful"):
                diffs = [case_means[ma][metric][c] - case_means[mb][metric][c] for c in shared]
                summary["pairwise"][f"{ma}__vs__{mb}__{metric}"] = {
                    "n_cases": len(shared),
                    "delta": round(statistics.mean(diffs), 4),
                    "ci95": list(bootstrap_ci95(diffs)),
                    "p_sign_flip": round(paired_sign_flip_p(diffs), 4),
                }
    return summary


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--panel-scores-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()
    s = analyze_panel(args.panel_scores_dir)
    ag = s["primary_judge_agreement"]
    print(f"2-Vendor Raw Agreement (Claude Fable 5.2 vs {s['judge2_name']}): {ag['agreed']}/{ag['n_both_ok']} ({ag['rate']:.1%}), {ag['disagreed_tiebroken']} sent to {s['tiebreaker_name']} tie-breaker\n")
    for m, d in sorted(s["by_model"].items(), key=lambda kv: -kv[1]["strict_pass"]):
        print(
            f"{m:36s} | STRICT={d['strict_pass']:.1%} {d['strict_pass_ci95']} (p^2={d['strict_pass2']:.1%}) | "
            f"COLD={d['cold_pass']:.1%} (Fable={d['fable_5_2_cold_pass']:.1%}, J2={d['gemini_4_carbon_cold_pass']:.1%}) | "
            f"EXAM={d['exam_acc']:.1%} | FAITH={d['faithful_rate']:.1%} | BUDG={d['in_budget_rate']:.1%} | INV={d['invalid_rate']:.1%}"
        )
    if args.out:
        args.out.write_text(json.dumps(s, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
