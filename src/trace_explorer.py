#!/usr/bin/env python3
"""Build a self-contained interactive ColdReadBench v1 Trace Explorer (`results/v1_baseline/explorer.html`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_explorer(cases_path: Path, traces_dir: Path, scores_dir: Path, summary_path: Path, out_html: Path) -> None:
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    models = [m for m, _ in sorted(summary["by_model"].items(), key=lambda kv: -kv[1]["strict_pass"])]

    records = {}
    for sp in sorted(scores_dir.glob("*.json")):
        sc = json.loads(sp.read_text(encoding="utf-8"))
        tp = traces_dir / f"{sc['key']}.json"
        tr = json.loads(tp.read_text(encoding="utf-8"))
        records[sc["key"]] = {
            "model": sc["model"],
            "case_id": sc["case_id"],
            "rep": sc["rep"],
            "status": sc["status"],
            "note": tr.get("note", ""),
            "exam": sc.get("axis1_exam", {}),
            "panel": sc.get("axis2_panel", {}),
            "guardrails": sc.get("axis3_guardrails", {}),
        }

    payload = json.dumps({"models": models, "cases": cases, "summary": summary, "records": records}, ensure_ascii=False).replace("</", "<\\/")
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>ColdReadBench v1 Trace Explorer</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 1320px; margin: 20px auto; padding: 0 16px; background: #f8fafc; color: #0f172a; }}
table {{ border-collapse: collapse; width: 100%; background: #fff; border: 1px solid #e2e8f0; margin-bottom: 20px; font-size: 13px; }}
th, td {{ border: 1px solid #e2e8f0; padding: 6px 8px; text-align: center; }}
th {{ background: #f1f5f9; position: sticky; top: 0; }}
td.left {{ text-align: left; font-weight: 600; }}
.cell {{ cursor: pointer; font-weight: 600; border-radius: 4px; padding: 2px 5px; display: inline-block; margin: 1px; font-size: 11px; }}
.STRICT {{ background: #dcfce7; color: #166534; }}
.COLD_ONLY {{ background: #fef3c7; color: #92400e; }}
.FAIL {{ background: #fee2e2; color: #991b1b; }}
.INV {{ background: #e2e8f0; color: #475569; }}
.detail {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 18px; }}
pre {{ white-space: pre-wrap; font-family: ui-sans-serif, system-ui, sans-serif; font-size: 14px; line-height: 1.5; background: #f8fafc; padding: 12px; border-radius: 8px; border: 1px solid #e2e8f0; }}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
</style></head><body>
<h1>ColdReadBench v1 · Interactive Trace Explorer</h1>
<p>Click any cell (<code>STRICT</code> = Cold-Read ∧ Faithful ∧ Budget; <code>COLD_ONLY</code> = Cold-Read Pass but failed Faithfulness or Budget; <code>FAIL</code> = Cold-Read Fail) to inspect the raw note, the clarity panel's rationales, exam answers, and faithfulness audit.</p>
<div id="tablewrap"></div>
<div class="detail" id="detail"><em>Click any run badge above to inspect its full trace.</em></div>
<script>
const D = {payload};
function esc(s) {{ return String(s ?? '').replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}
const cids = Object.keys(D.cases).sort();

let html = '<table><thead><tr><th>Case</th><th>Workflow</th>' + D.models.map(m => `<th>${{esc(m)}}</th>`).join('') + '</tr></thead><tbody>';
for (const cid of cids) {{
  const c = D.cases[cid];
  html += `<tr><td class="left">${{cid}}</td><td>${{c.workflow}}</td>`;
  for (const m of D.models) {{
    const hm = (D.summary.by_model[m].heatmap || {{}})[cid] || [];
    const safe = encodeURIComponent(m.replace(/\\//g, '__')).replace(/'/g, '%27');
    const badges = hm.map((st, idx) => `<span class="cell ${{st}}" onclick="show(decodeURIComponent('${{safe}}__${{cid}}__r${{idx+1}}'))">r${{idx+1}}:${{st}}</span>`).join(' ');
    html += `<td>${{badges}}</td>`;
  }}
  html += '</tr>';
}}
html += '</tbody></table>';
document.getElementById('tablewrap').innerHTML = html;

function show(key) {{
  const r = D.records[key];
  if (!r) return;
  const c = D.cases[r.case_id];
  if (r.status !== 'ok') {{
    document.getElementById('detail').textContent = r.model + ' · ' + r.case_id + ' · ' + r.status + ' · Counted as zero. No judge votes.';
    return;
  }}
  const p = r.panel || {{}};
  const f1 = p.fable_5_2 || {{}};
  const f2 = p.judge2 || p.gemini_4_carbon || {{}};
  const f2n = p.judge2_name || 'Gemini 4 Carbon';
  const f3 = p.tiebreaker || p.deepseek_v4_1_tiebreaker;
  const f3n = p.tiebreaker_name || 'DeepSeek V4.1';
  const g = r.guardrails || {{}};
  const ex = r.exam || {{}};
  document.getElementById('detail').innerHTML = `
    <h2>${{esc(r.model)}} · ${{r.case_id}} (rep ${{r.rep}}) · ${{esc(c.title)}}</h2>
    <p>Run status · ${{esc(r.status)}}</p>
    <p><strong>Cold reader:</strong> ${{esc(c.target_reader)}} · <strong>Words:</strong> ${{g.word_count ?? '?'}} (in_budget=${{g.in_budget}}) · <strong>Faithful:</strong> ${{g.faithful}} · <strong>Exam:</strong> ${{(ex.exam_acc*100||0).toFixed(0)}}%</p>
    <div class="grid">
      <div><h3>Generated Note</h3><pre>${{esc(r.note)}}</pre></div>
      <div>
        <h3>Cross-Vendor Cold-Read Panel (Consensus: ${{p.consensus_pass ? 'PASS' : 'FAIL'}})</h3>
        <pre>Claude Fable 5.2: ${{f1.verdict}} · ${{esc(f1.reason)}}${{f1.failing_quote ? '\\n  Quote: "' + esc(f1.failing_quote) + '"' : ''}}

${{esc(f2n)}}: ${{f2.verdict}} · ${{esc(f2.reason)}}${{f2.failing_quote ? '\\n  Quote: "' + esc(f2.failing_quote) + '"' : ''}}${{f3 ? '\\n\\n' + esc(f3n) + ' Tie-Breaker: ' + f3.verdict + ' · ' + esc(f3.reason) : ''}}</pre>
        <h3>Faithfulness Violations (${{(g.violations||[]).length}})</h3>
        <pre>${{(g.violations||[]).length ? g.violations.map(v => '"' + esc(v.exact_quote) + '" -> ' + esc(v.why)).join('\\n\\n') : 'None'}}</pre>
      </div>
    </div>
    <details><summary>Session transcript and judge reference</summary>
      <pre>${{esc(c.transcript.map(m => m.role + ' · ' + m.content).join('\\n\\n'))}}</pre>
      <pre>${{esc(c.ground_truth_facts.join('\\n'))}}</pre>
    </details>
    <details><summary>Cold-Reader Exam Breakdown (${{(ex.correct_count||0)}}/${{(ex.total_questions||4)}})</summary>
      <pre>${{esc(JSON.stringify(c.exam_questions, null, 2))}}</pre>
      <pre>${{esc(JSON.stringify(ex.per_question || {{}}, null, 2))}}</pre>
    </details>
  `;
}}
</script></body></html>"""
    out_html.write_text(doc, encoding="utf-8")



def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--traces-dir", type=Path, required=True)
    p.add_argument("--scores-dir", type=Path, required=True)
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    build_explorer(args.cases, args.traces_dir, args.scores_dir, args.summary, args.out)


if __name__ == "__main__":
    main()
