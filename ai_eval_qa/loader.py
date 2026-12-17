"""Load JSON evaluation suites.

Suites are plain JSON. There is no YAML parser and no extra dependency.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ai_eval_qa.errors import SuiteError
from ai_eval_qa.models import AssertionConfig, Suite, TestCase

KNOWN_ASSERTION_KEYS = frozenset(
    {
        "required_keywords",
        "forbidden_keywords",
        "required_patterns",
        "forbidden_patterns",
        "case_sensitive",
        "json_schema",
        "min_chars",
        "max_chars",
        "min_words",
        "max_words",
        "max_lines",
        "disallow_trailing_whitespace",
        "disallow_pii",
        "require_uk_english",
        "currency",
        "date_format",
        "facts",
        "use_context_as_facts",
        "min_support_ratio",
        "check_numeric_contradictions",
        "max_latency_ms",
        "max_prompt_tokens",
        "max_completion_tokens",
        "max_total_tokens",
    }
)

_CURRENCIES = frozenset({"GBP", "USD", "EUR"})
_DATE_FORMATS = frozenset({"DMY", "MDY", "ISO"})


def load_suite(path: str | Path) -> Suite:
    """Read one suite file and return a :class:`Suite`."""
    suite_path = Path(path)
    try:
        raw_text = suite_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SuiteError(f"Could not read suite file {suite_path}: {exc.strerror}.") from exc
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SuiteError(f"{suite_path} is not valid JSON: {exc.msg} (line {exc.lineno}).") from exc
    if not isinstance(payload, dict):
        raise SuiteError(f"{suite_path} must contain a JSON object.")
    return suite_from_mapping(payload, path=str(suite_path))


def suite_from_mapping(payload: dict[str, Any], path: str | None = None) -> Suite:
    """Build a suite from an already-parsed JSON object."""
    name = _require_str(payload, "name", path or "suite")
    description = payload.get("description", "")
    if not isinstance(description, str):
        raise SuiteError("Suite description must be a string.")
    defaults = payload.get("defaults", {})
    if defaults is None:
        defaults = {}
    if not isinstance(defaults, dict):
        raise SuiteError("Suite defaults must be an object.")
    cases_raw = payload.get("cases")
    if not isinstance(cases_raw, list) or not cases_raw:
        raise SuiteError("Suite cases must be a non-empty list.")

    default_locale = defaults.get("locale", "en-GB")
    default_system = defaults.get("system")
    default_context = defaults.get("context", "")
    default_assertions = defaults.get("assertions", {})
    if not isinstance(default_locale, str) or not default_locale.strip():
        raise SuiteError("Default locale must be a non-empty string.")
    if default_system is not None and not isinstance(default_system, str):
        raise SuiteError("Default system prompt must be a string.")
    if not isinstance(default_context, str):
        raise SuiteError("Default context must be a string.")
    if not isinstance(default_assertions, dict):
        raise SuiteError("Default assertions must be an object.")

    cases: list[TestCase] = []
    seen: set[str] = set()
    for index, item in enumerate(cases_raw, start=1):
        case = _parse_case(
            item,
            index=index,
            default_locale=default_locale,
            default_system=default_system,
            default_context=default_context,
            default_assertions=default_assertions,
        )
        if case.id in seen:
            raise SuiteError(f"Duplicate case id {case.id!r}.")
        seen.add(case.id)
        cases.append(case)
    return Suite(name=name, description=description, cases=cases, path=path)


def _parse_case(
    item: Any,
    *,
    index: int,
    default_locale: str,
    default_system: str | None,
    default_context: str,
    default_assertions: dict[str, Any],
) -> TestCase:
    label = f"cases[{index}]"
    if not isinstance(item, dict):
        raise SuiteError(f"{label} must be an object.")
    case_id = _require_str(item, "id", label)
    prompt = _require_str(item, "prompt", label)
    locale = item.get("locale", default_locale)
    if not isinstance(locale, str) or not locale.strip():
        raise SuiteError(f"{label} locale must be a non-empty string.")
    tags = _string_list(item.get("tags", []), f"{label}.tags")
    context = item.get("context", default_context)
    if not isinstance(context, str):
        raise SuiteError(f"{label}.context must be a string.")
    system = item.get("system", default_system)
    if system is not None and not isinstance(system, str):
        raise SuiteError(f"{label}.system must be a string.")
    rubric = item.get("rubric", "")
    if not isinstance(rubric, str):
        raise SuiteError(f"{label}.rubric must be a string.")
    mock_output = item.get("mock_output")
    if mock_output is not None and not isinstance(mock_output, str):
        raise SuiteError(f"{label}.mock_output must be a string.")
    raw_assertions = item.get("assertions", {})
    if not isinstance(raw_assertions, dict):
        raise SuiteError(f"{label}.assertions must be an object.")
    merged = dict(default_assertions)
    merged.update(raw_assertions)
    assertions = assertions_from_mapping(merged, label=f"{label}.assertions")
    return TestCase(
        id=case_id,
        prompt=prompt,
        assertions=assertions,
        locale=locale.strip(),
        tags=tags,
        context=context,
        system=system,
        rubric=rubric,
        mock_output=mock_output,
    )


def assertions_from_mapping(data: dict[str, Any], label: str = "assertions") -> AssertionConfig:
    """Validate an assertions object and return an :class:`AssertionConfig`."""
    unknown = sorted(set(data) - KNOWN_ASSERTION_KEYS)
    if unknown:
        joined = ", ".join(unknown)
        raise SuiteError(f"{label} has unknown keys: {joined}.")
    currency = data.get("currency")
    if currency is not None:
        if not isinstance(currency, str):
            raise SuiteError(f"{label}.currency must be a string.")
        currency = currency.upper()
        if currency not in _CURRENCIES:
            raise SuiteError(f"{label}.currency must be one of GBP, USD, EUR.")
    date_format = data.get("date_format")
    if date_format is not None:
        if not isinstance(date_format, str):
            raise SuiteError(f"{label}.date_format must be a string.")
        date_format = date_format.upper()
        if date_format not in _DATE_FORMATS:
            raise SuiteError(f"{label}.date_format must be one of DMY, MDY, ISO.")
    patterns = _string_list(data.get("required_patterns", []), f"{label}.required_patterns")
    forbidden = _string_list(data.get("forbidden_patterns", []), f"{label}.forbidden_patterns")
    for pattern in patterns + forbidden:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise SuiteError(f"{label} has an invalid regular expression {pattern!r}: {exc}.") from exc
    ratio = data.get("min_support_ratio", 0.6)
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
        raise SuiteError(f"{label}.min_support_ratio must be a number from 0 to 1.")
    ratio = float(ratio)
    if not 0.0 <= ratio <= 1.0:
        raise SuiteError(f"{label}.min_support_ratio must be a number from 0 to 1.")
    schema = data.get("json_schema")
    if schema is not None and not isinstance(schema, dict):
        raise SuiteError(f"{label}.json_schema must be an object.")
    return AssertionConfig(
        required_keywords=_string_list(data.get("required_keywords", []), f"{label}.required_keywords"),
        forbidden_keywords=_string_list(data.get("forbidden_keywords", []), f"{label}.forbidden_keywords"),
        required_patterns=patterns,
        forbidden_patterns=forbidden,
        case_sensitive=_bool(data, "case_sensitive", False, label),
        json_schema=schema,
        min_chars=_opt_int(data, "min_chars", label),
        max_chars=_opt_int(data, "max_chars", label),
        min_words=_opt_int(data, "min_words", label),
        max_words=_opt_int(data, "max_words", label),
        max_lines=_opt_int(data, "max_lines", label),
        disallow_trailing_whitespace=_bool(data, "disallow_trailing_whitespace", False, label),
        disallow_pii=_bool(data, "disallow_pii", False, label),
        require_uk_english=_opt_bool(data, "require_uk_english", label),
        currency=currency,
        date_format=date_format,
        facts=_string_list(data.get("facts", []), f"{label}.facts"),
        use_context_as_facts=_bool(data, "use_context_as_facts", False, label),
        min_support_ratio=ratio,
        check_numeric_contradictions=_bool(data, "check_numeric_contradictions", True, label),
        max_latency_ms=_opt_number(data, "max_latency_ms", label),
        max_prompt_tokens=_opt_int(data, "max_prompt_tokens", label),
        max_completion_tokens=_opt_int(data, "max_completion_tokens", label),
        max_total_tokens=_opt_int(data, "max_total_tokens", label),
    )


def _require_str(payload: dict[str, Any], key: str, label: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SuiteError(f"{label}.{key} must be a non-empty string.")
    return value.strip()


def _string_list(value: Any, label: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise SuiteError(f"{label} must be a list of non-empty strings.")
    return [item.strip() for item in value]


def _bool(data: dict[str, Any], key: str, default: bool, label: str) -> bool:
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, bool):
        raise SuiteError(f"{label}.{key} must be a boolean.")
    return value


def _opt_bool(data: dict[str, Any], key: str, label: str) -> bool | None:
    if key not in data or data[key] is None:
        return None
    value = data[key]
    if not isinstance(value, bool):
        raise SuiteError(f"{label}.{key} must be a boolean.")
    return value


def _opt_int(data: dict[str, Any], key: str, label: str) -> int | None:
    if key not in data or data[key] is None:
        return None
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise SuiteError(f"{label}.{key} must be an integer.")
    if value < 0:
        raise SuiteError(f"{label}.{key} must be zero or greater.")
    return value


def _opt_number(data: dict[str, Any], key: str, label: str) -> float | None:
    if key not in data or data[key] is None:
        return None
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SuiteError(f"{label}.{key} must be a number.")
    if value < 0:
        raise SuiteError(f"{label}.{key} must be zero or greater.")
    return float(value)
