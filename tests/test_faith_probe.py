from src.faith_probe import PROBES, build


import unittest


class TestDiagnostic(unittest.TestCase):
    def test_single_claim_edits(self):
        _, main = build()
        _, controls = build(paraphrases=True)
        clean = {r["case_id"]: r["note"] for r in main if r["expected"]}
        failures = {r["edit"]: r for r in main if not r["expected"]}
        assert len(clean) == 4
        assert len(failures) == len(controls) == 12
        assert len({r["note"] for r in main + controls}) == 28
        for control in controls:
            assert control["expected"]
            bad = failures[control["edit"]]
            cid = control["case_id"]
            assert bad["case_id"] == cid
            original = next(e[2] for e in PROBES[cid][1] if e[0] == bad["edit"])
            for row in (control, bad):
                assert row["note"].replace(row["claim"], original) == clean[cid]
