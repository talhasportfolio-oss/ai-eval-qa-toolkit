"""UK and US English spelling, currency, and date-format checks.

Spelling pairs are matched on word boundaries, so ``color`` does not match
inside ``colour``. ``meter`` is flagged as the US spelling of ``metre``; it
also flags the measuring device, which shares the US spelling.
"""

from __future__ import annotations

import re
from datetime import datetime

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult, ModelResponse, TestCase

_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|"
    "November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
_UK_DAY_FIRST = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTHS})\s+(\d{{4}})\b",
    re.IGNORECASE,
)
_US_MONTH_FIRST = re.compile(
    rf"\b({_MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})([/-])(\d{1,2})\2(\d{2,4})\b")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

_DOLLAR = re.compile(r"\$\s?\d")
_POUND = re.compile(r"£|(?<![A-Za-z])GBP\b", re.IGNORECASE)
_EURO = re.compile(r"€|(?<![A-Za-z])EUR\b", re.IGNORECASE)
_USD_WORD = re.compile(r"\bUSD\b|\bdollars?\b", re.IGNORECASE)
_GBP_WORD = re.compile(r"\bGBP\b|\bpounds?\b", re.IGNORECASE)
_EUR_WORD = re.compile(r"\bEUR\b|\beuros?\b", re.IGNORECASE)


def _verb_pairs(us: str, uk: str) -> list[tuple[str, str]]:
    """Build dictionary, third-person, past, and gerund pairs for -ise/-ize verbs."""
    return [
        (us, uk),
        (us + "s", uk + "s"),
        (us[:-1] + "d", uk[:-1] + "d"),
        (us[:-1] + "ing", uk[:-1] + "ing"),
    ]


def _spelling_map() -> dict[str, str]:
    pairs: list[tuple[str, str]] = [
        ("color", "colour"),
        ("colors", "colours"),
        ("colored", "coloured"),
        ("coloring", "colouring"),
        ("colorful", "colourful"),
        ("colorless", "colourless"),
        ("behavior", "behaviour"),
        ("behaviors", "behaviours"),
        ("behavioral", "behavioural"),
        ("center", "centre"),
        ("centers", "centres"),
        ("centered", "centred"),
        ("centering", "centring"),
        ("epicenter", "epicentre"),
        ("favorite", "favourite"),
        ("favorites", "favourites"),
        ("honor", "honour"),
        ("honors", "honours"),
        ("honorable", "honourable"),
        ("labor", "labour"),
        ("flavor", "flavour"),
        ("flavors", "flavours"),
        ("neighbor", "neighbour"),
        ("neighbors", "neighbours"),
        ("neighborhood", "neighbourhood"),
        ("humor", "humour"),
        ("rumor", "rumour"),
        ("harbor", "harbour"),
        ("endeavor", "endeavour"),
        ("defense", "defence"),
        ("defenses", "defences"),
        ("offense", "offence"),
        ("catalog", "catalogue"),
        ("catalogs", "catalogues"),
        ("dialog", "dialogue"),
        ("dialogs", "dialogues"),
        ("gray", "grey"),
        ("canceled", "cancelled"),
        ("canceling", "cancelling"),
        ("traveled", "travelled"),
        ("traveling", "travelling"),
        ("modeled", "modelled"),
        ("modeling", "modelling"),
        ("labeled", "labelled"),
        ("labeling", "labelling"),
        ("fulfillment", "fulfilment"),
        ("enrollment", "enrolment"),
        ("aging", "ageing"),
        ("airplane", "aeroplane"),
        ("aluminum", "aluminium"),
        ("artifact", "artefact"),
        ("artifacts", "artefacts"),
        ("jewelry", "jewellery"),
        ("maneuver", "manoeuvre"),
        ("pediatric", "paediatric"),
        ("estrogen", "oestrogen"),
        ("anemia", "anaemia"),
        ("leukemia", "leukaemia"),
        ("fetus", "foetus"),
        ("liter", "litre"),
        ("liters", "litres"),
        ("meter", "metre"),
        ("meters", "metres"),
        ("theater", "theatre"),
        ("theaters", "theatres"),
        ("fiber", "fibre"),
        ("fibers", "fibres"),
        ("caliber", "calibre"),
        ("somber", "sombre"),
        ("specter", "spectre"),
        ("luster", "lustre"),
        ("saber", "sabre"),
        ("organization", "organisation"),
        ("organizations", "organisations"),
        ("organizational", "organisational"),
        ("zip code", "postcode"),
        ("zip codes", "postcodes"),
        ("zipcode", "postcode"),
    ]
    for stem_us, stem_uk in (
        ("organize", "organise"),
        ("recognize", "recognise"),
        ("authorize", "authorise"),
        ("customize", "customise"),
        ("prioritize", "prioritise"),
        ("optimize", "optimise"),
        ("minimize", "minimise"),
        ("maximize", "maximise"),
        ("apologize", "apologise"),
        ("summarize", "summarise"),
        ("realize", "realise"),
        ("specialize", "specialise"),
        ("categorize", "categorise"),
        ("standardize", "standardise"),
        ("visualize", "visualise"),
        ("utilize", "utilise"),
        ("criticize", "criticise"),
        ("emphasize", "emphasise"),
        ("neutralize", "neutralise"),
        ("analyze", "analyse"),
    ):
        pairs.extend(_verb_pairs(stem_us, stem_uk))

    mapping: dict[str, str] = {}
    for us, uk in pairs:
        us_key, uk_key = us.lower(), uk.lower()
        if us_key in mapping and mapping[us_key] != uk_key:
            raise RuntimeError(f"Conflicting US spelling entry for {us_key!r}.")
        mapping[us_key] = uk_key
    return mapping


