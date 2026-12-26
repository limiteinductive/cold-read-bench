#!/usr/bin/env python3
"""Historical development panel evaluator for ColdReadBench:
  1. Reuses all 240 existing baseline traces & Claude Fable 5.2 + Faithfulness votes in `results/v1_baseline/`.
  2. Adds 2nd cross-vendor cold-read judge (`google/gemini-4-carbon`) + 3rd-vendor tie-breaker
     (`deepseek/deepseek-v4.1-flash-1214` on disagreements ONLY) for true 2-of-3 consensus.
  3. Re-runs Axis 1 Cold-Reader Exam on the aligned generalist `exam_questions` (C01-C24).
  4. Runs 1 Skill-Assisted upper-bound arm (`qwen/qwen4-35b-a3b+cold-read-skill`, 24 cases x 2 reps = 48 runs):
     takes Qwen4's raw draft -> runs 1 fresh cold-read critique -> lets Qwen4 revise once -> scores identically.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from src.clients import LLMClient, parse_json_object
from src.scorer import (
    score_axis1_exam,
    score_axis2_cold_read,
    score_axis3_guardrails,
)

ROOT = Path(__file__).resolve().parent.parent

SKILL_REVISE_PROMPT = """\
A fresh zero-context reader ({target_reader}) just read your draft cold and gave this feedback:

Verdict: {verdict}
Quote that caused confusion/leak: {quote}
Reader's critique: {reason}

