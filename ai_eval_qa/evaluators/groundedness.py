"""Groundedness checks against reference facts.

Support is a deterministic token overlap, not a model judgement. A fact is
supported when enough of its content words appear in the output. Numeric
contradictions compare amounts and unit phrases such as ``30 days`` with the
numbers stated in the facts. A short negation window flags phrases such as
``not accepted`` when the fact says the opposite.
"""

from __future__ import annotations

import re

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase

_STOP = frozenset(
    """
    a an the and or of to in on for with is are was were be been being this that
    these those it its as at by from into over after before within without you
    your we our they their will can may should please via per than then also
    """.split()
)
_TOKEN = re.compile(r"[a-z0-9]+")
_UNIT = re.compile(
    r"\b(\d+(?:\.\d+)?)(?:\s+[a-z]+){0,2}\s+"
    r"(day|days|hour|hours|minute|minutes|week|weeks|month|months|year|years)\b",
    re.IGNORECASE,
)
_CURRENCY = {
    "GBP": re.compile(r"£\s?(\d+(?:\.\d+)?)|\bGBP\s?(\d+(?:\.\d+)?)", re.IGNORECASE),
    "USD": re.compile(r"\$\s?(\d+(?:\.\d+)?)|\bUSD\s?(\d+(?:\.\d+)?)", re.IGNORECASE),
    "EUR": re.compile(r"€\s?(\d+(?:\.\d+)?)|\bEUR\s?(\d+(?:\.\d+)?)", re.IGNORECASE),
}
_NEGATION = frozenset({"not", "no", "never"})


class GroundednessEvaluator(Evaluator):
    """Compare the output with reference facts and catch numeric clashes."""

    name = "groundedness"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        facts = resolve_facts(case)
        if not facts:
            return []
        checks = [_support_check(facts, response.text, case.assertions.min_support_ratio)]
        if case.assertions.check_numeric_contradictions:
            checks.append(_contradiction_check(facts, response.text))
        checks.append(_negation_check(facts, response.text))
        return checks


def resolve_facts(case: TestCase) -> list[str]:
    """Return explicit facts, plus context sentences when requested."""
    facts = list(case.assertions.facts)
    if case.assertions.use_context_as_facts and case.context.strip():
        parts = re.split(r"(?<=[.!?])\s+", case.context.strip())
        facts.extend(part.strip() for part in parts if part.strip())
    return [fact for fact in facts if fact.strip()]


def support_ratio(fact: str, output: str) -> float:
    """Return the share of fact content tokens that also appear in ``output``."""
    fact_tokens = content_tokens(fact)
    if not fact_tokens:
        return 1.0
    output_tokens = set(content_tokens(output))
    hits = sum(1 for token in fact_tokens if token in output_tokens)
    return hits / len(fact_tokens)


def content_tokens(text: str) -> list[str]:
    """Return stemmed content tokens, preserving first-seen order."""
    normalised = text.lower().replace("cannot", "can not").replace("n't", " not")
    seen: list[str] = []
    for token in _TOKEN.findall(normalised):
        if token in _STOP:
            continue
        if len(token) == 1 and not token.isdigit():
            continue
        stemmed = _stem(token)
        if stemmed not in seen:
            seen.append(stemmed)
    return seen


def _stem(token: str) -> str:
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _support_check(facts: list[str], output: str, minimum: float) -> CheckResult:
    scored = [(fact, support_ratio(fact, output)) for fact in facts]
    weak = [(fact, ratio) for fact, ratio in scored if ratio < minimum]
    if not weak:
        return CheckResult(
            "groundedness.support",
            True,
            f"All {len(facts)} fact(s) meet the support ratio of {minimum:.2f}.",
        )
    detail = "; ".join(f"{ratio:.2f} for {fact!r}" for fact, ratio in weak[:4])
    return CheckResult(
        "groundedness.support",
        False,
        f"{len(weak)} fact(s) are below the support ratio of {minimum:.2f}: {detail}.",
    )


def _contradiction_check(facts: list[str], output: str) -> CheckResult:
    fact_text = "\n".join(facts)
    problems: list[str] = []
    fact_units = _units(fact_text)
    output_units = _units(output)
    for unit, output_values in sorted(output_units.items()):
        fact_values = fact_units.get(unit)
        if not fact_values:
            continue
        unexpected = output_values - fact_values
        if unexpected:
            reference = ", ".join(sorted(fact_values, key=_number_sort))
            found = ", ".join(sorted(unexpected, key=_number_sort))
            problems.append(f"{unit}: reference has {reference}, output has {found}")
    fact_money = _amounts(fact_text)
    output_money = _amounts(output)
    for symbol, output_values in sorted(output_money.items()):
        fact_values = fact_money.get(symbol)
        if not fact_values:
            continue
        unexpected = output_values - fact_values
        if unexpected:
            reference = ", ".join(sorted(fact_values, key=_number_sort))
            found = ", ".join(sorted(unexpected, key=_number_sort))
            problems.append(f"{symbol}: reference has {reference}, output has {found}")
    if problems:
        return CheckResult(
            "groundedness.contradiction",
            False,
            "Numeric contradiction: " + "; ".join(problems) + ".",
        )
    return CheckResult("groundedness.contradiction", True, "No numeric contradictions against the facts.")


def _negation_check(facts: list[str], output: str) -> CheckResult:
    output_tokens = _raw_tokens(output)
    flagged: list[str] = []
    for fact in facts:
        if _NEGATION.intersection(_raw_tokens(fact)):
            continue
        terms = {token for token in content_tokens(fact) if not token.isdigit()}
        for index, token in enumerate(output_tokens):
            if _stem(token) not in terms:
                continue
            window = output_tokens[max(0, index - 2) : index]
            if _NEGATION.intersection(window):
                phrase = " ".join(window + [token])
                if phrase not in flagged:
                    flagged.append(phrase)
    if flagged:
        shown = "; ".join(repr(item) for item in flagged[:6])
        return CheckResult(
            "groundedness.negation",
            False,
            f"Output negates reference wording: {shown}.",
        )
    return CheckResult("groundedness.negation", True, "Output does not negate the reference facts.")


def _raw_tokens(text: str) -> list[str]:
    normalised = text.lower().replace("cannot", "can not").replace("n't", " not")
    return _TOKEN.findall(normalised)


def _units(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for number, unit in _UNIT.findall(text.lower()):
        found.setdefault(unit, set()).add(_normalise_number(number))
    return found


def _amounts(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for symbol, pattern in _CURRENCY.items():
        values = set()
        for match in pattern.finditer(text):
            number = next(group for group in match.groups() if group)
            values.add(_normalise_number(number))
        if values:
            found[symbol] = values
    return found


def _normalise_number(value: str) -> str:
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value


def _number_sort(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0
