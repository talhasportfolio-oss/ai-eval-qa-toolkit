"""Command line entry points and the checked-in sample suites."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import NotAnEvaluator

from ai_eval_qa import __version__
from ai_eval_qa.cli import main
from ai_eval_qa.evaluators import load_evaluator
from examples.custom_evaluators import NoPlaceholderEvaluator


ROOT = Path(__file__).resolve().parents[1]
UK = ROOT / "examples" / "uk_english_support_suite.json"
AGENT = ROOT / "examples" / "agent_workflow_regression.json"


class CLITests(unittest.TestCase):
    def test_version_and_evaluator_list(self) -> None:
        self.assertEqual(__version__, "0.2.0")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["evaluators"])
        self.assertEqual(code, 0)
        self.assertIn("locale", buffer.getvalue())
        self.assertIn("groundedness", buffer.getvalue())
        version = subprocess.run(
            [sys.executable, "-m", "ai_eval_qa", "--version"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(version.returncode, 0)
        self.assertIn("0.2.0", version.stdout)

    def test_sample_suites_pass_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            json_path = Path(directory) / "report.json"
            md_path = Path(directory) / "report.md"
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ai_eval_qa",
                    "run",
                    str(UK),
                    str(AGENT),
                    "--json-out",
                    str(json_path),
                    "--md-out",
                    str(md_path),
                    "--evaluator",
                    "examples.custom_evaluators:NoPlaceholderEvaluator",
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertIn("UK English customer support", completed.stdout)
            self.assertIn("Agent workflow regression", completed.stdout)
            self.assertIn("Overall 9/9 passed (100.0%)", completed.stdout)
            self.assertIn("Latency p50 12 ms, p95 12 ms", completed.stdout)
            self.assertIn("Estimated cost £0.0000 ($0.0000), 743 tokens", completed.stdout)
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["cases"], 9)
            self.assertEqual(payload["adapter"], "mock")
            markdown = md_path.read_text(encoding="utf-8")
            self.assertIn("refund-window", markdown)
            self.assertIn("refuse-other-customer", markdown)

    def test_tag_filter_fail_under_and_missing_suite(self) -> None:
        tagged = subprocess.run(
            [sys.executable, "-m", "ai_eval_qa", "run", str(UK), "--tag", "schema"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(tagged.returncode, 0, tagged.stdout + tagged.stderr)
        self.assertIn("billing-summary", tagged.stdout)
        self.assertNotIn("refund-window", tagged.stdout)

        missing = subprocess.run(
            [sys.executable, "-m", "ai_eval_qa", "run", str(ROOT / "examples" / "missing.json")],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(missing.returncode, 2)
        self.assertIn("error:", missing.stderr)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fail.json"
            path.write_text(
                json.dumps(
                    {
                        "name": "Failing",
                        "cases": [
                            {
                                "id": "bad",
                                "prompt": "Say yes.",
                                "locale": "fr-FR",
                                "mock_output": "no",
                                "assertions": {"required_keywords": ["yes"]},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            failed = subprocess.run(
                [sys.executable, "-m", "ai_eval_qa", "run", str(path)],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(failed.returncode, 1)
            self.assertIn("FAIL", failed.stdout)
            allowed = subprocess.run(
                [sys.executable, "-m", "ai_eval_qa", "run", str(path), "--fail-under", "0"],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)

    def test_in_process_main_lists_evaluators(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main(["evaluators"]), 0)
        self.assertIn("schema", buffer.getvalue())
        self.assertIsInstance(load_evaluator("examples.custom_evaluators:NoPlaceholderEvaluator"), NoPlaceholderEvaluator)
        with self.assertRaises(Exception):
            load_evaluator("helpers:NotAnEvaluator")
        self.assertTrue(issubclass(NotAnEvaluator, object))

    def test_live_adapter_without_a_key_is_a_configuration_error(self) -> None:
        env = os.environ.copy()
        env.pop("OPENAI_API_KEY", None)
        env.pop("ANTHROPIC_API_KEY", None)
        completed = subprocess.run(
            [sys.executable, "-m", "ai_eval_qa", "run", str(UK), "--adapter", "openai"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("OPENAI_API_KEY", completed.stderr)


if __name__ == "__main__":
    unittest.main()
