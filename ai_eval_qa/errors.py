"""Errors raised while loading suites or calling a model adapter."""

from __future__ import annotations


class SuiteError(ValueError):
    """A suite file is missing, unreadable, or does not match the expected shape."""


class AdapterError(RuntimeError):
    """A model adapter could not complete a prompt."""


class TransientHTTPError(AdapterError):
    """An HTTP 429 or 5xx. The OpenAI and Anthropic adapters retry these."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
