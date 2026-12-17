"""SQLite history for evaluation runs and named baselines.

One file, created next to the working directory unless ``--db`` says otherwise.
Each ``save_run`` opens its own connection. The dashboard serves requests on
several threads, and SQLite connections do not like being shared across them.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ai_eval_qa.errors import SuiteError
from ai_eval_qa.pricing import estimate_run_cost
from ai_eval_qa.runner import CaseResult, RunReport
from ai_eval_qa.stats import percentile

DEFAULT_DB = ".ai_eval_qa.db"

_BASELINE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    suite_names TEXT NOT NULL,
    adapter TEXT NOT NULL,
    model TEXT NOT NULL,
    pass_rate REAL NOT NULL,
    passed INTEGER NOT NULL,
    failed INTEGER NOT NULL,
    total INTEGER NOT NULL,
    p50_latency_ms REAL NOT NULL,
    p95_latency_ms REAL NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    estimated_cost_usd REAL NOT NULL,
    estimated_cost_gbp REAL NOT NULL,
    cost_rate TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    suite_name TEXT NOT NULL,
    case_id TEXT NOT NULL,
    locale TEXT NOT NULL,
    tags TEXT NOT NULL,
    passed INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    model TEXT NOT NULL,
    prompt TEXT NOT NULL,
    rubric TEXT NOT NULL,
    system_prompt TEXT,
    output TEXT NOT NULL,
    error TEXT,
    checks_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS baselines (
    name TEXT PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    saved_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_run ON cases(run_id);
"""


def utc_now() -> str:
    """Return a UTC timestamp with a ``Z`` suffix and no microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def check_baseline_name(name: str) -> str:
    """Reject baseline names that are painful to pass through a shell."""
    if not isinstance(name, str) or _BASELINE_NAME.fullmatch(name) is None:
        raise SuiteError(
            "Baseline names must be 1-64 characters and use letters, digits, '.', '_' or '-'."
        )
    return name


@dataclass(slots=True)
class StoredCase:
    """One case row, ready for the API and the baseline diff."""

    suite_name: str
    case_id: str
    locale: str
    tags: list[str]
    passed: bool
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    model: str
    prompt: str
    rubric: str
    system: str | None
    output: str
    error: str | None
    checks: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "case_id": self.case_id,
            "locale": self.locale,
            "tags": list(self.tags),
            "passed": self.passed,
            "latency_ms": self.latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "model": self.model,
            "prompt": self.prompt,
            "rubric": self.rubric,
            "system": self.system,
            "output": self.output,
            "error": self.error,
            "checks": self.checks,
        }


@dataclass(slots=True)
class StoredRun:
    """A run loaded back out of SQLite."""

    id: int
    started_at: str
    suite_names: list[str]
    adapter: str
    model: str
    pass_rate: float
    passed: int
    failed: int
    total: int
    p50_latency_ms: float
    p95_latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    estimated_cost_gbp: float
    cost_rate: str
    cases: list[StoredCase] = field(default_factory=list)

    def to_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "started_at": self.started_at,
            "suites": list(self.suite_names),
            "adapter": self.adapter,
            "model": self.model,
            "pass_rate": round(self.pass_rate, 4),
            "passed": self.passed,
            "failed": self.failed,
            "total": self.total,
            "p50_latency_ms": self.p50_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "estimated_cost_gbp": round(self.estimated_cost_gbp, 6),
            "cost_rate": self.cost_rate,
        }

    def to_detail(self) -> dict[str, Any]:
        payload = self.to_summary()
        payload["cases"] = [case.to_dict() for case in self.cases]
        return payload


@dataclass(slots=True)
class StoredBaseline:
    """A named pointer at a stored run."""

    name: str
    run_id: int
    saved_at: str
    run: StoredRun

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "run_id": self.run_id,
            "saved_at": self.saved_at,
            "started_at": self.run.started_at,
            "adapter": self.run.adapter,
            "model": self.run.model,
            "pass_rate": round(self.run.pass_rate, 4),
            "p95_latency_ms": self.run.p95_latency_ms,
        }


class RunStore:
    """Read and write the local run database."""

    def __init__(self, path: str | Path = DEFAULT_DB) -> None:
        self.path = Path(path)
        if self.path.parent != Path("."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5.0)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _ensure(self) -> None:
        with self._connect() as connection:
            connection.executescript(_SCHEMA)

    def save_run(self, report: RunReport) -> int:
        """Insert ``report`` and return the new run id."""
        latencies = [case.latency_ms for case in report.cases]
        cost = estimate_run_cost(report)
        total = len(report.cases)
        passed = report.passed_count
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO runs (
                    started_at, suite_names, adapter, model, pass_rate, passed, failed, total,
                    p50_latency_ms, p95_latency_ms, prompt_tokens, completion_tokens,
                    estimated_cost_usd, estimated_cost_gbp, cost_rate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.started_at,
                    json.dumps([suite.name for suite in report.suites], ensure_ascii=False),
                    report.adapter,
                    report.model,
                    report.pass_rate,
                    passed,
                    total - passed,
                    total,
                    percentile(latencies, 50),
                    percentile(latencies, 95),
                    cost.prompt_tokens,
                    cost.completion_tokens,
                    cost.usd,
                    cost.gbp,
                    cost.rate,
                ),
            )
            run_id = int(cursor.lastrowid)
            connection.executemany(
                """
                INSERT INTO cases (
                    run_id, suite_name, case_id, locale, tags, passed, latency_ms,
                    prompt_tokens, completion_tokens, model, prompt, rubric, system_prompt,
                    output, error, checks_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [_case_row(run_id, case) for case in report.cases],
            )
            return run_id

    def list_runs(self, limit: int = 100) -> list[StoredRun]:
        """Return recent runs, newest first, without case bodies."""
        capped = max(1, min(int(limit), 500))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?",
                (capped,),
            ).fetchall()
        return [_run_from_row(row) for row in rows]

    def get_run(self, run_id: int) -> StoredRun | None:
        """Return one run and its cases, or ``None`` when the id is unknown."""
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            case_rows = connection.execute(
                "SELECT * FROM cases WHERE run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
        run = _run_from_row(row)
        run.cases = [_case_from_row(case_row) for case_row in case_rows]
        return run

    def save_baseline(self, name: str, run_id: int) -> None:
        """Point ``name`` at ``run_id``. Saving the same name again moves the pointer."""
        check_baseline_name(name)
        with self._connect() as connection:
            existing = connection.execute("SELECT id FROM runs WHERE id = ?", (run_id,)).fetchone()
            if existing is None:
                raise SuiteError(f"Run {run_id} does not exist.")
            connection.execute(
                """
                INSERT INTO baselines (name, run_id, saved_at) VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    run_id = excluded.run_id,
                    saved_at = excluded.saved_at
                """,
                (name, run_id, utc_now()),
            )

    def get_baseline(self, name: str) -> StoredBaseline | None:
        """Return the named baseline and the run it points at."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT name, run_id, saved_at FROM baselines WHERE name = ?",
                (name,),
            ).fetchone()
        if row is None:
            return None
        run = self.get_run(int(row["run_id"]))
        if run is None:
            return None
        return StoredBaseline(name=row["name"], run_id=int(row["run_id"]), saved_at=row["saved_at"], run=run)

    def list_baselines(self) -> list[StoredBaseline]:
        """Return baselines ordered by name."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT name, run_id, saved_at FROM baselines ORDER BY name"
            ).fetchall()
        baselines: list[StoredBaseline] = []
        for row in rows:
            run = self.get_run(int(row["run_id"]))
            if run is None:
                continue
            baselines.append(
                StoredBaseline(
                    name=row["name"],
                    run_id=int(row["run_id"]),
                    saved_at=row["saved_at"],
                    run=run,
                )
            )
        return baselines


