"""Keyword and regular-expression assertions."""

from __future__ import annotations

import re

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase


class KeywordEvaluator(Evaluator):
    """Check required and forbidden keywords and regular expressions."""

    name = "keywords"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        assertions = case.assertions
        flags = 0 if assertions.case_sensitive else re.IGNORECASE
        text = response.text
        haystack = text if assertions.case_sensitive else text.lower()
        checks: list[CheckResult] = []

        if assertions.required_keywords:
            missing = [
                word
                for word in assertions.required_keywords
                if (word if assertions.case_sensitive else word.lower()) not in haystack
            ]
            if missing:
                listed = ", ".join(repr(word) for word in missing)
                message = f"Missing required keyword(s): {listed}."
            else:
                message = "All required keywords are present."
            checks.append(CheckResult("keywords.required", not missing, message))

        if assertions.forbidden_keywords:
            found = [
                word
                for word in assertions.forbidden_keywords
                if (word if assertions.case_sensitive else word.lower()) in haystack
            ]
            if found:
                listed = ", ".join(repr(word) for word in found)
                message = f"Found forbidden keyword(s): {listed}."
            else:
                message = "No forbidden keywords are present."
            checks.append(CheckResult("keywords.forbidden", not found, message))

        if assertions.required_patterns:
            missing_patterns = [
                pattern
                for pattern in assertions.required_patterns
                if re.search(pattern, text, flags) is None
            ]
            if missing_patterns:
                listed = ", ".join(repr(pattern) for pattern in missing_patterns)
                message = f"Output does not match required pattern(s): {listed}."
            else:
                message = "All required patterns matched."
            checks.append(CheckResult("keywords.required_patterns", not missing_patterns, message))

        if assertions.forbidden_patterns:
            present = [
                pattern
                for pattern in assertions.forbidden_patterns
                if re.search(pattern, text, flags) is not None
            ]
            if present:
                listed = ", ".join(repr(pattern) for pattern in present)
                message = f"Output matches forbidden pattern(s): {listed}."
            else:
                message = "No forbidden patterns matched."
            checks.append(CheckResult("keywords.forbidden_patterns", not present, message))

        return checks
