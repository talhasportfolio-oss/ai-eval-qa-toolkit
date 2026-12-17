"""Command line interface for ``ai-eval-qa``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ai_eval_qa import __version__
from ai_eval_qa.adapters import create_adapter
from ai_eval_qa.baseline import DEFAULT_MAX_P95_INCREASE, DEFAULT_MAX_PASS_RATE_DROP, compare_runs, format_comparison
from ai_eval_qa.compare import compare_adapters, parse_target
from ai_eval_qa.errors import AdapterError, SuiteError
from ai_eval_qa.evaluators import builtin_evaluators, load_evaluator
from ai_eval_qa.loader import load_suite
from ai_eval_qa.reporters import format_matrix, format_report, write_json, write_junit, write_markdown
from ai_eval_qa.runner import RunReport, run_suites
from ai_eval_qa.storage import DEFAULT_DB, RunStore, check_baseline_name


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser used by the console script."""
    parser = argparse.ArgumentParser(
        prog="ai-eval-qa",
        description="Evaluate LLM prompts, keep a local history, and gate regressions.",
    )
    parser.add_argument("--version", action="version", version=f"ai-eval-qa {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="Run one or more JSON evaluation suites.")
    _add_suite_args(run)
    run.add_argument("--adapter", default="mock", choices=["mock", "openai", "anthropic"])
    run.add_argument("--model", default=None, help="Model name for a live adapter.")
    run.add_argument("--save-baseline", default=None, metavar="NAME", help="Point this name at the run.")
    run.add_argument(
        "--compare-baseline",
        default=None,
        metavar="NAME",
        help="Fail the run when it regresses against this baseline.",
    )
    run.add_argument(
        "--max-pass-rate-drop",
        type=float,
        default=DEFAULT_MAX_PASS_RATE_DROP,
        help="Allowed drop in pass rate, as a fraction. Default: 0 (any drop fails).",
    )
    run.add_argument(
        "--max-p95-increase",
        type=float,
        default=DEFAULT_MAX_P95_INCREASE,
        help="Allowed relative p95 increase. Default: 0.20 (20%%).",
    )

    compare = subparsers.add_parser("compare", help="Run suites across several adapters in parallel.")
    _add_suite_args(compare)
    compare.add_argument(
        "--target",
        action="append",
        required=True,
        help="Adapter or adapter:model. Repeat for each column. Example: openai:gpt-4o-mini",
    )
    compare.add_argument("--workers", type=int, default=4, help="How many adapters to run at once. Default: 4.")

    serve = subparsers.add_parser("serve", help="Open the local run dashboard.")
    serve.add_argument("--db", default=DEFAULT_DB, help=f"SQLite file. Default: {DEFAULT_DB}")
    serve.add_argument("--host", default="127.0.0.1", help="Bind address. Default: 127.0.0.1")
    serve.add_argument("--port", type=int, default=8765, help="Port. Default: 8765.")

    subparsers.add_parser("evaluators", help="List the built-in evaluators.")
    return parser


def _add_suite_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("suites", nargs="+", help="Paths to suite JSON files.")
    parser.add_argument("--timeout", type=float, default=60.0, help="HTTP timeout in seconds.")
    parser.add_argument("--tag", action="append", default=[], help="Run cases that carry this tag. Repeatable.")
    parser.add_argument("--json-out", default=None, help="Write a JSON report to this path.")
    parser.add_argument("--md-out", default=None, help="Write a Markdown report to this path.")
    parser.add_argument("--junit-out", default=None, help="Write JUnit XML to this path.")
    parser.add_argument("--db", default=DEFAULT_DB, help=f"SQLite history file. Default: {DEFAULT_DB}")
    parser.add_argument(
        "--fail-under",
        type=float,
        default=1.0,
        help="Exit with status 1 when the pass rate is below this value. Default: 1.0.",
    )
    parser.add_argument(
        "--evaluator",
        action="append",
        default=[],
        help="Extra evaluator as module:Class, appended after the built-in checks. Repeatable.",
    )


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process status code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "evaluators":
            for evaluator in builtin_evaluators():
                print(evaluator.name)
            return 0
        if args.command == "run":
            return _cmd_run(args)
        if args.command == "compare":
            return _cmd_compare(args)
        if args.command == "serve":
            return _cmd_serve(args)
    except (SuiteError, AdapterError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"error: unknown command {args.command}", file=sys.stderr)
    return 2


def console_main() -> None:
    """Entry point for the ``ai-eval-qa`` console script."""
    sys.exit(main())


def _cmd_run(args: argparse.Namespace) -> int:
    _check_common(args)
    if args.save_baseline:
        check_baseline_name(args.save_baseline)
    if args.compare_baseline:
        check_baseline_name(args.compare_baseline)
    _check_thresholds(args.max_pass_rate_drop, args.max_p95_increase)
    adapter = create_adapter(args.adapter, model=args.model, timeout=args.timeout)
    suites = [load_suite(path) for path in args.suites]
    report = run_suites(suites, adapter, evaluators=_evaluator_list(args), tags=args.tag or None)
    return _finish_run(args, [report], compare_baseline=args.compare_baseline, save_baseline=args.save_baseline)


def _cmd_compare(args: argparse.Namespace) -> int:
    _check_common(args)
    if args.workers < 1:
        raise SuiteError("--workers must be at least 1.")
    targets = [parse_target(spec) for spec in args.target]
    # Build every adapter before starting threads, so a missing key fails the
    # command instead of failing one column halfway through.
    adapters = [create_adapter(name, model=model, timeout=args.timeout) for name, model in targets]
    suites = [load_suite(path) for path in args.suites]
    specs = list(args.evaluator)

    def factory():
        return builtin_evaluators() + [load_evaluator(spec) for spec in specs]

    # Import once up front so a bad module:Class fails before the pool starts.
    factory()
    reports = compare_adapters(
        suites,
        adapters,
        workers=args.workers,
        tags=args.tag or None,
        evaluator_factory=factory,
    )
    status = _finish_run(args, reports, compare_baseline=None, save_baseline=None, echo_report=False)
    sys.stdout.write(format_matrix(reports))
    return status


def _cmd_serve(args: argparse.Namespace) -> int:
    if not 0 < args.port < 65536:
        raise SuiteError("--port must be between 1 and 65535.")
    from ai_eval_qa.web.server import serve

    try:
        serve(args.db, args.host, args.port)
    except OSError as exc:
        print(f"error: could not listen on {args.host}:{args.port} ({exc.strerror or exc}).", file=sys.stderr)
        return 2
    return 0


def _finish_run(
    args: argparse.Namespace,
    reports: list[RunReport],
    *,
    compare_baseline: str | None,
    save_baseline: str | None,
    echo_report: bool = True,
) -> int:
    """Print, write reports, store history, and return the exit status.

    ``run`` passes a single report and may compare it with a baseline.
    ``compare`` passes one report per target and only stores them.
    """
    single = len(reports) == 1
    if not single and (args.json_out or args.md_out):
        raise SuiteError("--json-out and --md-out write one run. On compare, use --junit-out.")
    if single and echo_report:
        sys.stdout.write(format_report(reports[0]))
    if single and args.json_out:
        write_json(reports[0], args.json_out)
    if single and args.md_out:
        write_markdown(reports[0], args.md_out)
    if args.junit_out:
        write_junit(reports if not single else reports[0], args.junit_out)

    store = RunStore(args.db)
    run_ids = [store.save_run(report) for report in reports]
    for report, run_id in zip(reports, run_ids):
        if single:
            print(f"Saved run {run_id} to {args.db}")
        else:
            print(f"Saved run {run_id} ({report.adapter}/{report.model}) to {args.db}")

    status = 0
    if single and compare_baseline:
        baseline = store.get_baseline(compare_baseline)
        if baseline is None:
            raise SuiteError(
                f"No baseline named {compare_baseline!r}. Save one with --save-baseline {compare_baseline}."
            )
        comparison = compare_runs(
            baseline.run,
            reports[0],
            max_pass_rate_drop=args.max_pass_rate_drop,
            max_p95_increase=args.max_p95_increase,
        )
        sys.stdout.write(
            format_comparison(baseline.name, baseline.run_id, baseline.run.started_at, comparison)
        )
        if comparison.regressed:
            status = 1

    if single and save_baseline:
        store.save_baseline(save_baseline, run_ids[0])
        print(f"Saved baseline {save_baseline} -> run {run_ids[0]}")

    if all(not report.cases for report in reports):
        print("No cases matched.", file=sys.stderr)
        return status
    for report in reports:
        if report.pass_rate + 1e-9 < args.fail_under:
            status = 1
    return status


def _check_common(args: argparse.Namespace) -> None:
    if not 0.0 <= args.fail_under <= 1.0:
        raise SuiteError("--fail-under must be between 0 and 1.")
    db_path = Path(args.db)
    if db_path.exists() and db_path.is_dir():
        raise SuiteError(f"--db {args.db} is a directory.")


def _check_thresholds(max_pass_rate_drop: float, max_p95_increase: float) -> None:
    if max_pass_rate_drop < 0 or max_pass_rate_drop > 1:
        raise SuiteError("--max-pass-rate-drop must be between 0 and 1.")
    if max_p95_increase < 0:
        raise SuiteError("--max-p95-increase cannot be negative.")


def _evaluator_list(args: argparse.Namespace):
    evaluators = builtin_evaluators()
    for spec in args.evaluator:
        evaluators.append(load_evaluator(spec))
    return evaluators
