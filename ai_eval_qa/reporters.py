"""Terminal, JSON, and Markdown renderings of a run report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_eval_qa import __version__
from ai_eval_qa.models import CheckResult
from ai_eval_qa.runner import CaseResult, RunReport, SuiteResult


def format_report(report: RunReport) -> str:
    """Return a plain-text summary table and any failed checks."""
    lines = [f"Adapter: {report.adapter} ({report.model})", ""]
    if not report.suites:
        lines.append("No suites were run.")
        return "\n".join(lines) + "\n"
    for suite in report.suites:
        lines.append(f"Suite: {suite.name}")
        if not suite.cases:
            lines.append("  No cases matched.")
            lines.append("")
            continue
        rows = [_case_row(case) for case in suite.cases]
        headers = ("Case", "Locale", "Checks", "Result", "Latency")
        widths = [len(header) for header in headers]
        for row in rows:
            for index, cell in enumerate(row):
                widths[index] = max(widths[index], len(cell))
        lines.append(_format_row(headers, widths))
        lines.append(_format_row(tuple("-" * width for width in widths), widths))
        for row in rows:
            lines.append(_format_row(row, widths))
        for case in suite.cases:
            if case.passed:
                continue
            lines.append(f"  {case.case_id}:")
            for check in case.checks:
                if not check.passed:
                    lines.append(f"    - {check.name}: {check.message}")
        lines.append(f"Passed {suite.passed_count}/{len(suite.cases)}")
        lines.append("")
    total = len(report.cases)
    rate = report.pass_rate * 100
    lines.append(f"Overall {report.passed_count}/{total} passed ({rate:.1f}%)")
    return "\n".join(lines).rstrip() + "\n"


def report_to_dict(report: RunReport) -> dict[str, Any]:
    """Return a JSON-serialisable report."""
    return {
        "version": __version__,
        "adapter": report.adapter,
        "model": report.model,
        "started_at": report.started_at,
        "passed": report.passed_count == len(report.cases),
        "summary": {
            "cases": len(report.cases),
            "passed": report.passed_count,
            "failed": len(report.cases) - report.passed_count,
            "pass_rate": round(report.pass_rate, 4),
        },
        "suites": [_suite_dict(suite) for suite in report.suites],
    }


def write_json(report: RunReport, path: str | Path) -> None:
    """Write the report as UTF-8 JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report_to_dict(report), indent=2, ensure_ascii=False)
    target.write_text(payload + "\n", encoding="utf-8")


def write_markdown(report: RunReport, path: str | Path) -> None:
    """Write a Markdown QA report."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(format_markdown(report), encoding="utf-8")


def format_markdown(report: RunReport) -> str:
    """Return the Markdown QA report."""
    total = len(report.cases)
    failed = total - report.passed_count
    lines = [
        "# QA report",
        "",
        f"- Adapter: `{report.adapter}`",
        f"- Model: `{report.model}`",
        f"- Started: {report.started_at}",
        f"- Cases: {total}",
        f"- Passed: {report.passed_count}",
        f"- Failed: {failed}",
        f"- Pass rate: {report.pass_rate * 100:.1f}%",
        "",
    ]
    for suite in report.suites:
        lines.append(f"## {suite.name}")
        lines.append("")
        if suite.description:
            lines.append(suite.description)
            lines.append("")
        if suite.path:
            lines.append(f"Source: `{suite.path}`")
            lines.append("")
        if not suite.cases:
            lines.append("No cases matched.")
            lines.append("")
            continue
        for case in suite.cases:
            status = "PASS" if case.passed else "FAIL"
            lines.append(f"### {case.case_id} ({status})")
            lines.append("")
            lines.append(f"- Locale: `{case.locale}`")
            if case.tags:
                lines.append("- Tags: " + ", ".join(f"`{tag}`" for tag in case.tags))
            lines.append(f"- Latency: {case.latency_ms:.1f} ms")
            lines.append(f"- Tokens: {case.prompt_tokens} prompt, {case.completion_tokens} completion")
            lines.append("")
            if case.rubric:
                lines.append("Rubric: " + case.rubric)
                lines.append("")
            lines.append("| Check | Result | Detail |")
            lines.append("| --- | --- | --- |")
            for check in case.checks:
                result = "PASS" if check.passed else "FAIL"
                if check.severity == "warning":
                    result = "WARN"
                lines.append(f"| { _cell(check.name) } | {result} | { _cell(check.message) } |")
            lines.append("")
            lines.extend(_code_block(case.output))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _case_row(case: CaseResult) -> tuple[str, str, str, str, str]:
    total = len(case.checks)
    ok = sum(1 for check in case.checks if check.passed)
    status = "PASS" if case.passed else "FAIL"
    return (case.case_id, case.locale, f"{ok}/{total}", status, f"{case.latency_ms:.0f} ms")


def _format_row(row: tuple[str, ...], widths: list[int]) -> str:
    return "  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row))


def _suite_dict(suite: SuiteResult) -> dict[str, Any]:
    return {
        "name": suite.name,
        "description": suite.description,
        "path": suite.path,
        "passed": suite.passed_count,
        "failed": len(suite.cases) - suite.passed_count,
        "cases": [_case_dict(case) for case in suite.cases],
    }


def _case_dict(case: CaseResult) -> dict[str, Any]:
    return {
        "id": case.case_id,
        "locale": case.locale,
        "tags": case.tags,
        "prompt": case.prompt,
        "rubric": case.rubric,
        "system": case.system,
        "passed": case.passed,
        "error": case.error,
        "model": case.model,
        "latency_ms": case.latency_ms,
        "prompt_tokens": case.prompt_tokens,
        "completion_tokens": case.completion_tokens,
        "output": case.output,
        "checks": [_check_dict(check) for check in case.checks],
    }


def _check_dict(check: CheckResult) -> dict[str, Any]:
    return {
        "name": check.name,
        "passed": check.passed,
        "severity": check.severity,
        "message": check.message,
    }


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _code_block(text: str) -> list[str]:
    fence = "```"
    while fence in text:
        fence += "`"
    body = text.rstrip("\n")
    if body:
        return ["Output:", "", fence, body, fence]
    return ["Output:", "", fence, fence]
