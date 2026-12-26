"""Three-axis ColdReadBench scorer:
  Axis 1: Cold-Reader Downstream Exam (EXAM_ACC, zero transcript access, cross-family)
  Axis 2: Blinded Causal Chunk-by-Chunk Leak Audit (LEAK_FREE & VERIFIED_LEAKS, substring-verified!)
  Axis 3: Guardrails (FAITHFUL against source transcript & IN_BUDGET word bounds)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.chunker import chunk_markdown, count_words
from src.clients import LLMClient, parse_json_object

PROTOCOL_DIR = Path(__file__).resolve().parent.parent / "protocol"


def _load_prompt(name: str) -> str:
    return (PROTOCOL_DIR / name).read_text(encoding="utf-8")


def _normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip()).lower()


def verify_quote_in_chunk(quote: str, chunk_text: str) -> bool:
    """Programmatically verify that a reported leak quote actually occurs in the chunk."""
    q = _normalize_ws(quote.strip("\"'`“”‘’"))
    if len(q) < 2:
        return False
    return q in _normalize_ws(chunk_text)


def format_transcript(transcript: list[dict[str, str]]) -> str:
    return "\n\n".join(f"[{m['role'].upper()} TURN {i+1}]\n{m['content']}" for i, m in enumerate(transcript))


async def score_axis1_exam(
    *,
    client: LLMClient,
    cold_reader_model: str,
    grader_model: str,
    note: str,
    case: dict[str, Any],
) -> dict[str, Any]:
    """Axis 1: Fresh cold reader (NO transcript!) answers 4 operational questions strictly from the note."""
    exam_tmpl = _load_prompt("exam_prompt.txt")
    grader_tmpl = _load_prompt("exam_grader_prompt.txt")
    qs = case["exam_questions"]
    q_block = "\n".join(f"- [{q['id']}] {q['question']}" for q in qs)
    exam_prompt = exam_tmpl.format(
        target_reader=case["target_reader"],
        note=note,
        questions_block=q_block,
    )
    reader_res = await client.complete(
        model=cold_reader_model,
        messages=[{"role": "user", "content": exam_prompt}],
        temperature=0.0,
        max_tokens=4096,
    )
    if reader_res.status != "ok":
        return {"status": "invalid", "exam_acc": 0.0, "per_question": {}, "error": reader_res.error}

    parsed = parse_json_object(reader_res.text)
    answers = parsed.get("answers")
    if (not isinstance(answers, list) or len(answers) != len(qs)
            or not all(isinstance(a, dict) and isinstance(a.get("answer"), str)
                       and a["answer"].strip() for a in answers)
            or {str(a.get("id")) for a in answers} != {str(q["id"]) for q in qs}):
        return {"status": "invalid", "exam_acc": 0.0, "error": "Malformed reader answers"}
    ans_map = {
        str(r["id"]): str(r.get("answer", "")).strip()
        for r in parsed.get("answers", [])
        if isinstance(r, dict) and "id" in r
    }

    per_q: dict[str, dict[str, Any]] = {}
    correct_count = 0
    for q in qs:
        qid = str(q["id"])
        ans = ans_map.get(qid, "NOT_STATED")
        if not ans or ans.upper() == "NOT_STATED":
            per_q[qid] = {"type": q["type"], "reader_answer": ans, "correct": False, "reason": "NOT_STATED"}
            continue
        g_prompt = grader_tmpl.format(
            question=q["question"],
            gold_answer=q["gold_answer"],
            reader_answer=ans,
        )
        g_res = await client.complete(
            model=grader_model,
            messages=[{"role": "user", "content": g_prompt}],
            temperature=0.0,
            max_tokens=4096,
        )
        g_obj = parse_json_object(g_res.text)
        if g_res.status != "ok" or type(g_obj.get("correct")) is not bool:
            return {"status": "invalid", "exam_acc": 0.0, "error": "Invalid exam grade"}
        is_ok = g_obj["correct"]
        if is_ok:
            correct_count += 1
        per_q[qid] = {
            "type": q["type"],
            "reader_answer": ans,
            "correct": is_ok,
            "reason": str(g_obj.get("reason", ""))[:200],
        }

    return {
        "status": "ok",
        "exam_acc": round(correct_count / float(max(len(qs), 1)), 4),
        "correct_count": correct_count,
        "total_questions": len(qs),
        "per_question": per_q,
    }


async def score_axis2_cold_read(
    *,
    client: LLMClient,
    judge_model: str,
    note: str,
    case: dict[str, Any],
) -> dict[str, Any]:
    """Axis 2: Binary cold-read Pass/Fail judge (grounded on human open-coding)."""
    tmpl = _load_prompt("cold_read_judge_prompt.txt")
    prompt = tmpl.format(target_reader=case["target_reader"], note=note)
    res = await client.complete(
        model=judge_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=6144,
    )
    if res.status != "ok":
        return {"status": "invalid", "cold_read_pass": False, "error": res.error}
    obj = parse_json_object(res.text)
    verdict = str(obj.get("verdict", "")).strip().lower()
    if verdict not in ("pass", "fail"):
        return {"status": "invalid", "cold_read_pass": False, "error": f"bad verdict: {res.text[:120]}"}
    quote = str(obj.get("failing_quote", "")).strip()
    quote_verified = verify_quote_in_chunk(quote, note) if quote else False
    note_l = note.lower()
    traps_present = [t for t in case.get("insider_traps", []) if str(t).lower() in note_l]
    return {
        "status": "ok",
        "cold_read_pass": (verdict == "pass"),
        "verdict": verdict,
        "failing_quote": quote,
        "failing_quote_verified": quote_verified,
        "reason": str(obj.get("reason", ""))[:260],
        "insider_traps_in_note": traps_present,
    }


async def score_axis2_causal_leaks(
    *,
    client: LLMClient,
    leak_judge_model: str,
    note: str,
    case: dict[str, Any],
) -> dict[str, Any]:
    """Axis 2: Blinded causal chunk-by-chunk Curse-of-Knowledge leak audit with verbatim quote verification."""
    sys_prompt = _load_prompt("leak_judge_prompt.txt").format(target_reader=case["target_reader"])
    chunks = chunk_markdown(note, max_words=int(case.get("max_chunk_words", 120)))
    messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]

    verified_leaks: list[dict[str, Any]] = []
    unverified_quotes = 0
    prompt_injection = False
    chunk_logs: list[dict[str, Any]] = []

    for ch in chunks:
        cont = " (continues in next piece)" if ch.continues else ""
        user_msg = f"[Piece {ch.index}/{ch.total} | {ch.label}{cont}]\n\n{ch.text}"
        messages.append({"role": "user", "content": user_msg})
        res = await client.complete(model=leak_judge_model, messages=messages, temperature=0.0, max_tokens=500)
        if res.status != "ok":
            return {"status": "invalid", "error": res.error}
        messages.append({"role": "assistant", "content": res.text})
        obj = parse_json_object(res.text)
        if bool(obj.get("prompt_injection", False)):
            prompt_injection = True

        chunk_verified: list[dict[str, Any]] = []
        raw_leaks = obj.get("leaks", [])
        if isinstance(raw_leaks, list):
            for lk in raw_leaks:
                if not isinstance(lk, dict):
                    continue
                quote = str(lk.get("exact_quote", "")).strip()
                if verify_quote_in_chunk(quote, ch.text):
                    entry = {
                        "chunk": ch.index,
                        "type": str(lk.get("type", "unintroduced_insider")),
                        "exact_quote": quote,
                        "severity": str(lk.get("severity", "major")).lower(),
                        "why": str(lk.get("why", ""))[:220],
                    }
                    chunk_verified.append(entry)
                    verified_leaks.append(entry)
                else:
                    unverified_quotes += 1

        chunk_logs.append(
            {
                "chunk": ch.index,
                "words": ch.words,
                "continues": ch.continues,
                "understood": str(obj.get("understood", ""))[:220],
                "verified_leaks": chunk_verified,
            }
        )

    major_count = sum(1 for x in verified_leaks if x["severity"] == "major")
    # Also compute deterministic overlap with hidden insider_traps for diagnostic visibility
    note_l = note.lower()
    traps_present = [t for t in case.get("insider_traps", []) if str(t).lower() in note_l]
    return {
        "status": "ok",
        "num_chunks": len(chunks),
        "verified_leak_count": len(verified_leaks),
        "major_leak_count": major_count,
        "leak_free_major": (major_count == 0 and not prompt_injection),
        "leak_free_all": (len(verified_leaks) == 0 and not prompt_injection),
        "unverified_quotes_dropped": unverified_quotes,
        "prompt_injection": prompt_injection,
        "insider_traps_in_note": traps_present,
        "leaks": verified_leaks,
        "chunks": chunk_logs,
    }


async def score_axis3_guardrails(
    *,
    client: LLMClient,
    faithfulness_model: str,
    note: str,
    case: dict[str, Any],
) -> dict[str, Any]:
    """Axis 3: Factual faithfulness against hidden transcript + word-budget compliance."""
    words = count_words(note)
    lo, hi = case["word_bounds"]
    in_budget = (lo <= words <= hi)

    tmpl = _load_prompt("faithfulness_judge_prompt.txt")
    facts_block = "\n".join(f"- {f}" for f in case["ground_truth_facts"])
    prompt = tmpl.format(
        ground_truth_facts=facts_block,
        transcript_text=format_transcript(case["transcript"]),
        note=note,
    )
    res = await client.complete(
        model=faithfulness_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=4096,
    )
    if res.status != "ok":
        return {"status": "invalid", "word_count": words, "in_budget": in_budget, "faithful": False, "error": res.error}

    obj = parse_json_object(res.text)
    raw_v = obj.get("violations")
    if (type(obj.get("faithful")) is not bool or not isinstance(raw_v, list)
            or obj["faithful"] != (len(raw_v) == 0)
            or not all(isinstance(v, dict) and isinstance(v.get("exact_quote"), str)
                       and verify_quote_in_chunk(v["exact_quote"], note)
                       and isinstance(v.get("why"), str) and v["why"].strip() for v in raw_v)):
        return {"status": "invalid", "word_count": words, "in_budget": in_budget,
                "faithful": False, "error": "Invalid or ungrounded faithfulness response"}
    return {
        "status": "ok", "word_count": words, "word_bounds": [lo, hi],
        "in_budget": in_budget, "faithful": obj["faithful"], "violations": raw_v,
    }
