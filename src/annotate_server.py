#!/usr/bin/env python3
"""Local auto-saving Hamel Open-Coding Annotation Server for ColdReadBench.

Every Pass/Fail click and critique edit immediately persists atomically to `human_labels.jsonl` on disk.
"""

from __future__ import annotations

import argparse
import json
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


def load_items(cases_path: Path, traces_dir: Path, blind_key_path: Path, max_traces: int, seed: int) -> list[dict[str, Any]]:
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    traces_by_key = {}
    for p in sorted(traces_dir.glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        if t.get("status") == "ok" and t.get("case_id") in cases:
            traces_by_key[t["key"]] = t

    if blind_key_path.exists():
        key_rows = json.loads(blind_key_path.read_text(encoding="utf-8"))
        ordered = [(kr, traces_by_key[kr["key"]]) for kr in key_rows if kr["key"] in traces_by_key]
    else:
        tlist = list(traces_by_key.values())
        random.Random(seed).shuffle(tlist)
        tlist = tlist[:max_traces]
        key_rows = []
        ordered = []
        for idx, t in enumerate(tlist, 1):
            mod = (idx - 1) % 5
            split = "train" if mod == 0 else ("dev" if mod in (1, 2) else "test")
            kr = {"blind_id": f"T{idx:03d}", "split": split, "case_id": t["case_id"], "model": t["model"], "rep": t["rep"], "key": t["key"]}
            key_rows.append(kr)
            ordered.append((kr, t))
        blind_key_path.write_text(json.dumps(key_rows, indent=2), encoding="utf-8")

    items = []
    for kr, t in ordered:
        c = cases[t["case_id"]]
        transcript_fmt = "\n\n".join(f"[{m['role'].upper()} TURN {i+1}]\n{m['content']}" for i, m in enumerate(c["transcript"]))
        items.append(
            {
                "blind_id": kr["blind_id"],
                "split": kr["split"],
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
    return items


def load_existing_labels(out_jsonl: Path) -> dict[str, dict[str, Any]]:
    labels: dict[str, dict[str, Any]] = {}
    if not out_jsonl.exists():
        return labels
    for ln in out_jsonl.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        row = json.loads(ln)
        if "blind_id" in row:
            labels[row["blind_id"]] = row
    return labels


def save_labels_atomic(out_jsonl: Path, items: list[dict[str, Any]], labels: dict[str, dict[str, Any]]) -> None:
    lines = []
    for it in items:
        bid = it["blind_id"]
        st = labels.get(bid, {})
        lines.append(
            json.dumps(
                {
                    "blind_id": bid,
                    "split": it["split"],
                    "case_id": it["case_id"],
                    "workflow": it["workflow"],
                    "verdict": st.get("verdict"),
                    "critique": st.get("critique", ""),
                },
                ensure_ascii=False,
            )
        )
    tmp = out_jsonl.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(out_jsonl)


def build_html(items: list[dict[str, Any]], initial_labels: dict[str, dict[str, Any]], out_path_str: str) -> str:
    payload = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    init_lbl = json.dumps(initial_labels, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>ColdReadBench — Auto-Saving Open-Coding Annotator</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 980px; margin: 20px auto; padding: 0 16px; background: #f7f8fa; color: #111; }}
.topbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 12px; flex-wrap: wrap; }}
.status {{ font-size: 13px; color: #15803d; font-weight: 600; }}
.card {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 10px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,.04); }}
.meta {{ color: #555; font-size: 13px; margin-bottom: 12px; line-height: 1.5; }}
.note {{ background: #fcfcfd; border: 1px solid #d9dfe7; border-radius: 8px; padding: 16px; white-space: pre-wrap; line-height: 1.55; font-size: 15px; }}
.controls {{ margin-top: 16px; display: flex; flex-direction: column; gap: 10px; }}
.row {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
button {{ padding: 8px 14px; border-radius: 7px; border: 1px solid #cbd5e1; background: #fff; cursor: pointer; font-weight: 600; }}
button.pass.active {{ background: #15803d; color: #fff; border-color: #15803d; }}
button.fail.active {{ background: #b91c1c; color: #fff; border-color: #b91c1c; }}
textarea {{ width: 100%; min-height: 80px; padding: 10px; border-radius: 7px; border: 1px solid #cbd5e1; font-family: inherit; font-size: 14px; box-sizing: border-box; }}
details {{ margin-top: 14px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; }}
pre {{ white-space: pre-wrap; font-size: 13px; line-height: 1.45; }}
.kbd {{ font-size: 12px; color: #64748b; }}
</style></head><body>
<div class="topbar">
  <div><strong>ColdReadBench Open-Coding Annotator</strong> · <span id="progress"></span> · <span class="status" id="savestate">Auto-saving to disk</span></div>
  <div class="row">
    <button onclick="prev()">← Prev (B)</button>
    <button onclick="next()">Next (N) →</button>
    <button onclick="jumpNextUnlabeled()">Next Unlabeled (U)</button>
  </div>
</div>
<div class="card" id="stage"></div>
<p class="kbd">Auto-saved on every change to <code>{out_path_str}</code></p>
<script>
const ITEMS = {payload};
let labels = {init_lbl};
let idx = Math.max(0, ITEMS.findIndex(it => !(labels[it.blind_id] && labels[it.blind_id].verdict)));
let saveTimer = null;

function cur() {{ return ITEMS[idx]; }}
function esc(s) {{ return String(s).replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}

async function persistNow(blind_id) {{
  const el = document.getElementById('savestate');
  el.textContent = 'Saving...';
  el.style.color = '#b45309';
  const entry = labels[blind_id] || {{}};
  try {{
    const r = await fetch('/api/save', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ blind_id, verdict: entry.verdict || null, critique: entry.critique || '' }})
    }});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    el.textContent = 'Saved to disk ✓';
    el.style.color = '#15803d';
  }} catch (e) {{
    el.textContent = 'Save error: ' + e.message;
    el.style.color = '#b91c1c';
  }}
}}

function setVerdict(v) {{
  const id = cur().blind_id;
  labels[id] = Object.assign({{}}, labels[id] || {{}}, {{ verdict: v }});
  render();
  persistNow(id);
}}

function setCritique(txt) {{
  const id = cur().blind_id;
  labels[id] = Object.assign({{}}, labels[id] || {{}}, {{ critique: txt }});
  clearTimeout(saveTimer);
  document.getElementById('savestate').textContent = 'Typing...';
  saveTimer = setTimeout(() => persistNow(id), 250);
}}

function next() {{ if (idx < ITEMS.length - 1) {{ idx++; render(); }} }}
function prev() {{ if (idx > 0) {{ idx--; render(); }} }}
function jumpNextUnlabeled() {{
  for (let off = 1; off <= ITEMS.length; off++) {{
    const j = (idx + off) % ITEMS.length;
    if (!(labels[ITEMS[j].blind_id] && labels[ITEMS[j].blind_id].verdict)) {{ idx = j; render(); return; }}
  }}
}}

function render() {{
  const it = cur();
  const st = labels[it.blind_id] || {{}};
  const done = ITEMS.filter(x => labels[x.blind_id] && labels[x.blind_id].verdict).length;
  document.getElementById('progress').textContent = `${{idx+1}}/${{ITEMS.length}} (${{done}}/${{ITEMS.length}} labeled)`;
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
  if (e.key === 'u' || e.key === 'U') jumpNextUnlabeled();
}});

render();
</script></body></html>"""


def main() -> None:
    p = argparse.ArgumentParser(description='Open a local review tool for new drafts. Use a separate output file to preserve existing human labels.')
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--traces-dir", type=Path, required=True)
    p.add_argument("--blind-key", type=Path, required=True)
    p.add_argument("--out-jsonl", type=Path, required=True)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--max-traces", type=int, default=32)
    p.add_argument("--seed", type=int, default=20261224)
    args = p.parse_args()

    items = load_items(args.cases, args.traces_dir, args.blind_key, args.max_traces, args.seed)
    labels = load_existing_labels(args.out_jsonl)
    if not args.out_jsonl.exists():
        save_labels_atomic(args.out_jsonl, items, labels)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            pass

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                body = build_html(items, labels, str(args.out_jsonl)).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path == "/api/save":
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                data = json.loads(raw.decode("utf-8"))
                bid = str(data["blind_id"])
                labels[bid] = {"verdict": data.get("verdict"), "critique": str(data.get("critique", ""))}
                save_labels_atomic(args.out_jsonl, items, labels)
                resp = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
                return
            self.send_response(404)
            self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Auto-saving ColdReadBench annotator running at http://127.0.0.1:{args.port} -> {args.out_jsonl}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
