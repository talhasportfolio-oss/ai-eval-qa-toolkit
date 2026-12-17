"""CLI history, baseline gate, JUnit output, and compare."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _write_suite(directory: Path, name: str, output: str) -> Path:
    path = directory / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "name": "Gate",
                "cases": [
                    {
                        "id": "answer",
                        "prompt": "Say yes.",
                        "locale": "fr-FR",
                        "mock_output": output,
                        "assertions": {"required_keywords": ["yes"]},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ai_eval_qa", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


class CliGateTests(unittest.TestCase):
    def test_save_compare_junit_and_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "history.db"
            junit = root / "report.xml"
            good = _write_suite(root, "good", "yes")
            bad = _write_suite(root, "bad", "no")

            saved = _run(
                ["run", str(good), "--db", str(db), "--save-baseline", "known-good", "--junit-out", str(junit)]
            )
            self.assertEqual(saved.returncode, 0, saved.stdout + saved.stderr)
            self.assertIn("Saved baseline known-good", saved.stdout)
            root_xml = ET.parse(junit).getroot()
            self.assertEqual(root_xml.attrib["failures"], "0")
            self.assertEqual(root_xml.find("testsuite/testcase").attrib["name"], "answer")  # type: ignore[union-attr]

            again = _run(["run", str(good), "--db", str(db), "--compare-baseline", "known-good"])
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn("No regressions.", again.stdout)

            regressed = _run(["run", str(bad), "--db", str(db), "--compare-baseline", "known-good"])
            self.assertEqual(regressed.returncode, 1, regressed.stdout + regressed.stderr)
            self.assertIn("passed in the baseline and failed", regressed.stdout)
            self.assertIn("Pass rate fell", regressed.stdout)

            compared = _run(
                [
                    "compare",
                    str(good),
                    "--db",
                    str(db),
                    "--target",
                    "mock",
                    "--target",
                    "mock:second",
                    "--workers",
                    "2",
                    "--junit-out",
                    str(root / "compare.xml"),
                ]
            )
            self.assertEqual(compared.returncode, 0, compared.stdout + compared.stderr)
            self.assertIn("mock (mock-deterministic)", compared.stdout)
            self.assertIn("mock (second)", compared.stdout)
            self.assertIn("Est. cost", compared.stdout)
            self.assertTrue((root / "compare.xml").is_file())

            missing = _run(["run", str(good), "--db", str(db), "--compare-baseline", "not-saved"])
            self.assertEqual(missing.returncode, 2)
            self.assertIn("No baseline named", missing.stderr)

            bad_name = _run(["run", str(good), "--db", str(db), "--save-baseline", "has space"])
            self.assertEqual(bad_name.returncode, 2)
            self.assertIn("Baseline names", bad_name.stderr)


if __name__ == "__main__":
    unittest.main()
