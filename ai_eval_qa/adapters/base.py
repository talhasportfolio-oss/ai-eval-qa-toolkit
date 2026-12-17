"""Adapter interface and the shared token estimate."""

from __future__ import annotations

from ai_eval_qa.models import ModelResponse, TestCase


class ModelAdapter:
    """Callable model backend used by the runner.

    ``complete`` receives the case so offline adapters can return a prepared
    answer. Live adapters ignore ``case`` and call their HTTP API.
    """

    name = "adapter"
    model = "unspecified"

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        case: TestCase | None = None,
    ) -> ModelResponse:
        raise NotImplementedError


def estimate_tokens(text: str) -> int:
    """Estimate tokens as roughly four characters each.

    Used when a provider omits usage data, and always by the mock adapter.
    """
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)
