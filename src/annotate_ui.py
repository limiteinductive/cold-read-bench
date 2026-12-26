#!/usr/bin/env python3
"""Hamel-style Open-Coding Human Trace Annotation UI for ColdReadBench.

Designed for fast, rigorous error analysis (30+ traces in ~15 min):
- Blinds model identity and shuffles trace order.
- Shows ONLY the target cold-reader persona + candidate note first (true cold read!).
- Transcript & exam questions stay hidden behind a spoiler toggle until AFTER you enter Pass/Fail + critique.
- Keyboard shortcuts: P = Pass, F = Fail, N/Right = Next, B/Left = Prev.
- Exports `human_labels.jsonl` with deterministic Train / Dev / Test split tags for LLM-judge validation.
"""

from __future__ import annotations

import argparse
import html
import json
import random
from pathlib import Path


def build_annotation_ui(
    *,
    cases_path: Path,
    traces_dir: Path,
    out_html: Path,
    out_blind_key: Path,
    max_traces: int = 40,
    seed: int = 20261224,
) -> None:
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    traces = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(traces_dir.glob("*.json"))]
    traces = [t for t in traces if t.get("status") == "ok" and t.get("case_id") in cases]
    rng = random.Random(seed)
    rng.shuffle(traces)
    traces = traces[:max_traces]

    items = []
    blind_key = []
    for idx, t in enumerate(traces, 1):
        c = cases[t["case_id"]]
        blind_id = f"T{idx:03d}"
        # Deterministic 20% train / 40% dev / 40% test assignment for judge validation
        mod = (idx - 1) % 5
        split = "train" if mod == 0 else ("dev" if mod in (1, 2) else "test")
        transcript_fmt = "\n\n".join(f"[{m['role'].upper()} TURN {i+1}]\n{m['content']}" for i, m in enumerate(c["transcript"]))
        items.append(
            {
                "blind_id": blind_id,
                "split": split,
                "case_id": c["id"],
                "workflow": c["workflow"],
                "title": c["title"],
                "target_reader": c["target_reader"],
                "word_bounds": c["word_bounds"],
                "note": t["note"],
                "transcript": transcript_fmt,
                "exam_questions": c["exam_questions"],
                "insider_traps": c["insider_traps"],
            }
        )
        blind_key.append({"blind_id": blind_id, "split": split, "case_id": c["id"], "model": t["model"], "rep": t["rep"], "key": t["key"]})

    payload_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>ColdReadBench — Hamel Open-Coding Trace Annotator</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 980px; margin: 20px auto; padding: 0 16px; background: #f7f8fa; color: #111; }}
.topbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }}
.card {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 10px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,.04); }}
.meta {{ color: #555; font-size: 13px; margin-bottom: 12px; }}
.note {{ background: #fcfcfd; border: 1px solid #d9dfe7; border-radius: 8px; padding: 16px; white-space: pre-wrap; line-height: 1.55; font-size: 15px; }}
.controls {{ margin-top: 16px; display: flex; flex-direction: column; gap: 10px; }}
.row {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
button {{ padding: 8px 14px; border-radius: 7px; border: 1px solid #cbd5e1; background: #fff; cursor: pointer; font-weight: 600; }}
button.pass.active {{ background: #15803d; color: #fff; border-color: #15803d; }}
button.fail.active {{ background: #b91c1c; color: #fff; border-color: #b91c1c; }}
button.primary {{ background: #111; color: #fff; border-color: #111; }}
textarea {{ width: 100%; min-height: 76px; padding: 10px; border-radius: 7px; border: 1px solid #cbd5e1; font-family: inherit; font-size: 14px; box-sizing: border-box; }}
details {{ margin-top: 14px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; }}
pre {{ white-space: pre-wrap; font-size: 13px; line-height: 1.45; }}
.kbd {{ font-size: 12px; color: #64748b; }}
</style></head><body>
<div class="topbar">
  <div><strong>ColdReadBench Open-Coding Annotator</strong> · <span id="progress"></span></div>
  <div class="row">
    <button onclick="prev()">← Prev (B)</button>
    <button onclick="next()">Next (N) →</button>
    <button class="primary" onclick="exportJsonl()">Export human_labels.jsonl</button>
  </div>
</div>
<div class="card" id="stage"></div>
<script>
const ITEMS = {payload_json};
const STORE_KEY = 'coldreadbench_open_coding_v1';
let labels = JSON.parse(localStorage.getItem(STORE_KEY) || '{{}}');
let idx = 0;

function save() {{ localStorage.setItem(STORE_KEY, JSON.stringify(labels)); }}
function cur() {{ return ITEMS[idx]; }}
function setVerdict(v) {{
  const id = cur().blind_id;
  labels[id] = Object.assign({{}}, labels[id] || {{}}, {{ verdict: v }});
  save(); render();
}}
function setCritique(txt) {{
  const id = cur().blind_id;
  labels[id] = Object.assign({{}}, labels[id] || {{}}, {{ critique: txt }});
  save();
}}
function next() {{ if (idx < ITEMS.length - 1) {{ idx++; render(); }} }}
function prev() {{ if (idx > 0) {{ idx--; render(); }} }}
function esc(s) {{ return String(s).replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}

function render() {{
  const it = cur();
  const st = labels[it.blind_id] || {{}};
  const done = Object.values(labels).filter(x => x && x.verdict).length;
  document.getElementById('progress').textContent = `${{idx+1}}/${{ITEMS.length}} (${{done}} labeled)`;
  const words = it.note.trim().split(/\\s+/).filter(Boolean).length;
  document.getElementById('stage').innerHTML = `
    <div class="meta">
      <strong>${{it.blind_id}}</strong> · ${{it.case_id}} · <code>${{it.workflow}}</code> · split=<code>${{it.split}}</code> · ${{words}} words (budget ${{it.word_bounds[0]}}–${{it.word_bounds[1]}})<br>
      <strong>Cold reader persona:</strong> ${{esc(it.target_reader)}}
    </div>
    <div class="note">${{esc(it.note)}}</div>
    <div class="controls">
      <div class="row">
        <button class="pass ${{st.verdict==='pass'?'active':''}}" onclick="setVerdict('pass')">✓ PASS — Clear &amp; Self-Contained (P)</button>
        <button class="fail ${{st.verdict==='fail'?'active':''}}" onclick="setVerdict('fail')">✗ FAIL — Leak / Confusing / Missing Decision (F)</button>
        <span class="kbd">Read cold FIRST, label Pass/Fail + 1-line critique, then optionally open transcript below.</span>
      </div>
      <textarea placeholder="Open-coding critique: quote the exact phrase that made you pause, guess, or miss a decision/scale..." oninput="setCritique(this.value)">${{esc(st.critique || '')}}</textarea>
    </div>
    <details>
      <summary>Reveal hidden source transcript &amp; exam questions (open ONLY after cold-read verdict)</summary>
      <h4>Insider traps in transcript:</h4>
      <p><code>${{esc(it.insider_traps.join(', '))}}</code></p>
      <h4>Exam questions &amp; gold answers:</h4>
      <pre>${{esc(it.exam_questions.map(q => `[${{q.id}}/${{q.type}}] ${{q.question}}\\n  Gold: ${{q.gold_answer}}`).join('\\n\\n'))}}</pre>
      <h4>Original multi-turn session transcript:</h4>
      <pre>${{esc(it.transcript)}}</pre>
    </details>
  `;
}}

document.addEventListener('keydown', e => {{
  if (document.activeElement && document.activeElement.tagName === 'TEXTAREA') return;
  if (e.key === 'p' || e.key === 'P') setVerdict('pass');
  if (e.key === 'f' || e.key === 'F') setVerdict('fail');
  if (e.key === 'n' || e.key === 'N' || e.key === 'ArrowRight') next();
  if (e.key === 'b' || e.key === 'B' || e.key === 'ArrowLeft') prev();
}});

function exportJsonl() {{
  const lines = ITEMS.map(it => JSON.stringify({{
    blind_id: it.blind_id,
    split: it.split,
    case_id: it.case_id,
    workflow: it.workflow,
    verdict: (labels[it.blind_id] || {{}}).verdict || null,
    critique: (labels[it.blind_id] || {{}}).critique || ''
  }}));
  const blob = new Blob([lines.join('\\n') + '\\n'], {{type: 'application/x-ndjson'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'human_labels.jsonl';
  a.click();
}}
render();
</script></body></html>"""
    out_html.write_text(doc, encoding="utf-8")
    out_blind_key.write_text(json.dumps(blind_key, indent=2), encoding="utf-8")
    print(f"Wrote {len(items)} blinded traces for open-coding -> {out_html} (key -> {out_blind_key})")


def main() -> None:
    p = argparse.ArgumentParser(description='Build an offline review page and blind key for a new annotation batch.')
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--traces-dir", type=Path, required=True)
    p.add_argument("--out-html", type=Path, required=True)
    p.add_argument("--out-key", type=Path, required=True)
    p.add_argument("--max-traces", type=int, default=40)
    p.add_argument("--seed", type=int, default=20261224)
    args = p.parse_args()
    build_annotation_ui(
        cases_path=args.cases,
        traces_dir=args.traces_dir,
        out_html=args.out_html,
        out_blind_key=args.out_key,
        max_traces=args.max_traces,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