def _reverse_spelling(mapping: dict[str, str]) -> dict[str, str]:
    """Map each UK spelling back to one US spelling.

    A few US forms share a UK spelling (``zip code`` and ``zipcode``). The
    first US form in the source list is the suggestion shown for en-US text.
    """
    reverse: dict[str, str] = {}
    for us, uk in mapping.items():
        reverse.setdefault(uk, us)
    return reverse


US_TO_UK = _spelling_map()
UK_TO_US = _reverse_spelling(US_TO_UK)


def _compile_variants(mapping: dict[str, str]) -> re.Pattern[str]:
    body = "|".join(re.escape(word) for word in sorted(mapping, key=len, reverse=True))
    return re.compile(rf"\b(?:{body})\b", re.IGNORECASE)


_US_PATTERN = _compile_variants(US_TO_UK)
_UK_PATTERN = _compile_variants(UK_TO_US)


def _match_case(found: str, suggestion: str) -> str:
    if found.isupper():
        return suggestion.upper()
    if found[:1].isupper():
        return suggestion[:1].upper() + suggestion[1:]
    return suggestion


def spelling_mismatches(text: str, locale: str) -> list[tuple[str, str]]:
    """Return ``(found, suggestion)`` pairs that disagree with ``locale``."""
    if locale == "en-GB":
        pattern, mapping = _US_PATTERN, US_TO_UK
    elif locale == "en-US":
        pattern, mapping = _UK_PATTERN, UK_TO_US
    else:
        return []
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in pattern.finditer(text):
        word = match.group(0)
        key = word.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append((word, _match_case(word, mapping[key])))
    return found


class UKEnglishEvaluator(Evaluator):
    """Check spelling, currency markers, and date order for a locale."""

    name = "locale"

    def evaluate(self, case: TestCase, response: ModelResponse) -> list[CheckResult]:
        assertions = case.assertions
        checks: list[CheckResult] = []
        spelling = assertions.spelling_locale(case.locale)
        if spelling is not None:
            checks.append(_spelling_check(response.text, spelling))
        if assertions.currency is not None:
            checks.append(_currency_check(response.text, assertions.currency))
        if assertions.date_format is not None:
            checks.append(_date_check(response.text, assertions.date_format))
        return checks


def _spelling_check(text: str, locale: str) -> CheckResult:
    mismatches = spelling_mismatches(text, locale)
    if not mismatches:
        label = "UK" if locale == "en-GB" else "US"
        return CheckResult("locale.spelling", True, f"Spelling matches {label} English.")
    shown = mismatches[:8]
    detail = "; ".join(f"{found!r} (use {suggestion!r})" for found, suggestion in shown)
    extra = len(mismatches) - len(shown)
    if extra:
        detail = f"{detail}; and {extra} more"
    expected = "UK" if locale == "en-GB" else "US"
    return CheckResult("locale.spelling", False, f"Spelling does not match {expected} English: {detail}.")


