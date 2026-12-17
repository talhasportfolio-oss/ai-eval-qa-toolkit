"""Run suites against an adapter and collect check results."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from ai_eval_qa.adapters.base import ModelAdapter
from ai_eval_qa.errors import AdapterError
from ai_eval_qa.evaluators import builtin_evaluators
from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, Suite, TestCase


@dataclass(slots=True)
class CaseResult:
    """Checks and measurements for one case."""

    case_id: str
    suite_name: str
    locale: str
    tags: list[str]
    prompt: str
    rubric: str
    system: str | None
    passed: bool
    output: str
    model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    checks: list[CheckResult] = field(default_factory=list)
    error: str | None = None


@dataclass(slots=True)
class SuiteResult:
    """Results for every selected case in one suite."""

    name: str
    description: str
    path: str | None
    cases: list[CaseResult]

    @property
    def passed_count(self) -> int:
        return sum(1 for case in self.cases if case.passed)


@dataclass(slots=True)
class RunReport:
    """Combined result of one or more suites."""

    adapter: str
    model: str
    suites: list[SuiteResult]
    started_at: str

    @property
    def cases(self) -> list[CaseResult]:
        return [case for suite in self.suites for case in suite.cases]

    @property
    def passed_count(self) -> int:
        return sum(1 for case in self.cases if case.passed)

    @property
    def pass_rate(self) -> float:
        total = len(self.cases)
        if total == 0:
            return 1.0
        return self.passed_count / total


def run_suite(
    suite: Suite,
    adapter: ModelAdapter,
    evaluators: list[Evaluator] | None = None,
    tags: list[str] | None = None,
) -> SuiteResult:
    """Evaluate ``suite`` and return per-case results."""
    selected = _select(suite, tags)
    active = list(evaluators) if evaluators is not None else builtin_evaluators()
    cases = [_run_case(suite.name, case, adapter, active) for case in selected]
    return SuiteResult(name=suite.name, description=suite.description, path=suite.path, cases=cases)


def run_suites(
    suites: list[Suite],
    adapter: ModelAdapter,
    evaluators: list[Evaluator] | None = None,
    tags: list[str] | None = None,
) -> RunReport:
    """Evaluate several suites with the same adapter and evaluator list."""
    results = [run_suite(suite, adapter, evaluators, tags) for suite in suites]
    model = getattr(adapter, "model", adapter.name)
    for suite in results:
        for case in suite.cases:
            if case.model:
                model = case.model
                break
        else:
            continue
        break
    started = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return RunReport(adapter=adapter.name, model=model, suites=results, started_at=started)


def _select(suite: Suite, tags: list[str] | None) -> list[TestCase]:
    if not tags:
        return list(suite.cases)
    wanted = set(tags)
    return [case for case in suite.cases if wanted.intersection(case.tags)]


def _run_case(
    suite_name: str,
    case: TestCase,
    adapter: ModelAdapter,
    evaluators: list[Evaluator],
) -> CaseResult:
    model = getattr(adapter, "model", "")
    try:
        response = adapter.complete(case.prompt, system=case.system, case=case)
    except AdapterError as exc:
        message = str(exc)
        return CaseResult(
            case_id=case.id,
            suite_name=suite_name,
            locale=case.locale,
            tags=list(case.tags),
            prompt=case.prompt,
            rubric=case.rubric,
            system=case.system,
            passed=False,
            output="",
            model=model,
            latency_ms=0.0,
            prompt_tokens=0,
            completion_tokens=0,
            checks=[CheckResult("adapter.error", False, message)],
            error=message,
        )
    checks: list[CheckResult] = []
    for evaluator in evaluators:
        checks.extend(evaluator.evaluate(case, response))
    if not checks:
        checks.append(CheckResult("assertions.present", False, "Case has no applicable assertions."))
    return CaseResult(
        case_id=case.id,
        suite_name=suite_name,
        locale=case.locale,
        tags=list(case.tags),
        prompt=case.prompt,
        rubric=case.rubric,
        system=case.system,
        passed=all(check.passed for check in checks),
        output=response.text,
        model=response.model,
        latency_ms=response.latency_ms,
        prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
        checks=checks,
    )
