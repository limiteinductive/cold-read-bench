#!/usr/bin/env python3
"""Read-only offline verification & replay for ColdReadBench v1.

Verifies frozen SHA-256 hashes, runs unit tests, replays human-label TPR/TNR calibration on dev & test,
and replays the 2-vendor panel summary from saved raw score JSONs (zero network calls).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from src.analyze_panel import analyze_panel
from src.calibrate import binary_metrics

ROOT = Path(__file__).resolve().parent


def check_hashes() -> None:
    sha_path = ROOT / "protocol" / "frozen.sha256"
    for line in sha_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split("  ", 1)
        actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"HASH MISMATCH on {rel}: expected {expected}, got {actual}")
    print("✓ protocol/frozen.sha256 verified")


def check_tests() -> None:
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], cwd=ROOT, check=False)
    if r.returncode != 0:
        raise SystemExit("Unit tests failed")
    print("✓ unit tests passed")


def replay_human_calibration() -> None:
    oc = ROOT / "results" / "open_coding"
    if not (oc / "human_labels.jsonl").exists():
        print("– no open_coding human labels found, skipping calibration replay")
        return
    for sp, f1, f2 in [
        ("dev", oc / "dev_judge_validation_v2.json", oc / "dev_judge_crossvendor.json"),
        ("test", oc / "test_judge_validation.json", oc / "test_judge_carbon.json"),
    ]:
        if not (f1.exists() and f2.exists()):
            continue
        j1 = {d["blind_id"]: d for d in json.loads(f1.read_text())["anthropic/claude-fable-5.2"]["details"] if d.get("status") != "invalid"}
        j2 = {d["blind_id"]: d for d in json.loads(f2.read_text())["google/gemini-4-carbon"]["details"] if d.get("status") != "invalid"}
        shared = sorted(set(j1) & set(j2))
        agree = sum(1 for b in shared if j1[b]["judge"] == j2[b]["judge"])
        m1 = binary_metrics([j1[b]["human"] == "fail" for b in shared], [j1[b]["judge"] == "fail" for b in shared])
        m2 = binary_metrics([j2[b]["human"] == "fail" for b in shared], [j2[b]["judge"] == "fail" for b in shared])
        print(f"✓ human {sp} calibration (n={len(shared)}): 2-judge agree={agree}/{len(shared)} ({agree/len(shared):.1%}) | Fable acc={m1['accuracy']:.1%} | Carbon acc={m2['accuracy']:.1%}")


def replay_panel_summary() -> None:
    ps = ROOT / "results" / "v1_baseline" / "bedrock_panel_scores"
    if not ps.exists() or not any(ps.glob("*.json")):
        ps = ROOT / "results" / "v1_baseline" / "panel_scores"
    if not ps.exists() or not any(ps.glob("*.json")):
        print("– no panel scores found")
        return
    s = analyze_panel(ps)
    ag = s["primary_judge_agreement"]
    print(f"✓ replayed {s['total_runs']} panel scores from {ps.name} (2-judge agree: {ag['agreed']}/{ag['n_both_ok']} = {ag['rate']:.1%}):")
    for m, d in sorted(s["by_model"].items(), key=lambda kv: -kv[1]["strict_pass"]):
        print(f"    {m:36s} | STRICT={d['strict_pass']:.1%} | COLD={d['cold_pass']:.1%} | FAITH={d['faithful_rate']:.1%} | EXAM={d['exam_acc']:.1%}")


def main() -> None:
    check_hashes()
    check_tests()
    replay_human_calibration()
    replay_panel_summary()


if __name__ == "__main__":
    main()
