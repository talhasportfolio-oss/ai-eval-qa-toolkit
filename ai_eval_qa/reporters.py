"""Terminal, JSON, and Markdown renderings of a run report."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from ai_eval_qa import __version__
from ai_eval_qa.models import CheckResult
from ai_eval_qa.pricing import estimate_run_cost, format_cost
from ai_eval_qa.runner import CaseResult, RunReport, SuiteResult
from ai_eval_qa.stats import percentile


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
    if report.cases:
        lines.append(latency_line(report))
        lines.append(cost_line(report))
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
        "estimate": _estimate_dict(report),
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
    ]
    if report.cases:
        p50, p95 = _latency_pair(report)
        lines.append(f"- p50 latency: {p50:.0f} ms")
        lines.append(f"- p95 latency: {p95:.0f} ms")
        lines.append(f"- Estimated cost: {format_cost(estimate_run_cost(report), note_fallback=True)}")
    lines.append("")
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


def latency_line(report: RunReport) -> str:
    """One line with p50 and p95 for the terminal summary."""
    p50, p95 = _latency_pair(report)
    return f"Latency p50 {p50:.0f} ms, p95 {p95:.0f} ms"


def cost_line(report: RunReport) -> str:
    """One line with the GBP/USD estimate and the token total."""
    estimate = estimate_run_cost(report)
    tokens = estimate.prompt_tokens + estimate.completion_tokens
    return f"Estimated cost {format_cost(estimate, note_fallback=True)}, {tokens} tokens"


def format_matrix(reports: list[RunReport]) -> str:
    """Return the comparison table printed by ``ai-eval-qa compare``."""
    headers = ("Target", "Pass rate", "Failed", "p50", "p95", "Est. cost")
    rows: list[tuple[str, ...]] = []
    failed_lines: list[str] = []
    for report in reports:
        total = len(report.cases)
        failed = total - report.passed_count
        p50, p95 = _latency_pair(report)
        label = f"{report.adapter} ({report.model})"
        rows.append(
            (
                label,
                f"{report.pass_rate * 100:.1f}%",
                str(failed),
                f"{p50:.0f} ms",
                f"{p95:.0f} ms",
                format_cost(estimate_run_cost(report), note_fallback=True),
            )
        )
        if failed:
            ids = [case.case_id for case in report.cases if not case.passed]
            failed_lines.append(f"  {label}: {', '.join(ids)}")
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    lines = [_format_row(headers, widths), _format_row(tuple("-" * width for width in widths), widths)]
    lines.extend(_format_row(row, widths) for row in rows)
    if failed_lines:
        lines.append("")
        lines.append("Failed cases")
        lines.extend(failed_lines)
    return "\n".join(lines).rstrip() + "\n"


def write_junit(report_or_reports: RunReport | list[RunReport], path: str | Path) -> None:
    """Write JUnit XML so a CI job can treat eval cases like any other tests."""
    reports = report_or_reports if isinstance(report_or_reports, list) else [report_or_reports]
    suites: list[ET.Element] = []
    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_time = 0.0
    for report in reports:
        for suite in report.suites:
            suite_failures = 0
            suite_errors = 0
            suite_time = sum(case.latency_ms for case in suite.cases) / 1000.0
            element = ET.Element(
                "testsuite",
                {
                    "name": f"{report.adapter} | {report.model} | {suite.name}",
                    "tests": str(len(suite.cases)),
                    "failures": "0",
                    "errors": "0",
                    "time": f"{suite_time:.3f}",
                },
            )
            for case in suite.cases:
                case_el = ET.SubElement(
                    element,
                    "testcase",
                    {
                        "name": case.case_id,
                        "classname": suite.name,
                        "time": f"{case.latency_ms / 1000.0:.3f}",
                    },
                )
                if case.error:
                    suite_errors += 1
                    error = ET.SubElement(
                        case_el,
                        "error",
                        {"type": "adapter", "message": _one_line(case.error)},
                    )
                    error.text = case.error
                elif not case.passed:
                    suite_failures += 1
                    failed = [check for check in case.checks if not check.passed]
                    message = "; ".join(f"{check.name}: {check.message}" for check in failed) or "Case failed."
                    failure = ET.SubElement(
                        case_el,
                        "failure",
                        {"type": "assertion", "message": _one_line(message)},
                    )
                    failure.text = "\n".join(f"{check.name}: {check.message}" for check in failed)
            element.set("failures", str(suite_failures))
            element.set("errors", str(suite_errors))
            suites.append(element)
            total_tests += len(suite.cases)
            total_failures += suite_failures
            total_errors += suite_errors
            total_time += suite_time
    root = ET.Element(
        "testsuites",
        {
            "name": "ai-eval-qa",
            "tests": str(total_tests),
            "failures": str(total_failures),
            "errors": str(total_errors),
            "time": f"{total_time:.3f}",
        },
    )
    for element in suites:
        root.append(element)
    ET.indent(root, space="  ")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n")


def _estimate_dict(report: RunReport) -> dict[str, Any]:
    p50, p95 = _latency_pair(report)
    payload = estimate_run_cost(report).as_dict()
    payload["p50_latency_ms"] = round(p50, 3)
    payload["p95_latency_ms"] = round(p95, 3)
    return payload


def _latency_pair(report: RunReport) -> tuple[float, float]:
    values = [case.latency_ms for case in report.cases]
    return percentile(values, 50), percentile(values, 95)


def _one_line(text: str, limit: int = 240) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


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
