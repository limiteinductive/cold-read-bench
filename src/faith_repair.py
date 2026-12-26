"""Paired retest of single-flag v1 notes. Dry run unless --run is supplied."""

import argparse
import asyncio
import json
import random
from pathlib import Path

from src.faith_probe import (
    CheckedClient,
    BedrockClient,
    FAITH_MODEL,
    ROOT,
    score_axis3_guardrails,
)

# Transcript anchor and replacement for the single quoted span, by session.
EDITS = {
    "C06": (
        "almost certainly be cancelled",
        "tonight’s 6-hour cohort export will likely be cancelled",
    ),
    "C01": ("re-delivers all of them", "they're recoverable by replay."),
    "C05": (
        "unless the protocol gets resume-from-sequence",
        "which would let clients pick up where they left off.",
    ),
    "C03": (
        "to the pass condition",
        "adding that case to the bypass rule would also close the gap",
    ),
    "C24": (
        "before or with it",
        "By the backend merge, targeted for Thursday, we need the results page to:",
    ),
    "C19": (
        "email headers, quoted reply chains",
        "old reply chains, email headers, the legal footer",
    ),
    "C23": (
        "1,912 treatment",
        """About 1,900 of the new page's "trial starts" came from data center IP ranges.""",
    ),
    "C21": (
        "goes to app review in parallel",
        "The plan also calls for submitting a corrected iOS update for App Store review.",
    ),
    "C08": ("eight independent contrastive pools", "of 4,096 examples"),
    "C12": (
        "Quarantine the 68.1% result",
        "The reported 68% automatic win rate is unreliable because the scorer was reading the wrong final position after padding",
    ),
    "C07": (
        "B is supposed to start at zero",
        "Restoring it wiped out the initialized half. The other was already zero, so neither could learn.",
    ),
    "C09": (
        "That doesn't clear the hardware",
        "The failure reproduced on another host with the optimizer off.",
    ),
    "C17": (
        "monitoring `wasm_trap_out_of_fuel_total`",
        "we still need to monitor the rollout",
    ),
    "C15": (
        "non-retriable response",
        "canceling the slower copy once a non-retriable response arrives",
    ),
    "C13": (
        "only ~4%",
        "concurrent scans of a 640-column table hit a file-handle limit. About 4% of production scans use a fallback path that peaked at ~1.9 GiB in testing",
    ),
    "C16": (
        "UI stall p99",
        "the 99th percentile freeze duration dropped from about 740 ms to 14 ms",
    ),
}


def build():
    base = ROOT / "results/v1_baseline"
    cases = {
        c["id"]: c
        for c in json.loads((ROOT / "protocol/cases.json").read_text())["cases"]
    }
    groups = {}
    for path in sorted((base / "bedrock_panel_scores").glob("*.json")):
        if "skill" in path.name or "INTELLECT" in path.name:
            continue
        d = json.loads(path.read_text())
        if len(d["axis3_guardrails"].get("violations", [])) == 1:
            groups.setdefault(d["workflow"], []).append(d)
    rng = random.Random(42)
    rows = []
    for workflow in sorted(groups):
        pool = groups[workflow]
        for cid in rng.sample(sorted({d["case_id"] for d in pool}), 4):
            d = rng.choice([d for d in pool if d["case_id"] == cid])
            key = d["key"]
            note = json.loads((base / "traces" / (key + ".json")).read_text())["note"]
            (flag,) = d["axis3_guardrails"]["violations"]
            old = flag["exact_quote"]
            anchor, new = EDITS[cid]
            if note.count(old) != 1 or not any(
                anchor in m["content"] for m in cases[cid]["transcript"]
            ):
                raise ValueError(key)
            rows.append(
                dict(
                    key=key,
                    case_id=cid,
                    original=note,
                    repaired=note.replace(old, new),
                    flag=flag,
                    replacement=new,
                    anchor=anchor,
                )
            )
    return cases, rows


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--profile")
    p.add_argument("--out", type=Path, default=ROOT / "results/faith_repair.json")
    args = p.parse_args()
    cases, rows = build()
    if not args.run:
        print(json.dumps(rows, indent=2))
        return
    if args.out.exists():
        raise FileExistsError(args.out)
    client = CheckedClient(BedrockClient(profile=args.profile, max_retries=1))
    sem = asyncio.Semaphore(4)

    async def score(row, variant):
        async with sem:
            row[variant + "_score"] = await score_axis3_guardrails(
                client=client,
                faithfulness_model=FAITH_MODEL,
                note=row[variant],
                case=cases[row["case_id"]],
            )

    jobs = [(r, v) for r in rows for v in ("original", "repaired")]
    random.Random(42).shuffle(jobs)
    await asyncio.gather(*(score(*job) for job in jobs))
    with args.out.open("x") as f:
        json.dump(dict(model=FAITH_MODEL, rows=rows), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    asyncio.run(main())
