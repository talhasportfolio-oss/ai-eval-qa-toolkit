"""Optional Anthropic Messages API adapter using the standard library."""

from __future__ import annotations

import os
import time
from typing import Any, Callable

from ai_eval_qa.adapters.base import ModelAdapter, estimate_tokens
from ai_eval_qa.adapters.http import post_json
from ai_eval_qa.adapters.retry import call_with_retry
from ai_eval_qa.errors import AdapterError
from ai_eval_qa.models import ModelResponse, TestCase

Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


class AnthropicAdapter(ModelAdapter):
    """Call ``POST /v1/messages``.

    The API key is read from ``ANTHROPIC_API_KEY`` unless one is passed in.
    ``transport`` replaces the HTTP call in tests.
    """

    name = "anthropic"
    default_model = "claude-3-5-haiku-latest"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        max_tokens: int = 1024,
        transport: Transport | None = None,
        base_url: str = "https://api.anthropic.com/v1/messages",
        max_retries: int = 2,
        retry_base_delay: float = 0.5,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        resolved = api_key if api_key is not None else os.environ.get("ANTHROPIC_API_KEY", "")
        if not resolved:
            raise AdapterError("ANTHROPIC_API_KEY is not set.")
        self.api_key = resolved
        self.model = model or self.default_model
        self.timeout = timeout
        self.max_tokens = max_tokens
        if max_retries < 0:
            raise AdapterError("max_retries cannot be negative.")
        if retry_base_delay < 0:
            raise AdapterError("retry_base_delay cannot be negative.")
        self.transport = transport or post_json
        self.base_url = base_url
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.sleep = time.sleep if sleep is None else sleep

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        case: TestCase | None = None,
    ) -> ModelResponse:
        del case
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        body = call_with_retry(
            self.transport,
            self.base_url,
            headers,
            payload,
            self.timeout,
            max_retries=self.max_retries,
            base_delay=self.retry_base_delay,
            sleep=self.sleep,
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 3)
        text = _message_text(body)
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        prompt_tokens = usage.get("input_tokens")
        completion_tokens = usage.get("output_tokens")
        return ModelResponse(
            text=text,
            model=self.model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else estimate_tokens(prompt),
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else estimate_tokens(text),
        )


def _message_text(body: dict[str, Any]) -> str:
    content = body.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type", "text") == "text"
        ]
        if parts or content == []:
            return "".join(parts)
    raise AdapterError("Anthropic response did not include text content.")
