"""Structured-output checks against a small JSON Schema subset.

Supported keywords: type, properties, required, additionalProperties, items,
enum, const, pattern, minLength, maxLength, minimum, maximum,
exclusiveMinimum, exclusiveMaximum, minItems, and maxItems.

``type`` may be a string or a list of strings. Boolean values are not treated
as numbers. Patterns are unanchored, matching JSON Schema, so anchor them in
the suite when the whole value must match.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase

_TYPE_NAMES = frozenset({"object", "array", "string", "number", "integer", "boolean", "null"})
_UNSUPPORTED = frozenset({"allOf", "anyOf", "oneOf", "not", "$ref", "if", "then", "else"})


class SchemaEvaluator(Evaluator):
    """Validate JSON found in the model output."""

    name = "schema"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        schema = case.assertions.json_schema
        if schema is None:
            return []
        try:
            payload = extract_json(response.text)
        except ValueError as exc:
            return [CheckResult("schema.json", False, str(exc))]
        errors = validate_instance(payload, schema)
        if errors:
            preview = "; ".join(errors[:8])
            extra = len(errors) - 8
            if extra > 0:
                preview = f"{preview}; and {extra} more."
            return [CheckResult("schema.json", False, preview)]
        return [CheckResult("schema.json", True, "JSON matches the schema.")]


def extract_json(text: str) -> Any:
    """Return the first JSON value in ``text``.

    The value may be the whole output, a fenced code block, or the first
    balanced object or array embedded in surrounding prose.
    """
    stripped = text.strip()
    if not stripped:
        raise ValueError("No JSON value found in model output.")
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    for match in re.finditer(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE):
        candidate = match.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        try:
            value, _end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        return value
    raise ValueError("No JSON value found in model output.")


def validate_instance(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Return human-readable schema errors for ``instance``."""
    if not isinstance(schema, dict):
        return [f"{path} schema must be an object."]
    unsupported = sorted(_UNSUPPORTED.intersection(schema))
    if unsupported:
        joined = ", ".join(unsupported)
        return [f"{path} uses unsupported schema keyword(s): {joined}."]

    errors: list[str] = []
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path} must be {schema['const']!r}.")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path} must be one of {schema['enum']!r}.")

    expected = schema.get("type")
    if expected is not None:
        names = expected if isinstance(expected, list) else [expected]
        unknown = [name for name in names if name not in _TYPE_NAMES]
        if unknown:
            errors.append(f"{path} uses unsupported type {unknown[0]!r}.")
            return errors
        if not any(_matches_type(instance, name) for name in names):
            errors.append(f"{path} expected type {expected!r}.")
            return errors

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path} is shorter than minLength {schema['minLength']}.")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path} is longer than maxLength {schema['maxLength']}.")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(f"{path} does not match pattern {schema['pattern']!r}.")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        errors.extend(_number_errors(instance, schema, path))

    if isinstance(instance, dict):
        errors.extend(_object_errors(instance, schema, path))
    if isinstance(instance, list):
        errors.extend(_array_errors(instance, schema, path))
    return errors


def _matches_type(instance: Any, name: str) -> bool:
    if name == "object":
        return isinstance(instance, dict)
    if name == "array":
        return isinstance(instance, list)
    if name == "string":
        return isinstance(instance, str)
    if name == "integer":
        return isinstance(instance, int) and not isinstance(instance, bool)
    if name == "number":
        return isinstance(instance, (int, float)) and not isinstance(instance, bool)
    if name == "boolean":
        return isinstance(instance, bool)
    if name == "null":
        return instance is None
    return False


def _number_errors(instance: int | float, schema: dict[str, Any], path: str) -> list[str]:
    errors: list[str] = []
    if "minimum" in schema and instance < schema["minimum"]:
        errors.append(f"{path} is below minimum {schema['minimum']}.")
    if "maximum" in schema and instance > schema["maximum"]:
        errors.append(f"{path} is above maximum {schema['maximum']}.")
    if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
        errors.append(f"{path} must be greater than {schema['exclusiveMinimum']}.")
    if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
        errors.append(f"{path} must be less than {schema['exclusiveMaximum']}.")
    return errors


def _object_errors(instance: dict[str, Any], schema: dict[str, Any], path: str) -> list[str]:
    errors: list[str] = []
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return [f"{path}.properties must be an object."]
    required = schema.get("required", [])
    if not isinstance(required, list):
        return [f"{path}.required must be a list."]
    for key in required:
        if key not in instance:
            errors.append(f"{path}.{key} is required.")
    additional = schema.get("additionalProperties", True)
    for key, value in instance.items():
        if key in properties:
            errors.extend(validate_instance(value, properties[key], f"{path}.{key}"))
        elif additional is False:
            errors.append(f"{path}.{key} is not allowed.")
        elif isinstance(additional, dict):
            errors.extend(validate_instance(value, additional, f"{path}.{key}"))
    return errors


def _array_errors(instance: list[Any], schema: dict[str, Any], path: str) -> list[str]:
    errors: list[str] = []
    if "minItems" in schema and len(instance) < schema["minItems"]:
        errors.append(f"{path} has fewer than minItems {schema['minItems']}.")
    if "maxItems" in schema and len(instance) > schema["maxItems"]:
        errors.append(f"{path} has more than maxItems {schema['maxItems']}.")
    item_schema = schema.get("items")
    if isinstance(item_schema, dict):
        for index, value in enumerate(instance):
            errors.extend(validate_instance(value, item_schema, f"{path}[{index}]"))
    return errors
