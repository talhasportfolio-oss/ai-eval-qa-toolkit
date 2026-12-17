"""Terminal, JSON, and Markdown reports."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.loader import suite_from_mapping
from ai_eval_qa.models import CheckResult
from ai_eval_qa.reporters import format_markdown, format_report, report_to_dict, write_json, write_markdown
from ai_eval_qa.runner import CaseResult, RunReport, SuiteResult, run_suites


def _suite():
    return suite_from_mapping(
        {
            "name": "Tiny report",
            "description": "Two cases used by the report tests.",
            "cases": [
                {
                    "id": "passes",
                    "prompt": "Say hello.",
                    "locale": "fr-FR",
                    "tags": ["smoke"],
                    "rubric": "Include a greeting.",
                    "mock_output": "Hello there.",
                    "assertions": {"required_keywords": ["Hello"]},
                },
                {
                    "id": "fails",
                    "prompt": "Name the city.",
                    "locale": "fr-FR",
                    "mock_output": "Somewhere else.",
                    "assertions": {"required_keywords": ["Huddersfield"]},
                },
            ],
        }
    )


class ReporterTests(unittest.TestCase):
    def test_terminal_table_lists_pass_and_fail_details(self) -> None:
        report = run_suites([_suite()], MockAdapter())
        text = format_report(report)
        self.assertIn("passes", text)
        self.assertIn("fails", text)
        self.assertIn("PASS", text)
        self.assertIn("FAIL", text)
        self.assertIn("keywords.required", text)
        self.assertIn("Huddersfield", text)
        self.assertIn("Overall 1/2 passed (50.0%)", text)
        self.assertIn("Latency p50", text)
        self.assertIn("Estimated cost", text)

    def test_json_and_markdown_round_trip(self) -> None:
        report = run_suites([_suite()], MockAdapter())
        payload = report_to_dict(report)
        self.assertFalse(payload["passed"])
        self.assertEqual(payload["summary"]["passed"], 1)
        self.assertEqual(payload["summary"]["failed"], 1)
        self.assertEqual(payload["suites"][0]["cases"][0]["checks"][0]["name"], "keywords.required")
        markdown = format_markdown(report)
        self.assertIn("### passes (PASS)", markdown)
        self.assertIn("### fails (FAIL)", markdown)
        self.assertIn("Include a greeting.", markdown)
        with tempfile.TemporaryDirectory() as directory:
            json_path = Path(directory) / "nested" / "report.json"
            md_path = Path(directory) / "nested" / "report.md"
            write_json(report, json_path)
            write_markdown(report, md_path)
            saved = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["adapter"], "mock")
            self.assertIn("Tiny report", md_path.read_text(encoding="utf-8"))

    def test_markdown_fence_grows_when_the_output_contains_backticks(self) -> None:
        case = CaseResult(
            case_id="fenced",
            suite_name="Tiny report",
            locale="en-GB",
            tags=[],
            prompt="Show a fence.",
            rubric="",
            system=None,
            passed=True,
            output="```json\n{\"ok\": true}\n```",
            model="mock-deterministic",
            latency_ms=12,
            prompt_tokens=1,
            completion_tokens=1,
            checks=[CheckResult("keywords.required", True, "All required keywords are present.")],
        )
        report = RunReport(
            adapter="mock",
            model="mock-deterministic",
            suites=[SuiteResult("Tiny report", "", None, [case])],
            started_at="2026-01-01T00:00:00Z",
        )
        markdown = format_markdown(report)
        self.assertIn("````", markdown)
        self.assertIn('{"ok": true}', markdown)


if __name__ == "__main__":
    unittest.main()