def _case_row(run_id: int, case: CaseResult) -> tuple[Any, ...]:
    checks = [
        {
            "name": check.name,
            "passed": check.passed,
            "severity": check.severity,
            "message": check.message,
        }
        for check in case.checks
    ]
    return (
        run_id,
        case.suite_name,
        case.case_id,
        case.locale,
        json.dumps(case.tags, ensure_ascii=False),
        1 if case.passed else 0,
        case.latency_ms,
        case.prompt_tokens,
        case.completion_tokens,
        case.model,
        case.prompt,
        case.rubric,
        case.system,
        case.output,
        case.error,
        json.dumps(checks, ensure_ascii=False),
    )


def _run_from_row(row: sqlite3.Row) -> StoredRun:
    try:
        suite_names = json.loads(row["suite_names"])
    except json.JSONDecodeError:
        suite_names = []
    if not isinstance(suite_names, list):
        suite_names = []
    return StoredRun(
        id=int(row["id"]),
        started_at=row["started_at"],
        suite_names=[str(name) for name in suite_names],
        adapter=row["adapter"],
        model=row["model"],
        pass_rate=float(row["pass_rate"]),
        passed=int(row["passed"]),
        failed=int(row["failed"]),
        total=int(row["total"]),
        p50_latency_ms=float(row["p50_latency_ms"]),
        p95_latency_ms=float(row["p95_latency_ms"]),
        prompt_tokens=int(row["prompt_tokens"]),
        completion_tokens=int(row["completion_tokens"]),
        estimated_cost_usd=float(row["estimated_cost_usd"]),
        estimated_cost_gbp=float(row["estimated_cost_gbp"]),
        cost_rate=row["cost_rate"],
    )


def _case_from_row(row: sqlite3.Row) -> StoredCase:
    try:
        tags = json.loads(row["tags"])
    except json.JSONDecodeError:
        tags = []
    try:
        checks = json.loads(row["checks_json"])
    except json.JSONDecodeError:
        checks = []
    if not isinstance(tags, list):
        tags = []
    if not isinstance(checks, list):
        checks = []
    return StoredCase(
        suite_name=row["suite_name"],
        case_id=row["case_id"],
        locale=row["locale"],
        tags=[str(tag) for tag in tags],
        passed=bool(row["passed"]),
        latency_ms=float(row["latency_ms"]),
        prompt_tokens=int(row["prompt_tokens"]),
        completion_tokens=int(row["completion_tokens"]),
        model=row["model"],
        prompt=row["prompt"],
        rubric=row["rubric"],
        system=row["system_prompt"],
        output=row["output"],
        error=row["error"],
        checks=checks,
    )
