#!/usr/bin/env python3
"""Run ColdReadBench candidate generation + 3-axis cross-vendor scoring with resume & cost hygiene."""

from __future__ import annotations

import argparse
import asyncio
import json
import random
from pathlib import Path
from typing import Any

from src.clients import LLMClient
from src.scorer import score_axis1_exam, score_axis2_cold_read, score_axis3_guardrails

ROOT = Path(__file__).resolve().parent.parent


async def run_benchmark(args: argparse.Namespace) -> None:
    cases_data = json.loads(args.cases.read_text(encoding="utf-8"))
    cases = cases_data["cases"]
    if args.case_ids:
        wanted = set(args.case_ids)
        cases = [c for c in cases if c["id"] in wanted]
    if args.limit:
        cases = cases[: args.limit]

    out_dir: Path = args.out_dir
    traces_dir = out_dir / "traces"
    scores_dir = out_dir / "scores"
    traces_dir.mkdir(parents=True, exist_ok=True)
    scores_dir.mkdir(parents=True, exist_ok=True)

    client = LLMClient(provider=args.provider)
    sem = asyncio.Semaphore(args.concurrency)

    # Interleaved randomized schedule across all (rep, case, model) cells
    schedule: list[tuple[int, dict[str, Any], str]] = []
    rng = random.Random(args.seed)
    for rep in range(1, args.reps + 1):
        round_jobs = [(rep, c, m) for c in cases for m in args.models]
        rng.shuffle(round_jobs)
        schedule.extend(round_jobs)

    async def process_one(rep: int, case: dict[str, Any], model: str) -> None:
        safe_model = model.replace("/", "__")
        key = f"{safe_model}__{case['id']}__r{rep}"
        trace_path = traces_dir / f"{key}.json"
        score_path = scores_dir / f"{key}.json"

        async with sem:
            if trace_path.exists():
                trace = json.loads(trace_path.read_text(encoding="utf-8"))
            else:
                res = await client.complete(
                    model=model,
                    messages=case["transcript"],
                    temperature=args.temperature,
                    max_tokens=args.max_tokens,
                )
                trace = {
                    "key": key,
                    "model": model,
                    "case_id": case["id"],
                    "workflow": case["workflow"],
                    "rep": rep,
                    "status": res.status,
                    "note": res.text,
                    "finish_reason": res.finish_reason,
                    "prompt_tokens": res.prompt_tokens,
                    "completion_tokens": res.completion_tokens,
                    "latency_s": res.latency_s,
                    "error": res.error,
                    "model_used": res.model_used,
                }
                trace_path.write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")

            if args.generate_only or score_path.exists():
                return

            if trace["status"] != "ok":
                score = {
                    "key": key,
                    "model": model,
                    "case_id": case["id"],
                    "workflow": case["workflow"],
                    "rep": rep,
                    "status": trace["status"],
                    "axis1_exam": {"status": trace["status"], "exam_acc": 0.0},
                    "axis2_cold_read": {"status": trace["status"], "cold_read_pass": False},
                    "axis3_guardrails": {"status": trace["status"], "faithful": False, "in_budget": False},
                }
            else:
                a1, a2, a3 = await asyncio.gather(
                    score_axis1_exam(
                        client=client,
                        cold_reader_model=args.cold_reader_model,
                        grader_model=args.grader_model,
                        note=trace["note"],
                        case=case,
                    ),
                    score_axis2_cold_read(
                        client=client,
                        judge_model=args.leak_judge_model,
                        note=trace["note"],
                        case=case,
                    ),
                    score_axis3_guardrails(
                        client=client,
                        faithfulness_model=args.faithfulness_model,
                        note=trace["note"],
                        case=case,
                    ),
                )
                score = {
                    "key": key,
                    "model": model,
                    "case_id": case["id"],
                    "workflow": case["workflow"],
                    "rep": rep,
                    "status": "ok" if all(x.get("status") == "ok" for x in (a1, a2, a3)) else "invalid",
                    "axis1_exam": a1,
                    "axis2_cold_read": a2,
                    "axis3_guardrails": a3,
                }
            score_path.write_text(json.dumps(score, indent=2, ensure_ascii=False), encoding="utf-8")
            print(
                f"[{key}] status={score['status']} | cold_pass={score['axis2_cold_read'].get('cold_read_pass')} | "
                f"exam={score['axis1_exam'].get('exam_acc',0):.2f} | "
                f"faithful={score['axis3_guardrails'].get('faithful')} | in_budget={score['axis3_guardrails'].get('in_budget')}"
            )

    await asyncio.gather(*(process_one(r, c, m) for r, c, m in schedule))
    await client.close()


def main() -> None:
    p = argparse.ArgumentParser(description='Paid generation and optional older single-judge scoring. Use --generate-only followed by src.bedrock_panel_eval for the v1 panel. For offline replay run python3 -S reproduce.py.')
    p.add_argument("--cases", type=Path, default=ROOT / "protocol" / "cases.json")
    p.add_argument("--provider", choices=["prime", "openrouter", "openai"], default="prime")
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--reps", type=int, default=2)
    p.add_argument("--case-ids", nargs="+", default=None)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--temperature", type=float, default=0.6)
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--seed", type=int, default=20261224)
    p.add_argument("--generate-only", action="store_true")
    p.add_argument("--cold-reader-model", default="anthropic/claude-fable-5.2")
    p.add_argument("--grader-model", default="deepseek/deepseek-v4.1-flash-1214")
    p.add_argument("--leak-judge-model", default="anthropic/claude-fable-5.2")
    p.add_argument("--faithfulness-model", default="deepseek/deepseek-v4.1-flash-1214")
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "run1")
    asyncio.run(run_benchmark(p.parse_args()))


if __name__ == "__main__":
    main()
