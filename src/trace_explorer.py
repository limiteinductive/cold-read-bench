#!/usr/bin/env python3
"""Build a self-contained interactive ColdReadBench v1 Trace Explorer (`results/v1_baseline/explorer.html`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.chart import NAMES


def build_explorer(
    cases_path: Path,
    traces_dir: Path,
    scores_dir: Path,
    summary_path: Path,
    out_html: Path,
) -> None:
    cases = {
        c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    }
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    models = sorted(summary["by_model"], key=lambda m: NAMES.get(m, m).lower())

    records = {}
    for sp in sorted(scores_dir.glob("*.json")):
        sc = json.loads(sp.read_text(encoding="utf-8"))
        tp = traces_dir / f"{sc['key']}.json"
        tr = json.loads(tp.read_text(encoding="utf-8"))
        records[sc["key"]] = {
            "model": sc["model"],
            "case_id": sc["case_id"],
            "rep": sc["rep"],
            "status": sc["status"],
            "finish": tr.get("finish_reason", ""),
            "note": tr.get("note", ""),
            "exam": sc.get("axis1_exam", {}),
            "panel": sc.get("axis2_panel", {}),
            "guardrails": sc.get("axis3_guardrails", {}),
        }

    payload = json.dumps(
        {
            "models": models,
            "names": {m: NAMES.get(m, m) for m in models},
            "cases": cases,
            "summary": summary,
            "records": records,
        },
        ensure_ascii=False,
    ).replace("<", r"\u003c")
    template = (
        Path(__file__).with_name("explorer_template.html").read_text(encoding="utf-8")
    )
    out_html.write_text(template.replace("/* DATA */", payload), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(
        description="Build a standalone offline viewer from v1 cases, traces, panel scores and summary. Open results/v1_baseline/explorer.html to read the published updates."
    )
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--traces-dir", type=Path, required=True)
    p.add_argument("--scores-dir", type=Path, required=True)
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    build_explorer(args.cases, args.traces_dir, args.scores_dir, args.summary, args.out)


if __name__ == "__main__":
    main()
