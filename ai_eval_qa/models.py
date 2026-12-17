"""Data objects shared by the loader, evaluators, and reporters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class AssertionConfig:
    """Machine-checked expectations for a single model output.

    Empty lists and ``None`` thresholds switch that check off. Locale spelling
    follows ``locale`` unless ``require_uk_english`` is set explicitly.
    """

    required_keywords: list[str] = field(default_factory=list)
    forbidden_keywords: list[str] = field(default_factory=list)
    required_patterns: list[str] = field(default_factory=list)
    forbidden_patterns: list[str] = field(default_factory=list)
    case_sensitive: bool = False
    json_schema: dict[str, Any] | None = None
    min_chars: int | None = None
    max_chars: int | None = None
    min_words: int | None = None
    max_words: int | None = None
    max_lines: int | None = None
    disallow_trailing_whitespace: bool = False
    disallow_pii: bool = False
    require_uk_english: bool | None = None
    currency: str | None = None
    date_format: str | None = None
    facts: list[str] = field(default_factory=list)
    use_context_as_facts: bool = False
    min_support_ratio: float = 0.6
    check_numeric_contradictions: bool = True
    max_latency_ms: float | None = None
    max_prompt_tokens: int | None = None
    max_completion_tokens: int | None = None
    max_total_tokens: int | None = None

    def spelling_locale(self, locale: str) -> str | None:
        """Return ``en-GB`` or ``en-US`` when spelling should be enforced."""
        if self.require_uk_english is True:
            return "en-GB"
        if self.require_uk_english is False:
            return None
        normalised = locale.replace("_", "-").lower()
        if normalised.startswith("en-gb"):
            return "en-GB"
        if normalised.startswith("en-us"):
            return "en-US"
        return None


@dataclass(slots=True)
class TestCase:
    """One prompt and the assertions used to judge the model output."""

    id: str
    prompt: str
    assertions: AssertionConfig
    locale: str = "en-GB"
    tags: list[str] = field(default_factory=list)
    context: str = ""
    system: str | None = None
    rubric: str = ""
    mock_output: str | None = None


@dataclass(slots=True)
class Suite:
    """A named collection of cases loaded from a JSON file."""

    name: str
    description: str
    cases: list[TestCase]
    path: str | None = None


@dataclass(slots=True)
class CheckResult:
    """Outcome of a single assertion."""

    name: str
    passed: bool
    message: str
    severity: str = "error"


@dataclass(slots=True)
class ModelResponse:
    """Text returned by an adapter, plus the measurements budget checks use."""

    text: str
    model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
