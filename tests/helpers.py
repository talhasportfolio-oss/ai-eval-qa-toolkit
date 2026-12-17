"""Shared constructors for unit tests."""

from __future__ import annotations

from ai_eval_qa.loader import assertions_from_mapping
from ai_eval_qa.models import ModelResponse, TestCase


def make_case(prompt: str = "Prompt.", locale: str = "en-GB", **assertions) -> TestCase:
    """Build a case from assertion fields."""
    return TestCase(
        id="case",
        prompt=prompt,
        locale=locale,
        assertions=assertions_from_mapping(assertions),
    )


def reply(
    text: str,
    *,
    latency_ms: float = 12.0,
    prompt_tokens: int = 8,
    completion_tokens: int = 8,
) -> ModelResponse:
    """Build a model response with stable measurements."""
    return ModelResponse(
        text=text,
        model="test-model",
        latency_ms=latency_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


class NotAnEvaluator:
    """Used to prove the loader rejects unrelated classes."""
