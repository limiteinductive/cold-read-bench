#!/usr/bin/env python3
"""Generate ColdReadBench candidate traces via AWS Bedrock Converse API (e.g., Claude Opus 5.6)."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import time
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parent.parent


def to_bedrock_messages(transcript: list[dict[str, str]]) -> list[dict]:
    msgs = []
    for m in transcript:
        msgs.append({"role": m["role"], "content": [{"text": m["content"]}]})
    return msgs


def run_one(
    case: dict,
    rep: int,
    *,
    profile: str | None,
    region: str,
    bedrock_model_id: str,
    display_model: str,
    out_dir: Path,
) -> str:
    safe = display_model.replace("/", "__")
    key = f"{safe}__{case['id']}__r{rep}"
    out_path = out_dir / f"{key}.json"
    if out_path.exists():
        return f"cached {key}"

    sess = boto3.Session(profile_name=profile, region_name=region)
    rt = sess.client("bedrock-runtime", config=Config(read_timeout=180, retries={"max_attempts": 5, "mode": "adaptive"}))

    last_err = ""
    for attempt in range(5):
        try:
            resp = rt.converse(
                modelId=bedrock_model_id,
                messages=to_bedrock_messages(case["transcript"]),
                inferenceConfig={"maxTokens": 8192},
            )
            blocks = resp.get("output", {}).get("message", {}).get("content", [])
            text = "\n".join(b["text"] for b in blocks if "text" in b).strip()
            stop_reason = resp.get("stopReason", "unknown")
            status = "ok" if (stop_reason == "end_turn" and text) else ("truncated" if stop_reason == "max_tokens" else "invalid")
            tr = {
                "key": key,
                "model": display_model,
                "provider": f"aws-bedrock:{region}:{bedrock_model_id}",
                "case_id": case["id"],
                "workflow": case["workflow"],
                "rep": rep,
                "status": status,
                "note": text,
                "finish_reason": stop_reason,
                "error": "",
            }
            out_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")
            return f"ok {key} ({len(text.split())}w)"
        except Exception as exc:
            last_err = str(exc)
            time.sleep(min(2.0 * (2**attempt), 20.0))

    tr = {
        "key": key,
        "model": display_model,
        "provider": f"aws-bedrock:{region}:{bedrock_model_id}",
        "case_id": case["id"],
        "workflow": case["workflow"],
        "rep": rep,
        "status": "invalid",
        "note": "",
        "finish_reason": "error",
        "error": last_err,
    }
    out_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")
    return f"ERR {key}: {last_err}"


def main() -> None:
    p = argparse.ArgumentParser(description='Paid AWS Bedrock generation. Write new updates into a fresh traces directory.')
    p.add_argument("--profile", default=None, help="AWS profile name (defaults to AWS_PROFILE or standard credential chain)")
    p.add_argument("--region", default="us-east-1")
    p.add_argument("--bedrock-model-id", default="global.anthropic.claude-opus-5-6")
    p.add_argument("--display-model", default="anthropic/claude-opus-5.6")
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "run1" / "traces")
    p.add_argument("--replicates", type=int, default=2)
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()

    cases = json.loads((ROOT / "protocol" / "cases.json").read_text(encoding="utf-8"))["cases"]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(c, rep) for c in cases for rep in range(1, args.replicates + 1)]
    print(f"Generating {len(jobs)} traces for {args.display_model} ({args.bedrock_model_id} via AWS Bedrock {args.region})...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [
            ex.submit(
                run_one, c, rep,
                profile=args.profile, region=args.region,
                bedrock_model_id=args.bedrock_model_id,
                display_model=args.display_model, out_dir=args.out_dir,
            )
            for c, rep in jobs
        ]
        done = 0
        for f in concurrent.futures.as_completed(futs):
            done += 1
            res = f.result()
            if done % 12 == 0 or done == len(jobs) or res.startswith("ERR"):
                print(f"  [{done}/{len(jobs)}] {res}")


if __name__ == "__main__":
    main()
