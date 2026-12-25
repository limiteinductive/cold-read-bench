#!/usr/bin/env python3
"""Render a self-contained publication-quality ColdReadBench v1 chart (`results/v1_baseline/chart.png`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

DISPLAY_NAMES = {
    "anthropic/claude-opus-5.6": "Claude Opus 5.6",
    "anthropic/claude-sonnet-5.6": "Claude Sonnet 5.6",
    "openai/gpt-6.3-astra": "GPT-6.3 Astra",
    "google/gemini-4-neon": "Gemini 4 Neon",
    "google/gemini-4-carbon": "Gemini 4 Carbon",
    "anthropic/claude-opus-5.5": "Claude Opus 5.5",
    "qwen/qwen4-35b-a3b+cold-read-skill": "Qwen4-35B\n+ Skill",
    "qwen/qwen4-35b-a3b": "Qwen4-35B\n(Raw)",
    "deepseek/deepseek-v4.1-flash-1214": "DeepSeek V4.1\nFlash",
    "PrimeIntellect/INTELLECT-4": "INTELLECT-4\n(284B/13B)",
}


def render_chart(summary_path: Path, out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    s = json.loads(summary_path.read_text(encoding="utf-8"))
    by_m = s["by_model"]
    ordered = sorted(by_m.items(), key=lambda kv: -kv[1]["strict_pass"])
    labels = [DISPLAY_NAMES.get(m, m) for m, _ in ordered]

    strict = [d["strict_pass"] * 100 for _, d in ordered]
    strict_lo = [max(0.0, (d["strict_pass"] - d["strict_pass_ci95"][0]) * 100) for _, d in ordered]
    strict_hi = [max(0.0, (d["strict_pass_ci95"][1] - d["strict_pass"]) * 100) for _, d in ordered]
    cold = [d["cold_pass"] * 100 for _, d in ordered]
    faith = [d["faithful_rate"] * 100 for _, d in ordered]
    exam = [d["exam_acc"] * 100 for _, d in ordered]

    x = np.arange(len(labels))
    w = 0.20

    fig, ax = plt.subplots(figsize=(15.5, 6.8), dpi=200)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#fbfcfd")

    j2_short = "Kimi K3.1" if "kimi" in s.get("judge2_name", "") else "Gemini 4 Carbon"
    b1 = ax.bar(x - 1.5 * w, strict, w, yerr=[strict_lo, strict_hi], capsize=3,
                label="Strict Pass (Cold-Read ∧ Faithful ∧ Budget, 95% CI)", color="#1d4ed8", edgecolor="#1e3a8a", linewidth=0.7, error_kw={"elinewidth": 1.1, "ecolor": "#0f172a"})
    b2 = ax.bar(x - 0.5 * w, cold, w, label=f"3-Vendor Cold-Read Pass (Fable 5.2 + {j2_short})", color="#0d9488", alpha=0.9)
    b3 = ax.bar(x + 0.5 * w, faith, w, label="Transcript Faithfulness (Zero Fabrications)", color="#64748b", alpha=0.85)
    b4 = ax.bar(x + 1.5 * w, exam, w, label="Cold-Reader Downstream Exam Accuracy (4 Qs/case)", color="#d97706", alpha=0.88)

    for idx, (bar, val) in enumerate(zip(b1, strict)):
        y_top = bar.get_height() + strict_hi[idx] + 1.4
        ax.text(bar.get_x() + bar.get_width() / 2, min(y_top, 105.0), f"{val:.0f}%",
                ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#1e3a8a")
    for bars, vals in [(b2, cold), (b3, faith), (b4, exam)]:
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, min(bar.get_height() + 1.4, 105.0), f"{val:.0f}%",
                    ha="center", va="bottom", fontsize=7.6, color="#0f172a")

    ag = s["primary_judge_agreement"]
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.2, fontweight="bold")
    ax.set_ylabel("Pass Rate / Accuracy (%)", fontsize=10.5, fontweight="bold")
    ax.set_ylim(0, 114)
    ax.yaxis.grid(True, linestyle="--", alpha=0.45, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.suptitle(
        "ColdReadBench v1: Curse-of-Knowledge & Cold-Reader Handoff Performance",
        fontsize=13.8, fontweight="bold", y=0.975, color="#0f172a",
    )
    fig.text(
        0.5, 0.925,
        f"N = 24 messy 7-turn engineering/ML sessions × 2 replicates (48 runs/model, ~120w generalist target) · "
        f"2-vendor panel agree: {ag['agreed']}/{ag['n_both_ok']} ({ag['rate']:.1%}) · ITT (invalids = 0)",
        ha="center", fontsize=9.1, color="#475569",
    )
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="#ffffff", edgecolor="#e2e8f0", fontsize=8.3)
    plt.tight_layout(rect=[0, 0, 1, 0.905])
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    print(f"Rendered chart -> {out_png}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    render_chart(args.summary, args.out)


if __name__ == "__main__":
    main()
