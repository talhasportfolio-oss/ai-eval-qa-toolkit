"""Command line interface for ``ai-eval-qa``."""

from __future__ import annotations

import argparse
import sys

from ai_eval_qa import __version__
from ai_eval_qa.adapters import create_adapter
from ai_eval_qa.errors import AdapterError, SuiteError
from ai_eval_qa.evaluators import builtin_evaluators, load_evaluator
from ai_eval_qa.loader import load_suite
from ai_eval_qa.reporters import format_report, write_json, write_markdown
from ai_eval_qa.runner import run_suites


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser used by the console script."""
    parser = argparse.ArgumentParser(
        prog="ai-eval-qa",
        description="Evaluate LLM prompts and write QA reports.",
    )
    parser.add_argument("--version", action="version", version=f"ai-eval-qa {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="Run one or more JSON evaluation suites.")
    run.add_argument("suites", nargs="+", help="Paths to suite JSON files.")
    run.add_argument("--adapter", default="mock", choices=["mock", "openai", "anthropic"])
    run.add_argument("--model", default=None, help="Model name for a live adapter.")
    run.add_argument("--timeout", type=float, default=60.0, help="HTTP timeout in seconds.")
    run.add_argument("--tag", action="append", default=[], help="Run cases that carry this tag. Repeatable.")
    run.add_argument("--json-out", default=None, help="Write a JSON report to this path.")
    run.add_argument("--md-out", default=None, help="Write a Markdown report to this path.")
    run.add_argument(
        "--fail-under",
        type=float,
        default=1.0,
        help="Exit with status 1 when the pass rate is below this value. Default: 1.0.",
    )
    run.add_argument(
        "--evaluator",
        action="append",
        default=[],
        help="Extra evaluator as module:Class, appended after the built-in checks. Repeatable.",
    )

    subparsers.add_parser("evaluators", help="List the built-in evaluators.")
    return parser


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
    except (SuiteError, AdapterError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"error: unknown command {args.command}", file=sys.stderr)
    return 2


def console_main() -> None:
    """Entry point for the ``ai-eval-qa`` console script."""
    sys.exit(main())


def _cmd_run(args: argparse.Namespace) -> int:
    if not 0.0 <= args.fail_under <= 1.0:
        raise SuiteError("--fail-under must be between 0 and 1.")
    adapter = create_adapter(args.adapter, model=args.model, timeout=args.timeout)
    suites = [load_suite(path) for path in args.suites]
    evaluators = builtin_evaluators()
    for spec in args.evaluator:
        evaluators.append(load_evaluator(spec))
    report = run_suites(suites, adapter, evaluators=evaluators, tags=args.tag or None)
    sys.stdout.write(format_report(report))
    if args.json_out:
        write_json(report, args.json_out)
    if args.md_out:
        write_markdown(report, args.md_out)
    if not report.cases:
        print("No cases matched.", file=sys.stderr)
        return 0
    if report.pass_rate + 1e-9 < args.fail_under:
        return 1
    return 0
