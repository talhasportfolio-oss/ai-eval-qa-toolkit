"""SQLite run history and named baselines."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.errors import SuiteError
from ai_eval_qa.loader import suite_from_mapping
from ai_eval_qa.runner import run_suites
from ai_eval_qa.stats import percentile
from ai_eval_qa.storage import RunStore


def _suite():
    return suite_from_mapping(
        {
            "name": "History",
            "cases": [
                {
                    "id": "refund",
                    "prompt": "How do I get a refund?",
                    "locale": "en-GB",
                    "tags": ["support"],
                    "rubric": "Mention 30 days.",
                    "mock_output": "You can request a refund within 30 days. The fee was £12.50.",
                    "assertions": {"required_keywords": ["30 days"]},
                }
            ],
        }
    )


class StorageTests(unittest.TestCase):
    def test_save_list_and_round_trip_case_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory) / "history.db")
            report = run_suites([_suite()], MockAdapter())
            run_id = store.save_run(report)
            self.assertEqual(run_id, 1)
            listed = store.list_runs()
            self.assertEqual([item.id for item in listed], [1])
            self.assertEqual(listed[0].cases, [])
            loaded = store.get_run(1)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.suite_names, ["History"])
            self.assertEqual(loaded.passed, 1)
            self.assertEqual(loaded.pass_rate, 1.0)
            self.assertEqual(loaded.cost_rate, "mock")
            self.assertEqual(loaded.estimated_cost_gbp, 0.0)
            self.assertAlmostEqual(loaded.p50_latency_ms, 12.0)
            self.assertAlmostEqual(loaded.p95_latency_ms, 12.0)
            case = loaded.cases[0]
            self.assertEqual(case.case_id, "refund")
            self.assertEqual(case.tags, ["support"])
            self.assertIn("£12.50", case.output)
            self.assertTrue(case.checks)
            self.assertTrue(case.checks[0]["passed"])
            self.assertIsNone(store.get_run(99))

    def test_baseline_name_moves_and_rejects_bad_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory) / "history.db")
            first = store.save_run(run_suites([_suite()], MockAdapter()))
            second = store.save_run(run_suites([_suite()], MockAdapter()))
            store.save_baseline("pre-release", first)
            store.save_baseline("pre-release", second)
            baseline = store.get_baseline("pre-release")
            self.assertIsNotNone(baseline)
            assert baseline is not None
            self.assertEqual(baseline.run_id, second)
            self.assertEqual(baseline.run.started_at, store.get_run(second).started_at)  # type: ignore[union-attr]
            names = [item.name for item in store.list_baselines()]
            self.assertEqual(names, ["pre-release"])
            with self.assertRaises(SuiteError):
                store.save_baseline("has space", first)
            with self.assertRaises(SuiteError):
                store.save_baseline("missing-run-name", 50)
            self.assertIsNone(store.get_baseline("missing"))

    def test_stored_percentiles_match_the_helper(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory) / "history.db")
            suite = suite_from_mapping(
                {
                    "name": "Latency",
                    "cases": [
                        {
                            "id": f"c{index}",
                            "prompt": "Say ok.",
                            "locale": "fr-FR",
                            "mock_output": "ok",
                            "assertions": {"required_keywords": ["ok"]},
                        }
                        for index in range(1, 4)
                    ],
                }
            )
            report = run_suites([suite], MockAdapter())
            # Give the three cases distinct latencies after the run. The store
            # should persist whatever the report carries, not recompute from the adapter.
            for case, latency in zip(report.cases, (10.0, 20.0, 40.0)):
                case.latency_ms = latency
            store.save_run(report)
            loaded = store.get_run(1)
            assert loaded is not None
            values = [10.0, 20.0, 40.0]
            self.assertAlmostEqual(loaded.p50_latency_ms, percentile(values, 50))
            self.assertAlmostEqual(loaded.p95_latency_ms, percentile(values, 95))


if __name__ == "__main__":
    unittest.main()
