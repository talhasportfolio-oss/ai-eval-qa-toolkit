"""JSON suite loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_eval_qa.errors import SuiteError
from ai_eval_qa.loader import load_suite, suite_from_mapping


ROOT = Path(__file__).resolve().parents[1]


class LoaderTests(unittest.TestCase):
    def test_sample_suites_expose_the_expected_cases(self) -> None:
        uk = load_suite(ROOT / "examples" / "uk_english_support_suite.json")
        agent = load_suite(ROOT / "examples" / "agent_workflow_regression.json")
        self.assertEqual(
            [case.id for case in uk.cases],
            ["refund-window", "delivery-date-and-fee", "jumper-colours", "billing-summary", "apology-tone"],
        )
        self.assertEqual(
            [case.id for case in agent.cases],
            ["address-update-plan", "refuse-other-customer", "wool-coat-facts", "return-logged-budget"],
        )
        self.assertEqual(uk.cases[0].locale, "en-GB")
        self.assertIn("support", uk.cases[0].tags)
        self.assertTrue(uk.cases[0].rubric)
        self.assertEqual(agent.cases[3].assertions.max_latency_ms, 1000.0)
        self.assertTrue(agent.cases[3].assertions.require_uk_english)

    def test_defaults_merge_and_case_fields_override(self) -> None:
        suite = suite_from_mapping(
            {
                "name": "Demo",
                "description": "A merge check.",
                "defaults": {
                    "locale": "en-GB",
                    "system": "Be brief.",
                    "assertions": {"max_latency_ms": 5000, "require_uk_english": True},
                },
                "cases": [
                    {
                        "id": "a",
                        "prompt": "Hello",
                        "tags": ["smoke"],
                        "assertions": {"max_latency_ms": 50},
                    }
                ],
            }
        )
        case = suite.cases[0]
        self.assertEqual(case.system, "Be brief.")
        self.assertEqual(case.assertions.max_latency_ms, 50.0)
        self.assertTrue(case.assertions.require_uk_english)
        self.assertEqual(case.tags, ["smoke"])

    def test_rejects_duplicate_ids_unknown_keys_and_bad_patterns(self) -> None:
        with self.assertRaises(SuiteError):
            suite_from_mapping(
                {
                    "name": "Demo",
                    "cases": [
                        {"id": "a", "prompt": "One"},
                        {"id": "a", "prompt": "Two"},
                    ],
                }
            )
        with self.assertRaises(SuiteError) as unknown:
            suite_from_mapping(
                {
                    "name": "Demo",
                    "cases": [{"id": "a", "prompt": "One", "assertions": {"keywords": ["x"]}}],
                }
            )
        self.assertIn("keywords", str(unknown.exception))
        with self.assertRaises(SuiteError):
            suite_from_mapping(
                {
                    "name": "Demo",
                    "cases": [{"id": "a", "prompt": "One", "assertions": {"required_patterns": ["["]}}],
                }
            )

    def test_rejects_unreadable_and_invalid_files(self) -> None:
        with self.assertRaises(SuiteError):
            load_suite(ROOT / "examples" / "missing-suite.json")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(SuiteError) as broken:
                load_suite(path)
            self.assertIn("not valid JSON", str(broken.exception))
            path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
            with self.assertRaises(SuiteError):
                load_suite(path)

    def test_rejects_bad_currency_and_empty_prompt(self) -> None:
        with self.assertRaises(SuiteError):
            suite_from_mapping(
                {
                    "name": "Demo",
                    "cases": [{"id": "a", "prompt": "One", "assertions": {"currency": "XYZ"}}],
                }
            )
        with self.assertRaises(SuiteError):
            suite_from_mapping({"name": "Demo", "cases": [{"id": "a", "prompt": "  "}]})


if __name__ == "__main__":
    unittest.main()
