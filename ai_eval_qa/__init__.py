"""LLM prompt evaluation and automated QA checks.

The runner loads JSON suites, calls a model adapter, and applies deterministic
evaluators. The mock adapter exercises the full path without an API key.
"""

from __future__ import annotations

__version__ = "0.1.0"

from ai_eval_qa.adapters import MockAdapter, create_adapter
from ai_eval_qa.errors import AdapterError, SuiteError
from ai_eval_qa.evaluators import Evaluator, load_evaluator, register_evaluator
from ai_eval_qa.loader import load_suite
from ai_eval_qa.models import CheckResult, ModelResponse, Suite, TestCase
from ai_eval_qa.runner import run_suite, run_suites

__all__ = [
    "AdapterError",
    "CheckResult",
    "Evaluator",
    "MockAdapter",
    "ModelResponse",
    "Suite",
    "SuiteError",
    "TestCase",
    "__version__",
    "create_adapter",
    "load_evaluator",
    "load_suite",
    "register_evaluator",
    "run_suite",
    "run_suites",
]
