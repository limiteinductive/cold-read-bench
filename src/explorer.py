#!/usr/bin/env python3
"""Build a self-contained blind A/B HTML viewer for direct human audit (zero external dependencies)."""

from __future__ import annotations

import argparse
import html
import json
import random
from pathlib import Path


def build_blind_explorer(
    *,
    cases_path: Path,
    traces_dir: Path,
    model_a: str,
    model_b: str,
    out_html: Path,
    out_key: Path,
    seed: int = 20261224,
) -> None:
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    sa, sb = model_a.replace("/", "__"), model_b.replace("/", "__")
    rng = random.Random(seed)

    pairs = []
    answer_key = []
    for cid in sorted(cases):
        pa = traces_dir / f"{sa}__{cid}__r1.json"
        pb = traces_dir / f"{sb}__{cid}__r1.json"
        if not (pa.exists() and pb.exists()):
            continue
        ta = json.loads(pa.read_text(encoding="utf-8"))
        tb = json.loads(pb.read_text(encoding="utf-8"))
        swap = rng.random() < 0.5
        left, right = (tb, ta) if swap else (ta, tb)
        pairs.append({"case": cases[cid], "left": left["note"], "right": right["note"]})
        answer_key.append({"case_id": cid, "left_model": left["model"], "right_model": right["model"]})

    cards_html = []
    for idx, p in enumerate(pairs, 1):
        c = p["case"]
        cards_html.append(
            f"""
            <section class="card" data-case="{html.escape(c['id'])}">
              <h2>#{idx} · {html.escape(c['id'])} ({html.escape(c['workflow'])}) — {html.escape(c['title'])}</h2>
              <p class="meta"><strong>Target cold reader:</strong> {html.escape(c['target_reader'])} · <strong>Word budget:</strong> {c['word_bounds'][0]}–{c['word_bounds'][1]}w</p>
              <div class="cols">
                <div class="pane"><h3>Draft Left</h3><pre>{html.escape(p['left'])}</pre></div>
                <div class="pane"><h3>Draft Right</h3><pre>{html.escape(p['right'])}</pre></div>
              </div>
              <div class="vote">
                <label><input type="radio" name="v_{c['id']}" value="left"> Left clearer</label>
                <label><input type="radio" name="v_{c['id']}" value="tie"> Tie</label>
                <label><input type="radio" name="v_{c['id']}" value="right"> Right clearer</label>
              </div>
            </section>
            """
        )

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>ColdReadBench Blind Human Audit</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 1200px; margin: 24px auto; padding: 0 16px; background: #fafafa; color: #111; }}
.card {{ background: #fff; border: 1px solid #e2e2e2; border-radius: 10px; padding: 18px; margin-bottom: 20px; }}
.meta {{ color: #555; font-size: 14px; }}
.cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
.pane {{ background: #f8f9fb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px; }}
pre {{ white-space: pre-wrap; font-family: ui-sans-serif, system-ui, sans-serif; font-size: 14px; line-height: 1.5; margin: 0; }}
.vote {{ margin-top: 12px; display: flex; gap: 18px; font-weight: 600; }}
button {{ padding: 10px 18px; font-size: 15px; border-radius: 8px; border: 0; background: #111; color: #fff; cursor: pointer; }}
</style></head><body>
<h1>ColdReadBench Blind Side-by-Side Audit ({len(pairs)} pairs)</h1>
<p>Read each pair as the listed cold reader (without opening the hidden transcript) and pick the clearer, more self-contained note.</p>
{''.join(cards_html)}
<button onclick="exportVotes()">Download Votes JSON</button>
<script>
function exportVotes() {{
  const votes = {{}};
  document.querySelectorAll('.card').forEach(el => {{
    const cid = el.dataset.case;
    const checked = el.querySelector('input[type=radio]:checked');
    votes[cid] = checked ? checked.value : null;
  }});
  const blob = new Blob([JSON.stringify(votes, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'blind_human_votes.json';
  a.click();
}}
</script></body></html>"""
    out_html.write_text(doc, encoding="utf-8")
    out_key.write_text(json.dumps(answer_key, indent=2), encoding="utf-8")
    print(f"Wrote {len(pairs)} blind pairs -> {out_html} (key -> {out_key})")


def main() -> None:
    p = argparse.ArgumentParser(description='Build a blind comparison of two models offline. To inspect all published judgments open results/v1_baseline/explorer.html.')
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--traces-dir", type=Path, required=True)
    p.add_argument("--model-a", required=True)
    p.add_argument("--model-b", required=True)
    p.add_argument("--out-html", type=Path, required=True)
    p.add_argument("--out-key", type=Path, required=True)
    p.add_argument("--seed", type=int, default=20261224)
    args = p.parse_args()
    build_blind_explorer(
        cases_path=args.cases,
        traces_dir=args.traces_dir,
        model_a=args.model_a,
        model_b=args.model_b,
        out_html=args.out_html,
        out_key=args.out_key,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
