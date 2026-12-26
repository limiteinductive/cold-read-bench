#!/usr/bin/env python3
"""Generate ColdReadBench candidate traces via Google Vertex AI REST API (e.g., gemini-4-carbon)."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def get_token() -> str:
    return subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()


def to_vertex_contents(transcript: list[dict[str, str]]) -> list[dict]:
    out = []
    for m in transcript:
        role = "model" if m["role"] == "assistant" else "user"
        out.append({"role": role, "parts": [{"text": m["content"]}]})
    return out


def run_one(
    case: dict,
    rep: int,
    *,
    project: str,
    location: str,
    vertex_model: str,
    display_model: str,
    token: str,
    out_dir: Path,
) -> str:
    safe = display_model.replace("/", "__")
    key = f"{safe}__{case['id']}__r{rep}"
    out_path = out_dir / f"{key}.json"
    if out_path.exists():
        return f"cached {key}"

    if location == "global":
        url = f"https://aiplatform.googleapis.com/v1/projects/{project}/locations/global/publishers/google/models/{vertex_model}:generateContent"
    else:
        url = f"https://{location}-aiplatform.googleapis.com/v1/projects/{project}/locations/{location}/publishers/google/models/{vertex_model}:generateContent"

    payload = json.dumps(
        {
            "contents": to_vertex_contents(case["transcript"]),
            "generationConfig": {"temperature": 0.6, "maxOutputTokens": 8192},
        }
    ).encode("utf-8")

    last_err = ""
    for attempt in range(5):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cand = (data.get("candidates") or [{}])[0]
            parts = cand.get("content", {}).get("parts", [])
            # Exclude thought parts (`thought: true`), keep visible text parts
            text = "\n".join(
                p["text"] for p in parts if isinstance(p, dict) and "text" in p and not p.get("thought")
            ).strip()
            finish = cand.get("finishReason", "UNKNOWN")
            status = "ok" if (finish == "STOP" and text) else ("truncated" if finish == "MAX_TOKENS" else "invalid")
            tr = {
                "key": key,
                "model": display_model,
                "provider": f"vertex-ai:{location}:{vertex_model}",
                "case_id": case["id"],
                "workflow": case["workflow"],
                "rep": rep,
                "status": status,
                "note": text,
                "finish_reason": finish,
                "error": "",
            }
            out_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")
            return f"ok {key} ({len(text.split())}w)"
        except Exception as exc:
            last_err = str(exc)[:240]
            time.sleep(min(2.0 * (2**attempt), 20.0))

    tr = {
        "key": key,
        "model": display_model,
        "provider": f"vertex-ai:{location}:{vertex_model}",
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
    p = argparse.ArgumentParser(description='Paid Vertex AI generation. Write new updates into a fresh traces directory.')
    p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", ""), help="GCP project ID (or set GOOGLE_CLOUD_PROJECT)")
    p.add_argument("--location", default="global")
    p.add_argument("--vertex-model", default="gemini-4-carbon")
    p.add_argument("--display-model", default="google/gemini-4-carbon")
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "run1" / "traces")
    p.add_argument("--replicates", type=int, default=2)
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    if not args.project:
        raise SystemExit("Pass --project or set GOOGLE_CLOUD_PROJECT")

    cases = json.loads((ROOT / "protocol" / "cases.json").read_text(encoding="utf-8"))["cases"]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    token = get_token()
    jobs = [(c, rep) for c in cases for rep in range(1, args.replicates + 1)]
    print(f"Generating {len(jobs)} traces for {args.display_model} ({args.vertex_model} via Vertex AI {args.project}/{args.location})...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [
            ex.submit(
                run_one, c, rep,
                project=args.project, location=args.location,
                vertex_model=args.vertex_model, display_model=args.display_model,
                token=token, out_dir=args.out_dir,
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
