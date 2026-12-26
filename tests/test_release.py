"""Regression tests for the release checker and future scoring."""

import itertools
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from reproduce import BASE, ROOT, check_run, read
from src.analyze_panel import exact_sign_flip
from src.scorer import score_axis3_guardrails, score_axis1_exam


class ReleaseTests(unittest.TestCase):
    def test_exact_against_enumeration(self):
        for diffs in [[0], [0.125, -0.25, 0, 0.5], [1, 1, 1], [-1, 1]]:
            counts = sum(
                abs(sum(x * s for x, s in zip(diffs, signs))) >= abs(sum(diffs))
                for signs in itertools.product((-1, 1), repeat=len(diffs))
            )
            self.assertEqual(exact_sign_flip(diffs), counts / (2 ** len(diffs)))
        with self.assertRaises(ValueError):
            exact_sign_flip([0.1])

    def test_rejects_changed_vote_and_word_count(self):
        case = read(ROOT / "protocol/cases.json")["cases"][0]
        name = "anthropic__claude-sonnet-5.6__C01__r1.json"
        for section, field in [
            ("axis2_panel", "consensus_pass"),
            ("axis3_guardrails", "in_budget"),
        ]:
            score = read(BASE / "bedrock_panel_scores" / name)
            score[section][field] = not score[section][field]
            with self.assertRaises(ValueError):
                check_run(read(BASE / "traces" / name), score, case)


class JudgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_bad_faithfulness_never_passes(self):
        for text in [
            "{}",
            "oops",
            '{"faithful":"false","violations":[]}',
            '{"faithful":false,"violations":[{"exact_quote":"invented","why":"error"}]}',
        ]:
            client = AsyncMock()
            client.complete.return_value = SimpleNamespace(text=text, status="ok")
            result = await score_axis3_guardrails(
                client=client,
                faithfulness_model="test",
                note="short",
                case=read(ROOT / "protocol/cases.json")["cases"][0],
            )
            self.assertFalse(result["faithful"])
            self.assertEqual(result["status"], "invalid")

    async def test_string_false_is_not_a_grade(self):
        client = AsyncMock()
        answers = [{"id": f"q{i}", "answer": "text"} for i in range(1, 5)]
        client.complete.side_effect = [
            SimpleNamespace(text=json.dumps({"answers": answers}), status="ok"),
            SimpleNamespace(text='{"correct":"false"}', status="ok"),
        ]
        score = await score_axis1_exam(
            client=client,
            cold_reader_model="c",
            grader_model="g",
            note="text",
            case=read(ROOT / "protocol/cases.json")["cases"][0],
        )
        self.assertEqual(score["status"], "invalid")
