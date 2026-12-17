"""Baseline diff: flipped cases, pass rate, and p95 latency."""

from __future__ import annotations

import unittest

from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.baseline import compare_runs, format_comparison
from ai_eval_qa.loader import suite_from_mapping
from ai_eval_qa.runner import run_suites


def _suite(output: str = "yes", case_id: str = "answer"):
    return suite_from_mapping(
        {
            "name": "Gate",
            "cases": [
                {
                    "id": case_id,
                    "prompt": "Say yes.",
                    "locale": "fr-FR",
                    "mock_output": output,
                    "assertions": {"required_keywords": ["yes"]},
                }
            ],
        }
    )


class BaselineTests(unittest.TestCase):
    def test_identical_runs_are_clean(self) -> None:
        report = run_suites([_suite()], MockAdapter())
        again = run_suites([_suite()], MockAdapter())
        comparison = compare_runs(report, again)
        self.assertFalse(comparison.regressed)
        self.assertEqual(comparison.cases[0].status, "same")
        text = format_comparison("good", 1, report.started_at, comparison)
        self.assertIn("No regressions.", text)
        self.assertIn("Baseline good", text)

    def test_pass_to_fail_and_pass_rate_drop(self) -> None:
        base = run_suites([_suite("yes")], MockAdapter())
        head = run_suites([_suite("no")], MockAdapter())
        comparison = compare_runs(base, head)
        self.assertTrue(comparison.regressed)
        kinds = [item.kind for item in comparison.regressions]
        self.assertIn("case", kinds)
        self.assertIn("pass_rate", kinds)
        self.assertEqual(comparison.cases[0].status, "regression")
        message = " ".join(item.message for item in comparison.regressions)
        self.assertIn("passed in the baseline and failed", message)
        self.assertIn("100.0%", message)
        self.assertIn("0.0%", message)

    def test_p95_increase_respects_the_threshold(self) -> None:
        fast = run_suites([_suite()], MockAdapter(latency_ms=10))
        slower = run_suites([_suite()], MockAdapter(latency_ms=12))
        allowed = compare_runs(fast, slower, max_p95_increase=0.20)
        self.assertFalse(any(item.kind == "latency" for item in allowed.regressions))
        too_slow = run_suites([_suite()], MockAdapter(latency_ms=40))
        blocked = compare_runs(fast, too_slow, max_p95_increase=0.20)
        latency = [item for item in blocked.regressions if item.kind == "latency"]
        self.assertEqual(len(latency), 1)
        self.assertIn("40 ms", latency[0].message)
        self.assertIn("20%", latency[0].message)

    def test_output_change_that_still_passes_is_not_a_regression(self) -> None:
        base = run_suites([_suite("yes please")], MockAdapter())
        head = run_suites([_suite("yes thanks")], MockAdapter())
        comparison = compare_runs(base, head)
        self.assertFalse(comparison.regressed)
        self.assertEqual(comparison.cases[0].status, "changed")

    def test_missing_case_is_a_note_until_the_run_is_empty(self) -> None:
        full = suite_from_mapping(
            {
                "name": "Gate",
                "cases": [
                    {
                        "id": "answer",
                        "prompt": "Say yes.",
                        "locale": "fr-FR",
                        "tags": ["keep"],
                        "mock_output": "yes",
                        "assertions": {"required_keywords": ["yes"]},
                    },
                    {
                        "id": "other",
                        "prompt": "Say yes.",
                        "locale": "fr-FR",
                        "mock_output": "yes",
                        "assertions": {"required_keywords": ["yes"]},
                    },
                ],
            }
        )
        base = run_suites([full], MockAdapter())
        head = run_suites([full], MockAdapter(), tags=["keep"])
        comparison = compare_runs(base, head)
        self.assertFalse(comparison.regressed)
        self.assertTrue(any("other" in note and "missing" in note for note in comparison.notes))
        empty = run_suites([full], MockAdapter(), tags=["does-not-exist"])
        covered = compare_runs(base, empty)
        self.assertTrue(any(item.kind == "coverage" for item in covered.regressions))


if __name__ == "__main__":
    unittest.main()
