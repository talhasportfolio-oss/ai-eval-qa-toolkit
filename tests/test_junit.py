"""JUnit XML export."""

from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from ai_eval_qa.models import CheckResult
from ai_eval_qa.reporters import write_junit
from ai_eval_qa.runner import CaseResult, RunReport, SuiteResult


def _case(case_id: str, passed: bool, message: str, error: str | None = None) -> CaseResult:
    checks = [CheckResult("keywords.required", passed, message)]
    return CaseResult(
        case_id=case_id,
        suite_name="Gate",
        locale="en-GB",
        tags=[],
        prompt="Say yes.",
        rubric="",
        system=None,
        passed=passed and error is None,
        output="no",
        model="mock-deterministic",
        latency_ms=12,
        prompt_tokens=1,
        completion_tokens=1,
        checks=checks,
        error=error,
    )


class JUnitTests(unittest.TestCase):
    def test_failure_and_error_elements_escape_markup(self) -> None:
        report = RunReport(
            adapter="mock",
            model="mock-deterministic",
            suites=[
                SuiteResult(
                    "Gate",
                    "",
                    None,
                    [
                        _case("passes", True, "All required keywords are present."),
                        _case("fails", False, "Missing <yes> & more."),
                        _case("broke", False, "adapter", error="HTTP 500 from upstream"),
                    ],
                )
            ],
            started_at="2026-12-17T00:00:00Z",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "report.xml"
            write_junit(report, path)
            root = ET.parse(path).getroot()
        self.assertEqual(root.tag, "testsuites")
        self.assertEqual(root.attrib["tests"], "3")
        self.assertEqual(root.attrib["failures"], "1")
        self.assertEqual(root.attrib["errors"], "1")
        suite = root.find("testsuite")
        assert suite is not None
        self.assertIn("mock-deterministic", suite.attrib["name"])
        cases = {node.attrib["name"]: node for node in suite.findall("testcase")}
        self.assertIsNone(cases["passes"].find("failure"))
        failure = cases["fails"].find("failure")
        assert failure is not None
        self.assertIn("<yes>", failure.attrib["message"])
        self.assertIn("&", failure.attrib["message"])
        self.assertIsNotNone(cases["broke"].find("error"))


if __name__ == "__main__":
    unittest.main()
