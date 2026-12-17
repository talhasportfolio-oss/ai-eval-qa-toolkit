"""Model adapters. The mock adapter is the default and needs no credentials."""

from __future__ import annotations

from ai_eval_qa.adapters.anthropic import AnthropicAdapter
from ai_eval_qa.adapters.base import ModelAdapter, estimate_tokens
from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.adapters.openai import OpenAIAdapter
from ai_eval_qa.errors import AdapterError

__all__ = [
    "AnthropicAdapter",
    "MockAdapter",
    "ModelAdapter",
    "OpenAIAdapter",
    "create_adapter",
    "estimate_tokens",
]


def create_adapter(name: str, *, model: str | None = None, timeout: float = 60.0) -> ModelAdapter:
    """Build a named adapter.

    ``mock`` never touches the network. ``openai`` and ``anthropic`` read
    ``OPENAI_API_KEY`` and ``ANTHROPIC_API_KEY`` when a request is made.
    """
    key = name.lower()
    if key == "mock":
        return MockAdapter(model=model)
    if key == "openai":
        return OpenAIAdapter(model=model, timeout=timeout)
    if key == "anthropic":
        return AnthropicAdapter(model=model, timeout=timeout)
    raise AdapterError(f"Unknown adapter {name!r}. Choose mock, openai, or anthropic.")
