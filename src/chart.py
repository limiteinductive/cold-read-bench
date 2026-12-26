"""Deterministic SVG for the v1 report. Run python -m src.chart."""

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "results/v1_baseline"
NAMES = {
    "anthropic/claude-opus-5.5": "Claude Opus 5.5",
    "anthropic/claude-opus-5.6": "Claude Opus 5.6",
    "anthropic/claude-sonnet-5.6": "Claude Sonnet 5.6",
    "deepseek/deepseek-v4.1-flash-1214": "DeepSeek V4.1 Flash",
    "google/gemini-4-carbon": "Gemini 4 Carbon",
    "google/gemini-4-neon": "Gemini 4 Neon",
    "openai/gpt-6.3-astra": "GPT-6.3 Astra",
    "PrimeIntellect/INTELLECT-4": "INTELLECT-4",
    "qwen/qwen4-35b-a3b": "Qwen4-35B-A3B",
    "qwen/qwen4-35b-a3b+cold-read-skill": "Qwen4 + self-check",
}


def chart(summary):
    rows = summary["by_model"]
    if rows.keys() != NAMES.keys():
        raise ValueError("Unexpected v1 configurations")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 578" role="img">',
        "<title>ColdReadBench v1. Automated pass rates with 95% case bootstrap intervals</title>",
        '<rect width="840" height="578" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="17" fill="#223342">',
    ]

    def label(x, y, text, weight=400, anchor="start", size=17):
        parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}">{text}</text>'
        )

    label(
        18,
        30,
        "Can AI explain a technical session to someone who missed it?",
        700,
        size=23,
    )
    label(
        18,
        57,
        "ColdReadBench v1   ·   24 sessions, two attempts per session for each model setting",
        size=17,
    )
    parts.append('<g transform="translate(0 64)">')
    label(18, 31, "Model setting", 700)
    label(18, 58, "48 attempts each", size=15)
    for col, (title, metric, ci, color) in enumerate(
        [
            ("AI panel found it clear", "cold_pass", "cold_pass_ci95", "#036983"),
            (
                "GPT-6.2 Sol flagged no error",
                "faithful_rate",
                "faithful_ci95",
                "#8541a2",
            ),
        ]
    ):
        x = 235 + col * 303
        label(x, 31, title, 700)
        for tick in (0, 50, 100):
            pos = x + tick * 2.14
            label(pos, 58, f"{tick}%", anchor="middle", size=14)
            parts.append(f'<path d="M{pos} 66V456" stroke="#d6dce1"/>')
        for i, (key, name) in enumerate(NAMES.items()):
            y = 86 + 39 * i
            if col == 0:
                label(18, y + 6, name)
            row = rows[key]
            lo, hi = (x + round(214 * t, 2) for t in row[ci])
            mid = x + round(214 * row[metric], 2)
            parts.append(
                f'<path stroke="{color}" stroke-width="2.5" d="M{lo} {y}H{hi}"/>'
            )
            parts.append(f'<circle cx="{mid}" cy="{y}" r="6" fill="{color}"/>')
            label(x + 278, y + 6, f"{row[metric]:.1%}", 600, "end")
    label(
        18,
        490,
        "Lines show 95% bootstrap intervals across sessions. Unusable attempts count as failures.",
        size=16,
    )
    return "\n".join(parts + ["</g></g></svg>", ""])


if __name__ == "__main__":
    (BASE / "chart.svg").write_text(
        chart(json.loads((BASE / "bedrock_panel_summary.json").read_text()))
    )
