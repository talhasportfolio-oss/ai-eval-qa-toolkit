"""Run one suite against several adapters at the same time.

The HTTP adapters block on ``urllib``, and each case is independent, so a
thread pool is enough. Results stay in the order the targets were given,
not the order the threads finished.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from ai_eval_qa.adapters.base import ModelAdapter
from ai_eval_qa.errors import SuiteError
from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import Suite
from ai_eval_qa.runner import RunReport, run_suites

EvaluatorFactory = Callable[[], list[Evaluator]]


def parse_target(spec: str) -> tuple[str, str | None]:
    """Split ``mock`` or ``openai:gpt-4o-mini`` into an adapter and a model."""
    if ":" not in spec:
        if not spec.strip():
            raise SuiteError("A compare target cannot be empty.")
        return spec.strip(), None
    adapter, _, model = spec.partition(":")
    adapter = adapter.strip()
    model = model.strip()
    if not adapter or not model:
        raise SuiteError(f"Target {spec!r} must look like 'mock' or 'openai:gpt-4o-mini'.")
    return adapter, model


def compare_adapters(
    suites: list[Suite],
    adapters: list[ModelAdapter],
    *,
    workers: int = 4,
    evaluators: list[Evaluator] | None = None,
    tags: list[str] | None = None,
    evaluator_factory: EvaluatorFactory | None = None,
) -> list[RunReport]:
    """Evaluate ``suites`` once per adapter.

    Pass ``evaluator_factory`` when the evaluator objects must not be shared
    across threads. The built-in evaluators do not keep per-call state, so
    sharing ``evaluators`` is fine for them.
    """
    if workers < 1:
        raise SuiteError("--workers must be at least 1.")
    if not adapters:
        raise SuiteError("Compare needs at least one target.")

    def _run(adapter: ModelAdapter) -> RunReport:
        chosen = evaluator_factory() if evaluator_factory is not None else evaluators
        return run_suites(suites, adapter, evaluators=chosen, tags=tags)

    if len(adapters) == 1 or workers == 1:
        return [_run(adapter) for adapter in adapters]

    with ThreadPoolExecutor(max_workers=min(workers, len(adapters))) as pool:
        futures = [pool.submit(_run, adapter) for adapter in adapters]
        return [future.result() for future in futures]
