"""Built-in evaluators and the small registry used by the runner."""

from __future__ import annotations

import importlib

from ai_eval_qa.errors import SuiteError
from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.evaluators.budget import BudgetEvaluator
from ai_eval_qa.evaluators.formatting import FormattingEvaluator
from ai_eval_qa.evaluators.groundedness import GroundednessEvaluator
from ai_eval_qa.evaluators.keywords import KeywordEvaluator
from ai_eval_qa.evaluators.pii import PiiSecretsEvaluator
from ai_eval_qa.evaluators.schema import SchemaEvaluator
from ai_eval_qa.evaluators.uk_english import UKEnglishEvaluator

_BUILTIN: tuple[type[Evaluator], ...] = (
    KeywordEvaluator,
    SchemaEvaluator,
    FormattingEvaluator,
    UKEnglishEvaluator,
    GroundednessEvaluator,
    PiiSecretsEvaluator,
    BudgetEvaluator,
)
_REGISTERED: list[type[Evaluator]] = []


def register_evaluator(cls: type[Evaluator] | None = None):
    """Register an evaluator subclass so :func:`builtin_evaluators` includes it.

    Can be used as ``@register_evaluator`` or called with a class.
    """

    def _wrap(inner: type[Evaluator]) -> type[Evaluator]:
        if not isinstance(inner, type) or not issubclass(inner, Evaluator):
            raise TypeError("register_evaluator expects an Evaluator subclass.")
        _REGISTERED.append(inner)
        return inner

    if cls is None:
        return _wrap
    return _wrap(cls)


def clear_registered_evaluators() -> None:
    """Remove evaluators added via :func:`register_evaluator`."""
    _REGISTERED.clear()


def builtin_evaluators() -> list[Evaluator]:
    """Return a fresh list of built-in evaluators plus any registered extras."""
    return [cls() for cls in _BUILTIN] + [cls() for cls in _REGISTERED]


def load_evaluator(spec: str) -> Evaluator:
    """Import ``module:Class`` and return an evaluator instance."""
    if ":" not in spec:
        raise SuiteError(f"Evaluator {spec!r} must be written as module:Class.")
    module_name, _, class_name = spec.partition(":")
    if not module_name or not class_name:
        raise SuiteError(f"Evaluator {spec!r} must be written as module:Class.")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        raise SuiteError(f"Could not import evaluator module {module_name!r}.") from exc
    try:
        cls = getattr(module, class_name)
    except AttributeError as exc:
        raise SuiteError(f"Module {module_name!r} has no attribute {class_name!r}.") from exc
    if not isinstance(cls, type) or not issubclass(cls, Evaluator):
        raise SuiteError(f"{spec} is not an Evaluator subclass.")
    return cls()


__all__ = [
    "BudgetEvaluator",
    "Evaluator",
    "FormattingEvaluator",
    "GroundednessEvaluator",
    "KeywordEvaluator",
    "PiiSecretsEvaluator",
    "SchemaEvaluator",
    "UKEnglishEvaluator",
    "builtin_evaluators",
    "clear_registered_evaluators",
    "load_evaluator",
    "register_evaluator",
]