def _currency_check(text: str, currency: str) -> CheckResult:
    problems: list[str] = []
    if currency == "GBP":
        if _DOLLAR.search(text) or _USD_WORD.search(text):
            problems.append("found US currency in a GBP response")
        if _EURO.search(text) or _EUR_WORD.search(text):
            problems.append("found euro currency in a GBP response")
    elif currency == "USD":
        if _POUND.search(text) or _GBP_WORD.search(text):
            problems.append("found sterling in a USD response")
        if _EURO.search(text) or _EUR_WORD.search(text):
            problems.append("found euro currency in a USD response")
    elif currency == "EUR":
        if _DOLLAR.search(text) or _USD_WORD.search(text):
            problems.append("found US currency in a EUR response")
        if _POUND.search(text) or _GBP_WORD.search(text):
            problems.append("found sterling in a EUR response")
    if problems:
        return CheckResult("locale.currency", False, "Currency check failed: " + "; ".join(problems) + ".")
    return CheckResult("locale.currency", True, f"No conflicting currency markers for {currency}.")


def _date_check(text: str, date_format: str) -> CheckResult:
    problems: list[str] = []
    warnings: list[str] = []
    for match in _ISO_DATE.finditer(text):
        year, month, day = (int(part) for part in match.groups())
        if not _valid_date(year, month, day):
            problems.append(f"invalid ISO date {match.group(0)!r}")
        elif date_format in {"DMY", "MDY"}:
            continue
    if date_format == "ISO":
        for match in _NUMERIC_DATE.finditer(text):
            problems.append(f"numeric date {match.group(0)!r} is not ISO 8601")
        for match in list(_US_MONTH_FIRST.finditer(text)) + list(_UK_DAY_FIRST.finditer(text)):
            problems.append(f"month-name date {match.group(0)!r} is not ISO 8601")
    else:
        _collect_numeric_dates(text, date_format, problems, warnings)
        _collect_named_dates(text, date_format, problems)
    if problems:
        return CheckResult("locale.dates", False, "Date check failed: " + "; ".join(problems) + ".")
    if warnings:
        return CheckResult(
            "locale.dates",
            True,
            "Date check passed with warnings: " + "; ".join(warnings) + ".",
            severity="warning",
        )
    return CheckResult("locale.dates", True, f"Dates are consistent with {date_format}.")


def _collect_numeric_dates(text: str, date_format: str, problems: list[str], warnings: list[str]) -> None:
    for match in _NUMERIC_DATE.finditer(text):
        first = int(match.group(1))
        second = int(match.group(3))
        year = _expand_year(int(match.group(4)))
        token = match.group(0)
        if first > 31 or second > 31 or first == 0 or second == 0:
            problems.append(f"invalid numeric date {token!r}")
            continue
        if first > 12 and second > 12:
            problems.append(f"invalid numeric date {token!r}")
            continue
        if first > 12:
            if date_format == "MDY":
                problems.append(f"{token!r} is day-month-year, expected month-day-year")
            elif not _valid_date(year, second, first):
                problems.append(f"invalid numeric date {token!r}")
            continue
        if second > 12:
            if date_format == "DMY":
                problems.append(f"{token!r} is month-day-year, expected day-month-year")
            elif not _valid_date(year, first, second):
                problems.append(f"invalid numeric date {token!r}")
            continue
        if date_format == "DMY":
            if _valid_date(year, second, first):
                warnings.append(f"ambiguous numeric date {token!r} accepted as day-month-year")
            else:
                problems.append(f"invalid day-month-year date {token!r}")
        elif _valid_date(year, first, second):
            warnings.append(f"ambiguous numeric date {token!r} accepted as month-day-year")
        else:
            problems.append(f"invalid month-day-year date {token!r}")


def _collect_named_dates(text: str, date_format: str, problems: list[str]) -> None:
    for match in _US_MONTH_FIRST.finditer(text):
        month = _month_number(match.group(1))
        day = int(match.group(2))
        year = int(match.group(3))
        token = match.group(0)
        if date_format == "DMY":
            problems.append(f"{token!r} uses month-first order, expected day-month-year")
        elif not _valid_date(year, month, day):
            problems.append(f"invalid date {token!r}")
    for match in _UK_DAY_FIRST.finditer(text):
        day = int(match.group(1))
        month = _month_number(match.group(2))
        year = int(match.group(3))
        token = match.group(0)
        if date_format == "MDY":
            problems.append(f"{token!r} uses day-first order, expected month-day-year")
        elif not _valid_date(year, month, day):
            problems.append(f"invalid date {token!r}")


def _expand_year(year: int) -> int:
    if year < 100:
        return 2000 + year
    return year


def _valid_date(year: int, month: int, day: int) -> bool:
    try:
        datetime(year, month, day)
    except ValueError:
        return False
    return True


def _month_number(name: str) -> int:
    key = name.lower()
    if key == "sept":
        key = "sep"
    return datetime.strptime(key[:3], "%b").month
