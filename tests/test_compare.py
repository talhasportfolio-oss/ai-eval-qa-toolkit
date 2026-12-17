"""Parallel multi-adapter comparison."""

from __future__ import annotations

import threading
import unittest

from ai_eval_qa.adapters.base import ModelAdapter
from ai_eval_qa.compare import compare_adapters, parse_target
from ai_eval_qa.errors import SuiteError
from ai_eval_qa.loader import suite_from_mapping
from ai_eval_qa.models import ModelResponse
from ai_eval_qa.pricing import GBP_PER_USD, estimate_run_cost
from ai_eval_qa.reporters import format_matrix
from ai_eval_qa.runner import CaseResult, RunReport, SuiteResult


def _suite():
    return suite_from_mapping(
        {
            "name": "Parallel",
            "cases": [
                {
                    "id": "one",
                    "prompt": "Say ok.",
                    "locale": "fr-FR",
                    "mock_output": "ok",
                    "assertions": {"required_keywords": ["ok"]},
                }
            ],
        }
    )


class _Scripted(ModelAdapter):
    name = "mock"

    def __init__(self, model: str, text: str) -> None:
        self.model = model
        self.text = text

    def complete(self, prompt: str, *, system: str | None = None, case=None) -> ModelResponse:
        del prompt, system, case
        return ModelResponse(text=self.text, model=self.model, latency_ms=12, prompt_tokens=4, completion_tokens=2)


class _Gate(ModelAdapter):
    """Blocks in complete() until every peer has entered, which needs workers >= 2."""

    name = "mock"

    def __init__(self, model: str, arrived: list[str], ready: threading.Event, lock: threading.Lock) -> None:
        self.model = model
        self.arrived = arrived
        self.ready = ready
        self.lock = lock

    def complete(self, prompt: str, *, system: str | None = None, case=None) -> ModelResponse:
        del prompt, system, case
        with self.lock:
            self.arrived.append(self.model)
            if len(self.arrived) >= 2:
                self.ready.set()
        if not self.ready.wait(2):
            raise RuntimeError("the other adapter never started")
        return ModelResponse(text="ok", model=self.model, latency_ms=5, prompt_tokens=1, completion_tokens=1)


class CompareTests(unittest.TestCase):
    def test_targets_parse(self) -> None:
        self.assertEqual(parse_target("mock"), ("mock", None))
        self.assertEqual(parse_target("openai:gpt-4o-mini"), ("openai", "gpt-4o-mini"))
        with self.assertRaises(SuiteError):
            parse_target("openai:")
        with self.assertRaises(SuiteError):
            compare_adapters([_suite()], [], workers=2)

    def test_results_stay_in_submission_order_and_the_matrix_names_failures(self) -> None:
        reports = compare_adapters(
            [_suite()],
            [_Scripted("alpha", "ok"), _Scripted("beta", "no")],
            workers=2,
        )
        self.assertEqual([report.model for report in reports], ["alpha", "beta"])
        self.assertTrue(reports[0].cases[0].passed)
        self.assertFalse(reports[1].cases[0].passed)
        matrix = format_matrix(reports)
        self.assertIn("mock (alpha)", matrix)
        self.assertIn("mock (beta)", matrix)
        self.assertIn("100.0%", matrix)
        self.assertIn("0.0%", matrix)
        self.assertIn("Failed cases", matrix)
        self.assertIn("one", matrix)
        self.assertIn("£0.0000 ($0.0000)", matrix)

    def test_workers_overlap(self) -> None:
        arrived: list[str] = []
        ready = threading.Event()
        lock = threading.Lock()
        adapters = [_Gate("first", arrived, ready, lock), _Gate("second", arrived, ready, lock)]
        reports = compare_adapters([_suite()], adapters, workers=2)
        self.assertEqual([report.model for report in reports], ["first", "second"])
        self.assertCountEqual(arrived, ["first", "second"])

    def test_price_table_and_mock_zero(self) -> None:
        priced = _report("openai", "gpt-4o-mini", 1_000_000, 1_000_000)
        estimate = estimate_run_cost(priced)
        self.assertEqual(estimate.rate, "table")
        self.assertAlmostEqual(estimate.usd, 0.75)
        self.assertAlmostEqual(estimate.gbp, 0.75 * GBP_PER_USD)
        haiku = estimate_run_cost(_report("anthropic", "claude-3-5-haiku-latest", 1_000_000, 0))
        self.assertAlmostEqual(haiku.usd, 0.80)
        self.assertEqual(estimate_run_cost(_report("mock", "mock-deterministic", 500, 500)).usd, 0.0)
        unknown = estimate_run_cost(_report("openai", "mystery-model", 1_000_000, 0))
        self.assertEqual(unknown.rate, "fallback")
        self.assertAlmostEqual(unknown.usd, 0.15)


def _report(adapter: str, model: str, prompt_tokens: int, completion_tokens: int) -> RunReport:
    case = CaseResult(
        case_id="c",
        suite_name="S",
        locale="en-GB",
        tags=[],
        prompt="p",
        rubric="",
        system=None,
        passed=True,
        output="o",
        model=model,
        latency_ms=10,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        checks=[],
    )
    return RunReport(
        adapter=adapter,
        model=model,
        suites=[SuiteResult("S", "", None, [case])],
        started_at="2026-12-17T00:00:00Z",
    )


if __name__ == "__main__":
    unittest.main()
