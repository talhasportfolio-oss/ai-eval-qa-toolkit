"""Offline adapter with deterministic replies and measurements."""

from __future__ import annotations

from ai_eval_qa.adapters.base import ModelAdapter, estimate_tokens
from ai_eval_qa.models import ModelResponse, TestCase


class MockAdapter(ModelAdapter):
    """Return prepared or fallback text without calling a network API.

    Lookup order is an explicit response map, then ``case.mock_output``, then
    a fixed sentence. Latency defaults to 12 ms so budget checks are stable.
    """

    name = "mock"
    model = "mock-deterministic"

    def __init__(
        self,
        responses: dict[str, str] | None = None,
        latency_ms: float = 12.0,
        model: str | None = None,
    ) -> None:
        self.responses = dict(responses or {})
        self.latency_ms = latency_ms
        if model:
            self.model = model

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        case: TestCase | None = None,
    ) -> ModelResponse:
        if case is not None and case.id in self.responses:
            text = self.responses[case.id]
        elif case is not None and case.mock_output is not None:
            text = case.mock_output
        else:
            text = "This is a deterministic offline reply. No live model was called."
        prompt_text = f"{system or ''}\n{prompt}"
        return ModelResponse(
            text=text,
            model=self.model,
            latency_ms=self.latency_ms,
            prompt_tokens=estimate_tokens(prompt_text),
            completion_tokens=estimate_tokens(text),
        )
