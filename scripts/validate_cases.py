#!/usr/bin/env python3
"""Check draft sessions and optionally write a merged draft. Published inputs are in protocol/cases.json."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

VALID_WORKFLOWS = {"incident_postmortem", "ml_debug_note", "pr_arch_handoff", "interactive_30s"}
VALID_QTYPES = {"decision", "mechanism", "metric_scale", "caveat"}
REQ_KEYS = {
    "id",
    "workflow",
    "title",
    "target_reader",
    "word_bounds",
    "max_chunk_words",
    "transcript",
    "insider_traps",
    "exam_questions",
    "ground_truth_facts",
}


def validate_case(c: dict, idx: int, src: Path) -> list[str]:
    errs: list[str] = []
    missing = REQ_KEYS - set(c.keys())
    if missing:
        return [f"{src.name}[{idx}]: missing keys {sorted(missing)}"]
    cid = c["id"]
    if c["workflow"] not in VALID_WORKFLOWS:
        errs.append(f"{cid}: invalid workflow {c['workflow']!r}")
    wb = c["word_bounds"]
    if not (isinstance(wb, list) and len(wb) == 2 and 30 <= wb[0] < wb[1] <= 700):
        errs.append(f"{cid}: invalid word_bounds {wb!r}")
    tr = c["transcript"]
    if not isinstance(tr, list) or len(tr) < 6:
        errs.append(f"{cid}: transcript needs >=6 turns, got {len(tr) if isinstance(tr, list) else type(tr)}")
    else:
        if tr[0].get("role") != "user" or tr[-1].get("role") != "user":
            errs.append(f"{cid}: transcript must start and end with role='user'")
        for t_i, m in enumerate(tr):
            if m.get("role") not in {"user", "assistant"} or not str(m.get("content", "")).strip():
                errs.append(f"{cid}: turn {t_i} invalid role/content")
        total_words = sum(len(str(m.get("content", "")).split()) for m in tr)
        if total_words < 380:
            errs.append(f"{cid}: transcript too short ({total_words} words < 380); needs rich messy insider context")
        full_tr_text = "\n".join(str(m.get("content", "")) for m in tr)
        traps = c["insider_traps"]
        if not isinstance(traps, list) or len(traps) < 5:
            errs.append(f"{cid}: need >=5 insider_traps, got {len(traps) if isinstance(traps, list) else 0}")
        else:
            missing_traps = [t for t in traps if str(t).lower() not in full_tr_text.lower()]
            if missing_traps:
                errs.append(f"{cid}: insider_traps not found in transcript: {missing_traps}")

    qs = c["exam_questions"]
    if not isinstance(qs, list) or len(qs) != 4:
        errs.append(f"{cid}: need exactly 4 exam_questions, got {len(qs) if isinstance(qs, list) else 0}")
    else:
        seen_q = set()
        for q in qs:
            for k in ("id", "type", "question", "gold_answer"):
                if k not in q or not str(q[k]).strip():
                    errs.append(f"{cid}: exam_question missing {k}")
            if q.get("type") not in VALID_QTYPES:
                errs.append(f"{cid}/{q.get('id')}: invalid type {q.get('type')!r}")
            if q.get("id") in seen_q:
                errs.append(f"{cid}: duplicate question id {q.get('id')}")
            seen_q.add(q.get("id"))

    facts = c["ground_truth_facts"]
    if not isinstance(facts, list) or len(facts) < 5:
        errs.append(f"{cid}: need >=5 ground_truth_facts")
    return errs


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("shards", nargs="+", type=Path)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.out and args.out.resolve() == (root / "protocol/cases.json").resolve():
        p.error("Choose a separate draft output. protocol/cases.json contains the archived evaluation inputs.")
    drafts = (root / "data/shards").resolve()
    if any(drafts in path.resolve().parents for path in args.shards):
        print("These are historical drafts. For the published sessions use protocol/cases.json.", file=sys.stderr)

    all_cases: list[dict] = []
    seen_ids: set[str] = set()
    errs: list[str] = []

    for shard in args.shards:
        data = json.loads(shard.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("cases", [])
        for i, c in enumerate(items):
            errs.extend(validate_case(c, i, shard))
            cid = str(c.get("id", ""))
            if cid in seen_ids:
                errs.append(f"{shard.name}: duplicate case id {cid}")
            seen_ids.add(cid)
            all_cases.append(c)

    if errs:
        print(f"VALIDATION FAILED ({len(errs)} errors):", file=sys.stderr)
        for e in errs[:40]:
            print("  -", e, file=sys.stderr)
        return 1

    all_cases.sort(key=lambda x: x["id"])
    counts = Counter(c["workflow"] for c in all_cases)
    word_counts = [sum(len(m["content"].split()) for m in c["transcript"]) for c in all_cases]
    print(
        f"VALIDATED {len(all_cases)} cases cleanly: {dict(counts)} | "
        f"transcript words min={min(word_counts)}, med={sorted(word_counts)[len(word_counts)//2]}, max={max(word_counts)}"
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"version": "1.0", "cases": all_cases}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {len(all_cases)} cases -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
