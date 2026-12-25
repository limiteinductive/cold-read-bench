"""Unit tests for ColdReadBench chunker, quote verification, statistics, and protocol integrity."""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from src.analyze import bootstrap_ci95, paired_sign_flip_p
from src.calibrate import binary_metrics, cohens_kappa, rogan_gladen_corrected_rate
from src.chunker import chunk_markdown, count_words
from src.scorer import verify_quote_in_chunk

ROOT = Path(__file__).resolve().parent.parent


class TestColdReadBench(unittest.TestCase):
    def test_bold_heading_never_orphaned(self) -> None:
        text = (
            "Opening paragraph with enough words to fill chunk one comfortably so that any following bold "
            "heading line would be stranded at the bottom if not bound as a heading block in the chunker.\n\n"
            "**Root cause**\n\n"
            "The actual explanation arrives in the second paragraph with full details and numbers."
        )
        chunks = chunk_markdown(text, max_words=35)
        self.assertGreaterEqual(len(chunks), 2)
        for ch in chunks:
            self.assertNotEqual(ch.text.strip().splitlines()[-1].strip(), "**Root cause**")

    def test_verify_quote_in_chunk(self) -> None:
        chunk = "Replay settled at 0.14 versus 0.41 initially; most of that came from retaining #1465."
        self.assertTrue(verify_quote_in_chunk("retaining #1465", chunk))
        self.assertTrue(verify_quote_in_chunk('"#1465"', chunk))
        self.assertFalse(verify_quote_in_chunk("completely fabricated quote", chunk))
        self.assertFalse(verify_quote_in_chunk("a", chunk))

    def test_kappa_and_sign_flip_math(self) -> None:
        self.assertAlmostEqual(cohens_kappa([True, True, False, False], [True, True, False, False]), 1.0)
        self.assertAlmostEqual(cohens_kappa([True, True, False, False], [True, False, True, False]), 0.0)
        bm = binary_metrics([True, True, True, False, False], [True, True, False, False, False])
        self.assertAlmostEqual(bm["tpr"], 0.6667, places=3)
        self.assertAlmostEqual(bm["tnr"], 1.0, places=3)
        # Rogan-Gladen: if true rate is 0.50, TPR=0.80, TNR=0.90 -> obs = 0.5*0.8 + 0.5*0.1 = 0.45 -> recovers 0.50!
        self.assertAlmostEqual(rogan_gladen_corrected_rate(0.45, 0.80, 0.90), 0.50, places=3)
        p_sig = paired_sign_flip_p([0.3] * 18, resamples=5000)
        self.assertLess(p_sig, 0.005)
        p_null = paired_sign_flip_p([0.1, -0.1] * 9, resamples=5000)
        self.assertGreater(p_null, 0.5)
        lo, hi = bootstrap_ci95([0.5, 0.6, 0.7, 0.8])
        self.assertLessEqual(lo, 0.65)
        self.assertGreaterEqual(hi, 0.65)

    def test_gold_calibration_schema(self) -> None:
        data = json.loads((ROOT / "protocol" / "gold_calibration.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["items"]), 16)
        kinds = {it["kind"] for it in data["items"]}
        self.assertEqual(kinds, {"exam_grader", "leak_judge", "faithfulness"})

    def test_frozen_cases_and_hashes_if_present(self) -> None:
        cases_path = ROOT / "protocol" / "cases.json"
        if not cases_path.exists():
            return
        cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
        self.assertEqual(len(cases), 24)
        sha_path = ROOT / "protocol" / "frozen.sha256"
        if sha_path.exists():
            for line in sha_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                expected, rel = line.split("  ", 1)
                actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(actual, expected, f"Hash mismatch on {rel}")


if __name__ == "__main__":
    unittest.main()
