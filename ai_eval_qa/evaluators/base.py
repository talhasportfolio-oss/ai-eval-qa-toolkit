"""Evaluator interface.

A custom evaluator is a subclass with a ``name`` and an ``evaluate`` method
that returns zero or more :class:`~ai_eval_qa.models.CheckResult` items.
Checks with ``passed`` false fail the case. ``severity="warning"`` is recorded
in reports and still counts as a pass.
"""

from __future__ import annotations

from ai_eval_qa.models import CheckResult, ModelResponse, TestCase


class Evaluator:
    """Base class for deterministic output checks."""

    name = "evaluator"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        """Return the checks this evaluator applies to ``response``."""
        raise NotImplementedError
