"""Compare a run with a saved baseline and decide if the gate fails.

A regression is one of:

- a case that passed in the baseline and fails now
- a pass rate that fell by more than the allowed drop
- a p95 latency that grew by more than the allowed ratio
- a run that matched no cases when the baseline had some

Cases that were renamed show up as a removal plus an addition. That is noted
and does not, on its own, fail the gate. A case that fails in both runs is
not a new regression; the ordinary pass-rate check still sees it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Protocol

from ai_eval_qa.stats import percentile

DEFAULT_MAX_PASS_RATE_DROP = 0.0
DEFAULT_MAX_P95_INCREASE = 0.20


class _CaseLike(Protocol):
    suite_name: str
    case_id: str
    passed: bool
    latency_ms: float
    output: str
    prompt: str


class _RunLike(Protocol):
    pass_rate: float
    cases: list[Any]


@dataclass(slots=True)
class Regression:
    """One reason the gate failed."""

    kind: str
    message: str
    suite_name: str | None = None
    case_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message,
            "suite_name": self.suite_name,
            "case_id": self.case_id,
        }


@dataclass(slots=True)
class CaseDiff:
    """One case, as it looked in the baseline and in the new run."""

    suite_name: str
    case_id: str
    status: str
    base_passed: bool | None
    head_passed: bool | None
    base_latency_ms: float | None
    head_latency_ms: float | None
    base_output: str | None
    head_output: str | None
    prompt: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "case_id": self.case_id,
            "status": self.status,
            "base_passed": self.base_passed,
            "head_passed": self.head_passed,
            "base_latency_ms": self.base_latency_ms,
            "head_latency_ms": self.head_latency_ms,
            "base_output": self.base_output,
            "head_output": self.head_output,
            "prompt": self.prompt,
        }


@dataclass(slots=True)
class Comparison:
    """The gate result plus the per-case diff the dashboard draws."""

    regressions: list[Regression]
    notes: list[str]
    cases: list[CaseDiff]
    max_pass_rate_drop: float
    max_p95_increase: float

    @property
    def regressed(self) -> bool:
        return bool(self.regressions)


def compare_runs(
    base: _RunLike,
    head: _RunLike,
    *,
    max_pass_rate_drop: float = DEFAULT_MAX_PASS_RATE_DROP,
    max_p95_increase: float = DEFAULT_MAX_P95_INCREASE,
) -> Comparison:
    """Return regressions of ``head`` against ``base``."""
    if max_pass_rate_drop < 0:
        raise ValueError("max_pass_rate_drop cannot be negative.")
    if max_p95_increase < 0:
        raise ValueError("max_p95_increase cannot be negative.")

    base_cases = {_key(case): case for case in base.cases}
    head_cases = {_key(case): case for case in head.cases}
    regressions: list[Regression] = []
    notes: list[str] = []
    diffs: list[CaseDiff] = []

    for case in head.cases:
        key = _key(case)
        previous = base_cases.get(key)
        diffs.append(_diff(previous, case))
        if previous is not None and previous.passed and not case.passed:
            regressions.append(
                Regression(
                    "case",
                    f"{case.case_id} ({case.suite_name}) passed in the baseline and failed in this run.",
                    suite_name=case.suite_name,
                    case_id=case.case_id,
                )
            )

    for case in base.cases:
        key = _key(case)
        if key in head_cases:
            continue
        diffs.append(_diff(case, None))
        notes.append(f"{case.case_id} ({case.suite_name}) is in the baseline and missing from this run.")

    for case in head.cases:
        if _key(case) not in base_cases:
            notes.append(f"{case.case_id} ({case.suite_name}) is new in this run.")

    drop = base.pass_rate - head.pass_rate
    if drop > max_pass_rate_drop + 1e-12:
        regressions.append(
            Regression(
                "pass_rate",
                (
                    f"Pass rate fell from {base.pass_rate * 100:.1f}% to {head.pass_rate * 100:.1f}% "
                    f"(drop {drop * 100:.1f} points, limit {max_pass_rate_drop * 100:.1f})."
                ),
            )
        )

    base_p95 = _p95(base)
    head_p95 = _p95(head)
    ratio = _increase_ratio(base_p95, head_p95)
    if ratio is not None and ratio > max_p95_increase + 1e-12:
        if math.isinf(ratio):
            detail = f"p95 latency rose from 0 ms to {head_p95:.0f} ms"
        else:
            detail = (
                f"p95 latency rose from {base_p95:.0f} ms to {head_p95:.0f} ms, "
                f"an increase of {ratio * 100:.0f}%"
            )
        regressions.append(
            Regression(
                "latency",
                f"{detail} (limit {max_p95_increase * 100:.0f}%).",
            )
        )

    if len(list(base.cases)) > 0 and len(list(head.cases)) == 0:
        regressions.append(
            Regression(
                "coverage",
                f"This run matched no cases; the baseline had {len(list(base.cases))}.",
            )
        )

    return Comparison(
        regressions=regressions,
        notes=notes,
        cases=diffs,
        max_pass_rate_drop=max_pass_rate_drop,
        max_p95_increase=max_p95_increase,
    )


def format_comparison(
    name: str,
    baseline_run_id: int,
    baseline_started_at: str,
    comparison: Comparison,
) -> str:
    """Return the plain-text gate summary printed after a run."""
    lines = [f"Baseline {name} (run {baseline_run_id}, started {baseline_started_at})"]
    if not comparison.regressions and not comparison.notes:
        lines.append("No regressions.")
        return "\n".join(lines) + "\n"
    if comparison.regressions:
        lines.append("Regressions:")
        for item in comparison.regressions:
            lines.append(f"  - {item.message}")
    else:
        lines.append("No regressions.")
    if comparison.notes:
        lines.append("Notes:")
        for note in comparison.notes:
            lines.append(f"  - {note}")
    return "\n".join(lines) + "\n"


def comparison_to_dict(base: Any, head: Any, comparison: Comparison) -> dict[str, Any]:
    """JSON used by ``GET /api/compare``."""
    return {
        "base": _side_summary(base),
        "head": _side_summary(head),
        "thresholds": {
            "max_pass_rate_drop": comparison.max_pass_rate_drop,
            "max_p95_increase": comparison.max_p95_increase,
        },
        "regressed": comparison.regressed,
        "regressions": [item.to_dict() for item in comparison.regressions],
        "notes": list(comparison.notes),
        "cases": [case.to_dict() for case in comparison.cases],
    }


def _key(case: _CaseLike) -> tuple[str, str]:
    return (case.suite_name, case.case_id)


def _p95(run: _RunLike) -> float:
    return percentile([case.latency_ms for case in run.cases], 95)


def _increase_ratio(base_p95: float, head_p95: float) -> float | None:
    if head_p95 <= base_p95 + 1e-9:
        return None
    if base_p95 <= 0:
        return math.inf
    return (head_p95 - base_p95) / base_p95


def _diff(base: _CaseLike | None, head: _CaseLike | None) -> CaseDiff:
    if base is None and head is None:
        raise ValueError("A case diff needs at least one side.")
    suite_name = head.suite_name if head is not None else base.suite_name  # type: ignore[union-attr]
    case_id = head.case_id if head is not None else base.case_id  # type: ignore[union-attr]
    prompt = ""
    if head is not None and head.prompt:
        prompt = head.prompt
    elif base is not None:
        prompt = base.prompt
    status = _status(base, head)
    return CaseDiff(
        suite_name=suite_name,
        case_id=case_id,
        status=status,
        base_passed=None if base is None else base.passed,
        head_passed=None if head is None else head.passed,
        base_latency_ms=None if base is None else base.latency_ms,
        head_latency_ms=None if head is None else head.latency_ms,
        base_output=None if base is None else base.output,
        head_output=None if head is None else head.output,
        prompt=prompt,
    )


def _status(base: _CaseLike | None, head: _CaseLike | None) -> str:
    if base is None:
        return "added"
    if head is None:
        return "removed"
    if base.passed and not head.passed:
        return "regression"
    if not base.passed and head.passed:
        return "fixed"
    if base.output != head.output:
        return "changed"
    return "same"


def _side_summary(run: Any) -> dict[str, Any]:
    latencies = [case.latency_ms for case in run.cases]
    return {
        "id": getattr(run, "id", None),
        "started_at": getattr(run, "started_at", None),
        "adapter": getattr(run, "adapter", None),
        "model": getattr(run, "model", None),
        "pass_rate": round(float(run.pass_rate), 4),
        "p50_latency_ms": round(percentile(latencies, 50), 3),
        "p95_latency_ms": round(percentile(latencies, 95), 3),
        "total": len(list(run.cases)),
        "passed": sum(1 for case in run.cases if case.passed),
    }
