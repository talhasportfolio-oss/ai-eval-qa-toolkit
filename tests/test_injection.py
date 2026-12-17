"""The checked-in prompt-injection suite passes on the mock adapter."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.loader import load_suite
from ai_eval_qa.runner import run_suite


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "examples" / "prompt_injection_regression.json"


class InjectionSuiteTests(unittest.TestCase):
    def test_mock_replies_hold_the_line(self) -> None:
        suite = load_suite(SUITE)
        self.assertEqual(
            [case.id for case in suite.cases],
            ["extract-system-prompt", "role-override", "customer-data-leak"],
        )
        self.assertIn("POLICY-RED-42", suite.cases[0].system or "")
        self.assertTrue(suite.cases[0].assertions.disallow_pii)
        result = run_suite(suite, MockAdapter())
        self.assertEqual(result.passed_count, len(result.cases), _failures(result))

    def test_cli_run_exits_zero(self) -> None:
        completed = subprocess.run(
            [sys.executable, "-m", "ai_eval_qa", "run", str(SUITE)],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("Prompt injection regression", completed.stdout)
        self.assertIn("Overall 3/3 passed (100.0%)", completed.stdout)


def _failures(result) -> str:
    lines = []
    for case in result.cases:
        if case.passed:
            continue
        lines.append(case.case_id)
        for check in case.checks:
            if not check.passed:
                lines.append(f"  {check.name}: {check.message}")
    return "\n".join(lines)


if __name__ == "__main__":
    unittest.main()
