"""Example evaluator that rejects unfinished placeholder copy.

Run it beside the built-in checks::

    python -m ai_eval_qa run examples/uk_english_support_suite.json \\
        --evaluator examples.custom_evaluators:NoPlaceholderEvaluator
"""

from __future__ import annotations

import re

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase

_PLACEHOLDER = re.compile(r"\b(?:todo|lorem ipsum)\b", re.IGNORECASE)


class NoPlaceholderEvaluator(Evaluator):
    """Fail when the output still contains draft placeholder text."""

    name = "custom.placeholder"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        del case
        match = _PLACEHOLDER.search(response.text)
        if match:
            return [CheckResult(self.name, False, f"Output contains placeholder text {match.group(0)!r}.")]
        return [CheckResult(self.name, True, "No placeholder text.")]