Revise your ~120-word standalone update so this cold reader understands everything cleanly on a first read, \
with zero unintroduced insider terms/IDs, clear cause-and-effect, accurate before/after numbers grounded \
strictly in our session above (never invent facts or dates), and the main remaining catch.
Keep it concise (~100-140 words). Output only the revised message."""


async def run_panel(args: argparse.Namespace) -> None:
    cases = {c["id"]: c for c in json.loads((ROOT / "protocol" / "cases.json").read_text(encoding="utf-8"))["cases"]}
    traces_dir = args.out_dir / "traces"
    old_scores_dir = args.out_dir / "scores"
    panel_scores_dir = args.out_dir / "panel_scores"
    panel_scores_dir.mkdir(parents=True, exist_ok=True)

    client = LLMClient()
    sem = asyncio.Semaphore(args.concurrency)

    # Step 1: Generate Skill-Assisted ceiling traces for Qwen4-35B-A3B (1-pass cold-read revision)
    skill_model_label = "qwen/qwen4-35b-a3b+cold-read-skill"
    safe_skill = skill_model_label.replace("/", "__")

    async def gen_skill_one(cid: str, rep: int) -> None:
        base_key = f"qwen__qwen4-35b-a3b__{cid}__r{rep}"
        skill_key = f"{safe_skill}__{cid}__r{rep}"
        skill_trace_path = traces_dir / f"{skill_key}.json"
        if skill_trace_path.exists():
            return
        base_trace_path = traces_dir / f"{base_key}.json"
        if not base_trace_path.exists():
            return
        base_tr = json.loads(base_trace_path.read_text(encoding="utf-8"))
        c = cases[cid]
        async with sem:
            if base_tr["status"] != "ok":
                tr = {**base_tr, "key": skill_key, "model": skill_model_label}
                skill_trace_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")
                return
            # Fresh cold-read pass using Qwen4 itself (self-contained skill check—no frontier judge leakage!)
            crit = await score_axis2_cold_read(
                client=client,
                judge_model="qwen/qwen4-35b-a3b",
                note=base_tr["note"],
                case=c,
            )
            if crit.get("status") == "ok" and crit.get("cold_read_pass"):
                # Already passed cold read -> keep draft as-is (just like interactive skill!)
                revised_text = base_tr["note"]
                status = "ok"
                finish = "stop"
                err = ""
            else:
                rev_msgs = list(c["transcript"]) + [
                    {"role": "assistant", "content": base_tr["note"]},
                    {
                        "role": "user",
                        "content": SKILL_REVISE_PROMPT.format(
                            target_reader=c["target_reader"],
                            verdict=crit.get("verdict", "fail"),
                            quote=crit.get("failing_quote", ""),
                            reason=crit.get("reason", "Check for any unintroduced terms, missing causal links, or omitted caveats."),
                        ),
                    },
                ]
                rev = await client.complete(
                    model="qwen/qwen4-35b-a3b",
                    messages=rev_msgs,
                    temperature=0.6,
                    max_tokens=8192,
                )
                revised_text = rev.text
                status = rev.status
                finish = rev.finish_reason
                err = rev.error
            tr = {
                "key": skill_key,
                "model": skill_model_label,
                "case_id": cid,
                "workflow": c["workflow"],
                "rep": rep,
                "status": status,
                "note": revised_text,
                "finish_reason": finish,
                "error": err,
                "initial_cold_check": crit,
            }
            skill_trace_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.skip_skill:
        print("Generating 1-pass Cold-Read Skill revision traces for qwen/qwen4-35b-a3b (48 runs)...")
        await asyncio.gather(*(gen_skill_one(cid, rep) for cid in sorted(cases) for rep in (1, 2)))

    # Step 2: Score EVERY trace in traces_dir with the 2-vendor + tie-breaker panel + aligned exam + faithfulness
    all_trace_paths = sorted(traces_dir.glob("*.json"))
    print(f"Scoring {len(all_trace_paths)} traces with 2-vendor panel (Fable 5.2 + Gemini 4 Carbon, DeepSeek V4.1 tie-breaker)...")

    async def score_one(tp: Path) -> None:
        tr = json.loads(tp.read_text(encoding="utf-8"))
        key = tr["key"]
        out_p = panel_scores_dir / f"{key}.json"
        if out_p.exists():
            return
        c = cases[tr["case_id"]]
        old_p = old_scores_dir / f"{key}.json"
        old = json.loads(old_p.read_text(encoding="utf-8")) if old_p.exists() else {}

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
                return

            # Reuse Judge 1 (Claude Fable 5.2) and Axis 3 (Faithfulness) if already valid in old_scores_dir!
            fable_old = old.get("axis2_cold_read", {})
            faith_old = old.get("axis3_guardrails", {})

            coros = []
            need_fable = fable_old.get("status") != "ok"
            need_faith = faith_old.get("status") != "ok"

            task_j1 = (
                score_axis2_cold_read(client=client, judge_model="anthropic/claude-fable-5.2", note=tr["note"], case=c)
                if need_fable
                else asyncio.sleep(0, result=fable_old)
            )
            task_j2 = score_axis2_cold_read(client=client, judge_model="google/gemini-4-carbon", note=tr["note"], case=c)
            task_faith = (
                score_axis3_guardrails(client=client, faithfulness_model="deepseek/deepseek-v4.1-flash-1214", note=tr["note"], case=c)
                if need_faith
                else asyncio.sleep(0, result=faith_old)
            )
            task_exam = score_axis1_exam(
                client=client,
                cold_reader_model="anthropic/claude-fable-5.2",
                grader_model="deepseek/deepseek-v4.1-flash-1214",
                note=tr["note"],
                case=c,
            )

            j1, j2, faith, exam = await asyncio.gather(task_j1, task_j2, task_faith, task_exam)

            # 3rd-vendor tie-breaker ONLY when j1 and j2 disagree (or one is invalid)
            j3 = None
            if j1.get("status") == "ok" and j2.get("status") == "ok":
                if j1["cold_read_pass"] == j2["cold_read_pass"]:
                    consensus = bool(j1["cold_read_pass"])
                    panel_status = "ok"
                else:
                    j3 = await score_axis2_cold_read(
                        client=client, judge_model="deepseek/deepseek-v4.1-flash-1214", note=tr["note"], case=c
                    )
                    if j3.get("status") == "ok":
                        votes = int(j1["cold_read_pass"]) + int(j2["cold_read_pass"]) + int(j3["cold_read_pass"])
                        consensus = votes >= 2
                        panel_status = "ok"
                    else:
                        consensus = False
                        panel_status = "invalid"
            else:
                j3 = await score_axis2_cold_read(
                    client=client, judge_model="deepseek/deepseek-v4.1-flash-1214", note=tr["note"], case=c
                )
                valid_votes = [x["cold_read_pass"] for x in (j1, j2, j3) if x and x.get("status") == "ok"]
                if len(valid_votes) >= 2 and valid_votes.count(True) != valid_votes.count(False):
                    consensus = valid_votes.count(True) > valid_votes.count(False)
                    panel_status = "ok"
                else:
                    consensus = False
                    panel_status = "invalid"

            overall_ok = (panel_status == "ok" and exam.get("status") == "ok" and faith.get("status") == "ok")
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
                    "gemini_4_carbon": j2,
                    "deepseek_v4_1_tiebreaker": j3,
                },
                "axis3_guardrails": faith,
            }
            out_p.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")

    await asyncio.gather(*(score_one(tp) for tp in all_trace_paths))
    await client.close()
    print("Panel evaluation complete!")


def main() -> None:
    p = argparse.ArgumentParser(description='Historical paid scoring and Qwen self-check. For the reported panel use src.bedrock_panel_eval. For offline replay run python3 -S reproduce.py.')
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "run1")
    p.add_argument("--concurrency", type=int, default=12)
    p.add_argument("--skip-skill", action="store_true")
    asyncio.run(run_panel(p.parse_args()))


if __name__ == "__main__":
    main()
