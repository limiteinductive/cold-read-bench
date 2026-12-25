"""Deterministic sequential Markdown chunker for causal-read evaluation.

Standalone stdlib implementation inspired by limiteinductive/agent-skills/causal-read,
with standalone **Bold** heading binding so short bold section titles never strand at chunk ends.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_WORD = re.compile(r"[^\s]{1,16}")
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_STANDALONE_BOLD = re.compile(r"^\s*\*\*[^*\n]{1,100}\*\*\s*:?\s*$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9`\"'(])")


@dataclass(frozen=True)
class Chunk:
    index: int  # 1-based
    total: int
    label: str
    text: str
    words: int
    continues: bool


def count_words(text: str) -> int:
    return len(_WORD.findall(text))


def _is_heading(block: str) -> tuple[bool, str]:
    s = block.strip()
    if "\n" in s:
        return False, ""
    m = _ATX.match(s)
    if m:
        return True, m.group(2).strip()[:60]
    if _STANDALONE_BOLD.match(s) and not s.rstrip("* :").endswith((".", "!", "?")) and count_words(s) <= 10:
        return True, s.strip("* :")[:60]
    return False, ""


def _split_long_block(block: str, limit: int) -> list[str]:
    if count_words(block) <= limit:
        return [block]
    sentences = _SENTENCE_END.split(block)
    pieces: list[str] = []
    buf = ""
    for sent in sentences:
        cand = f"{buf} {sent}".strip() if buf else sent
        if buf and count_words(cand) > limit:
            pieces.append(buf)
            buf = sent
        else:
            buf = cand
    if buf:
        pieces.append(buf)
    # Fallback hard word split if a single sentence still exceeds limit
    out: list[str] = []
    for p in pieces:
        if count_words(p) <= limit:
            out.append(p)
        else:
            toks = p.split()
            for i in range(0, len(toks), limit):
                out.append(" ".join(toks[i : i + limit]))
    return out


def chunk_markdown(text: str, *, max_words: int = 120) -> list[Chunk]:
    """Split a Markdown note into sequential causal-read chunks without lookahead."""
    raw_blocks = [b.strip() for b in re.split(r"\n[ \t]*\n+", text.strip()) if b.strip()]
    if not raw_blocks:
        return []

    chunks_raw: list[tuple[str, str, int, bool]] = []
    buf_parts: list[str] = []
    buf_words = 0
    lead_heading = ""
    cur_label = "Opening"

    def flush(continues: bool = False) -> None:
        nonlocal buf_parts, buf_words
        if buf_parts:
            joined = "\n\n".join(buf_parts)
            chunks_raw.append((cur_label, joined, count_words(joined), continues))
            buf_parts = []
            buf_words = 0

    for blk in raw_blocks:
        is_h, lbl = _is_heading(blk)
        if is_h:
            if buf_parts and buf_words >= 35:
                flush()
            cur_label = lbl or cur_label
            lead_heading = f"{lead_heading}\n\n{blk}".strip() if lead_heading else blk
            continue

        lead_w = count_words(lead_heading) if lead_heading else 0
        blk_w = count_words(blk)
        if buf_parts and buf_words + lead_w + blk_w > max_words:
            flush()

        pieces = _split_long_block(blk, max(max_words - lead_w, max_words // 2))
        if lead_heading:
            pieces[0] = f"{lead_heading}\n\n{pieces[0]}"
            lead_heading = ""

        for i, piece in enumerate(pieces):
            pw = count_words(piece)
            if buf_parts and buf_words + pw > max_words:
                flush(continues=(i > 0))
            buf_parts.append(piece)
            buf_words += pw
            if i < len(pieces) - 1:
                flush(continues=True)

    if lead_heading:
        buf_parts.append(lead_heading)
    flush()

    n = len(chunks_raw)
    return [
        Chunk(index=i + 1, total=n, label=lbl, text=txt, words=w, continues=cont)
        for i, (lbl, txt, w, cont) in enumerate(chunks_raw)
    ]
