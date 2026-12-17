"""Length and whitespace checks."""

from __future__ import annotations

import re

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase

_WORD = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")
_TRAILING = re.compile(r"[ \t]+$")


class FormattingEvaluator(Evaluator):
    """Check character, word, and line limits, plus trailing whitespace."""

    name = "format"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        assertions = case.assertions
        text = response.text
        checks: list[CheckResult] = []
        if not text.strip():
            checks.append(CheckResult("output.non_empty", False, "Model output is empty."))

        if assertions.min_chars is not None or assertions.max_chars is not None:
            length = len(text.strip())
            problems: list[str] = []
            if assertions.min_chars is not None and length < assertions.min_chars:
                problems.append(f"length {length} is below min_chars {assertions.min_chars}")
            if assertions.max_chars is not None and length > assertions.max_chars:
                problems.append(f"length {length} is above max_chars {assertions.max_chars}")
            message = "; ".join(problems) + "." if problems else f"Length {length} is within bounds."
            checks.append(CheckResult("format.length", not problems, message))

        if assertions.min_words is not None or assertions.max_words is not None:
            count = len(_WORD.findall(text))
            problems = []
            if assertions.min_words is not None and count < assertions.min_words:
                problems.append(f"word count {count} is below min_words {assertions.min_words}")
            if assertions.max_words is not None and count > assertions.max_words:
                problems.append(f"word count {count} is above max_words {assertions.max_words}")
            message = "; ".join(problems) + "." if problems else f"Word count {count} is within bounds."
            checks.append(CheckResult("format.words", not problems, message))

        if assertions.max_lines is not None:
            line_count = len(text.splitlines()) if text else 0
            ok = line_count <= assertions.max_lines
            if ok:
                message = f"Line count {line_count} is within max_lines {assertions.max_lines}."
            else:
                message = f"Line count {line_count} is above max_lines {assertions.max_lines}."
            checks.append(CheckResult("format.lines", ok, message))

        if assertions.disallow_trailing_whitespace:
            bad_lines = [str(index) for index, line in enumerate(text.splitlines(), start=1) if _TRAILING.search(line)]
            if bad_lines:
                message = "Trailing whitespace on line(s): " + ", ".join(bad_lines) + "."
            else:
                message = "No trailing whitespace."
            checks.append(CheckResult("format.trailing_whitespace", not bad_lines, message))
        return checks
