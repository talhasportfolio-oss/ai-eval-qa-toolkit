"""Runner aggregation, filters, and adapter failures."""

from __future__ import annotations

import unittest
from pathlib import Path

from ai_eval_qa.adapters.base import ModelAdapter
from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.errors import AdapterError
from ai_eval_qa.evaluators import clear_registered_evaluators, register_evaluator
from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.loader import load_suite, suite_from_mapping
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase
from ai_eval_qa.runner import run_suite


ROOT = Path(__file__).resolve().parents[1]


class _Boom(ModelAdapter):
    name = "boom"
    model = "boom"

    def complete(self, prompt: str, *, system: str | None = None, case: TestCase | None = None) -> ModelResponse:
        del prompt, system, case
        raise AdapterError("network down")


class _AlwaysNote(Evaluator):
    name = "custom.note"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        del case, response
        return [CheckResult(self.name, True, "Noted.")]


class RunnerTests(unittest.TestCase):
    def tearDown(self) -> None:
        clear_registered_evaluators()

    def test_mock_suite_passes_and_records_measurements(self) -> None:
        suite = suite_from_mapping(
            {
                "name": "Tiny",
                "cases": [
                    {
                        "id": "hello",
                        "prompt": "Say hello in British English.",
                        "locale": "en-GB",
                        "tags": ["smoke"],
                        "mock_output": "Hello from Huddersfield.",
                        "assertions": {"required_keywords": ["Hello"], "max_latency_ms": 1000},
                    }
                ],
            }
        )
        result = run_suite(suite, MockAdapter())
        self.assertTrue(result.cases[0].passed)
        self.assertEqual(result.cases[0].latency_ms, 12.0)
        self.assertEqual(result.cases[0].model, "mock-deterministic")
        self.assertGreater(result.cases[0].completion_tokens, 0)

    def test_response_map_overrides_mock_output(self) -> None:
        suite = suite_from_mapping(
            {
                "name": "Tiny",
                "cases": [
                    {
                        "id": "case",
                        "prompt": "One",
                        "locale": "fr-FR",
                        "mock_output": "from the case",
                        "assertions": {"required_keywords": ["mapped"]},
                    }
                ],
            }
        )
        result = run_suite(suite, MockAdapter(responses={"case": "mapped reply"}))
        self.assertEqual(result.cases[0].output, "mapped reply")
        self.assertTrue(result.cases[0].passed)

    def test_tag_filter_and_failed_keyword(self) -> None:
        suite = suite_from_mapping(
            {
                "name": "Tiny",
                "cases": [
                    {
                        "id": "keep",
                        "prompt": "One",
                        "locale": "fr-FR",
                        "tags": ["keep"],
                        "mock_output": "alpha",
                        "assertions": {"required_keywords": ["alpha"]},
                    },
                    {
                        "id": "drop",
                        "prompt": "Two",
                        "locale": "fr-FR",
                        "tags": ["drop"],
                        "mock_output": "beta",
                        "assertions": {"required_keywords": ["missing"]},
                    },
                ],
            }
        )
        filtered = run_suite(suite, MockAdapter(), tags=["keep"])
        self.assertEqual([item.case_id for item in filtered.cases], ["keep"])
        full = run_suite(suite, MockAdapter())
        by_id = {item.case_id: item for item in full.cases}
        self.assertTrue(by_id["keep"].passed)
        self.assertFalse(by_id["drop"].passed)

    def test_adapter_error_fails_the_case(self) -> None:
        suite = suite_from_mapping(
            {"name": "Tiny", "cases": [{"id": "a", "prompt": "One", "locale": "fr-FR", "mock_output": "x"}]}
        )
        result = run_suite(suite, _Boom())
        self.assertFalse(result.cases[0].passed)
        self.assertEqual(result.cases[0].error, "network down")
        self.assertEqual(result.cases[0].checks[0].name, "adapter.error")

    def test_case_with_no_applicable_checks_fails(self) -> None:
        suite = suite_from_mapping(
            {
                "name": "Tiny",
                "cases": [{"id": "a", "prompt": "One", "locale": "fr-FR", "mock_output": "Bonjour."}],
            }
        )
        result = run_suite(suite, MockAdapter())
        self.assertFalse(result.cases[0].passed)
        self.assertEqual(result.cases[0].checks[0].name, "assertions.present")

    def test_registered_evaluator_is_included(self) -> None:
        register_evaluator(_AlwaysNote)
        suite = suite_from_mapping(
            {
                "name": "Tiny",
                "cases": [
                    {
                        "id": "a",
                        "prompt": "One",
                        "locale": "fr-FR",
                        "mock_output": "alpha",
                        "assertions": {"required_keywords": ["alpha"]},
                    }
                ],
            }
        )
        result = run_suite(suite, MockAdapter())
        names = [item.name for item in result.cases[0].checks]
        self.assertIn("custom.note", names)

    def test_checked_in_samples_pass_with_the_mock_adapter(self) -> None:
        adapter = MockAdapter()
        for name in ("uk_english_support_suite.json", "agent_workflow_regression.json"):
            with self.subTest(suite=name):
                result = run_suite(load_suite(ROOT / "examples" / name), adapter)
                failed = [case.case_id for case in result.cases if not case.passed]
                details = []
                for case in result.cases:
                    if case.passed:
                        continue
                    details.append(case.case_id + ": " + "; ".join(check.message for check in case.checks if not check.passed))
                self.assertEqual(failed, [], "\n".join(details))


if __name__ == "__main__":
    unittest.main()
