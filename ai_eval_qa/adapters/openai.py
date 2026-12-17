"""Optional OpenAI chat-completions adapter using the standard library."""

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


class OpenAIAdapter(ModelAdapter):
    """Call ``POST /v1/chat/completions``.

    The API key is read from ``OPENAI_API_KEY`` unless one is passed in.
    ``transport`` replaces the HTTP call in tests.
    """

    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        temperature: float = 0.0,
        transport: Transport | None = None,
        base_url: str = "https://api.openai.com/v1/chat/completions",
        max_retries: int = 2,
        retry_base_delay: float = 0.5,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        resolved = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        if not resolved:
            raise AdapterError("OPENAI_API_KEY is not set.")
        self.api_key = resolved
        self.model = model or self.default_model
        self.timeout = timeout
        self.temperature = temperature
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
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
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
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        return ModelResponse(
            text=text,
            model=self.model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else estimate_tokens(prompt),
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else estimate_tokens(text),
        )


def _message_text(body: dict[str, Any]) -> str:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AdapterError("OpenAI response did not include any choices.")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise AdapterError("OpenAI response did not include a message.")
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        return "".join(parts)
    raise AdapterError("OpenAI response content was not text.")
