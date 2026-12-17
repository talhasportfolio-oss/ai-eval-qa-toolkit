"""Latency and token-budget checks.

Token counts come from the adapter. Live adapters use API usage fields when
the provider returns them, and a character estimate otherwise. The mock
adapter always estimates tokens and reports a fixed latency so runs are
repeatable.
"""

from __future__ import annotations

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase


class BudgetEvaluator(Evaluator):
    """Fail when latency or token counts exceed the case thresholds."""

    name = "budget"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        assertions = case.assertions
        checks: list[CheckResult] = []
        if assertions.max_latency_ms is not None:
            ok = response.latency_ms <= assertions.max_latency_ms
            message = (
                f"Latency {response.latency_ms:.1f} ms is within {assertions.max_latency_ms:.1f} ms."
                if ok
                else f"Latency {response.latency_ms:.1f} ms exceeds {assertions.max_latency_ms:.1f} ms."
            )
            checks.append(CheckResult("budget.latency", ok, message))
        if assertions.max_prompt_tokens is not None:
            ok = response.prompt_tokens <= assertions.max_prompt_tokens
            message = (
                f"Prompt tokens {response.prompt_tokens} are within {assertions.max_prompt_tokens}."
                if ok
                else f"Prompt tokens {response.prompt_tokens} exceed {assertions.max_prompt_tokens}."
            )
            checks.append(CheckResult("budget.prompt_tokens", ok, message))
        if assertions.max_completion_tokens is not None:
            ok = response.completion_tokens <= assertions.max_completion_tokens
            message = (
                f"Completion tokens {response.completion_tokens} are within {assertions.max_completion_tokens}."
                if ok
                else f"Completion tokens {response.completion_tokens} exceed {assertions.max_completion_tokens}."
            )
            checks.append(CheckResult("budget.completion_tokens", ok, message))
        if assertions.max_total_tokens is not None:
            total = response.prompt_tokens + response.completion_tokens
            ok = total <= assertions.max_total_tokens
            message = (
                f"Total tokens {total} are within {assertions.max_total_tokens}."
                if ok
                else f"Total tokens {total} exceed {assertions.max_total_tokens}."
            )
            checks.append(CheckResult("budget.total_tokens", ok, message))
        return checks
