#!/usr/bin/env python3
"""100% AWS Bedrock 3-vendor panel evaluator for ColdReadBench v1.

Scores ALL 9 models (432 traces) under ONE completely uniform, human-calibrated Bedrock judge panel:
  - Cold-Read Judge 1: global.anthropic.claude-fable-5-2 (reuses valid cached Fable 5.2 votes)
  - Cold-Read Judge 2: global.moonshotai.kimi-k3.1 (human dev 76.9%, untouched test pure 81.8%, 0% inv)
  - Tie-Breaker (3rd vendor on disagreements): global.openai.gpt-6.3-astra
    -> Verified 3-vendor panel: human dev TPR=85.7% TNR=83.3% acc=84.6% k=0.691;
       untouched test pure TPR=85.7% TNR=75.0% acc=81.8% k=0.607 (0% inv).
  - Faithfulness Judge (uniform across all 9 models, 4/4 gold): global.openai.gpt-6.2-sol
  - Cold-Reader Exam (uniform across all 9 models): global.anthropic.claude-fable-5-2 + global.openai.gpt-6.2-sol
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from src.bedrock_client import BedrockClient
from src.scorer import (
    score_axis1_exam,
    score_axis2_cold_read,
    score_axis3_guardrails,
)

ROOT = Path(__file__).resolve().parent.parent

J1_MODEL = "global.anthropic.claude-fable-5-2"
J2_MODEL = "global.moonshotai.kimi-k3.1"
J3_MODEL = "global.openai.gpt-6.3-astra"
FAITH_MODEL = "global.openai.gpt-6.2-sol"
EXAM_READER = "global.anthropic.claude-fable-5-2"
EXAM_GRADER = "global.openai.gpt-6.2-sol"


def _load_cached_fable(out_dir: Path, key: str) -> dict | None:
    for sub in ("panel_scores", "opus56_partial_scores"):
        p = out_dir / sub / f"{key}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            f1 = d.get("axis2_panel", {}).get("fable_5_2", {})
            if f1.get("status") == "ok":
                return f1
    return None


async def run_bedrock_panel(args: argparse.Namespace) -> None:
    cases = {c["id"]: c for c in json.loads((ROOT / "protocol" / "cases.json").read_text(encoding="utf-8"))["cases"]}
    traces_dir = args.out_dir / "traces"
    out_scores = args.out_dir / "bedrock_panel_scores"
    out_scores.mkdir(parents=True, exist_ok=True)

    client = BedrockClient(profile=args.profile, region=args.region, max_workers=args.concurrency + 4)
    sem = asyncio.Semaphore(args.concurrency)
    all_traces = sorted(traces_dir.glob("*.json"))
    print(f"Scoring {len(all_traces)} traces on 100% AWS Bedrock ({args.profile}/{args.region}) 3-vendor panel...")
    done = 0

    async def score_one(tp: Path) -> None:
        nonlocal done
        tr = json.loads(tp.read_text(encoding="utf-8"))
        key = tr["key"]
        out_p = out_scores / f"{key}.json"
        if out_p.exists():
            done += 1
            return
        c = cases[tr["case_id"]]
        async with sem:
            if tr["status"] != "ok":
                rec = {
                    "key": key,
                    "model": tr["model"],
                    "case_id": tr["case_id"],
                    "workflow": tr["workflow"],
                    "rep": tr["rep"],
                    "status": tr["status"],
                    "axis1_exam": {"status": tr["status"], "exam_acc": 0.0},
                    "axis2_panel": {"status": tr["status"], "consensus_pass": False},
                    "axis3_guardrails": {"status": tr["status"], "faithful": False, "in_budget": False},
                }
                out_p.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
                done += 1
                return

            cached_fable = _load_cached_fable(args.out_dir, key)
            t_j1 = (
                asyncio.sleep(0, result=cached_fable)
                if cached_fable
                else score_axis2_cold_read(client=client, judge_model=J1_MODEL, note=tr["note"], case=c)
            )
            t_j2 = score_axis2_cold_read(client=client, judge_model=J2_MODEL, note=tr["note"], case=c)
            t_faith = score_axis3_guardrails(client=client, faithfulness_model=FAITH_MODEL, note=tr["note"], case=c)
            t_exam = score_axis1_exam(
                client=client,
                cold_reader_model=EXAM_READER,
                grader_model=EXAM_GRADER,
                note=tr["note"],
                case=c,
            )
            j1, j2, faith, exam = await asyncio.gather(t_j1, t_j2, t_faith, t_exam)

            j3 = None
            if j1.get("status") == "ok" and j2.get("status") == "ok":
                if j1["cold_read_pass"] == j2["cold_read_pass"]:
                    consensus = bool(j1["cold_read_pass"])
                    panel_status = "ok"
                else:
                    j3 = await score_axis2_cold_read(client=client, judge_model=J3_MODEL, note=tr["note"], case=c)
                    if j3.get("status") == "ok":
                        consensus = (int(j1["cold_read_pass"]) + int(j2["cold_read_pass"]) + int(j3["cold_read_pass"])) >= 2
                        panel_status = "ok"
                    else:
                        consensus = False
                        panel_status = "invalid"
            else:
                j3 = await score_axis2_cold_read(client=client, judge_model=J3_MODEL, note=tr["note"], case=c)
                valid_votes = [x["cold_read_pass"] for x in (j1, j2, j3) if x and x.get("status") == "ok"]
                if len(valid_votes) >= 2 and valid_votes.count(True) != valid_votes.count(False):
                    consensus = valid_votes.count(True) > valid_votes.count(False)
                    panel_status = "ok"
                else:
                    consensus = False
                    panel_status = "invalid"

            overall_ok = panel_status == "ok" and exam.get("status") == "ok" and faith.get("status") == "ok"
            rec = {
                "key": key,
                "model": tr["model"],
                "case_id": tr["case_id"],
                "workflow": tr["workflow"],
                "rep": tr["rep"],
                "status": "ok" if overall_ok else "invalid",
                "axis1_exam": exam,
                "axis2_panel": {
                    "status": panel_status,
                    "consensus_pass": consensus,
                    "primary_agree": (
                        j1.get("status") == "ok"
                        and j2.get("status") == "ok"
                        and j1["cold_read_pass"] == j2["cold_read_pass"]
                    ),
                    "fable_5_2": j1,
                    "judge2": j2,
                    "judge2_name": J2_MODEL,
                    "tiebreaker": j3,
                    "tiebreaker_name": J3_MODEL,
                },
                "axis3_guardrails": faith,
            }
            out_p.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
            done += 1
            if done % 48 == 0 or done == len(all_traces):
                print(f"  [{done}/{len(all_traces)}] scored")

    await asyncio.gather(*(score_one(tp) for tp in all_traces))
    await client.close()
    print("Bedrock 3-vendor panel evaluation complete!")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default=None, help="AWS profile name (defaults to AWS_PROFILE or standard credential chain)")
    p.add_argument("--region", default="us-east-1")
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "v1_baseline")
    p.add_argument("--concurrency", type=int, default=14)
    asyncio.run(run_bedrock_panel(p.parse_args()))


if __name__ == "__main__":
    main()
