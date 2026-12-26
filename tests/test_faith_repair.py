from src.faith_repair import build
from src.chunker import count_words


import unittest


class TestDiagnostic(unittest.TestCase):
    def test_repair_pairs(self):
        cases, rows = build()
        assert len(rows) == len({r["case_id"] for r in rows}) == 16
        for row in rows:
            old = row["flag"]["exact_quote"]
            assert old not in row["repaired"]
            assert row["repaired"].replace(row["replacement"], old) == row["original"]
            lo, hi = cases[row["case_id"]]["word_bounds"]
            for variant in ("original", "repaired"):
                assert lo <= count_words(row[variant]) <= hi
