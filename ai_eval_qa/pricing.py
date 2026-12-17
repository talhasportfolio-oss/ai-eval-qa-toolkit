"""Rough GBP and USD cost for one run.

The figures are list prices times token counts. They are a budget hint for
the comparison matrix, not a bill. Cache reads, batch discounts, long-context
surcharges, and tax are ignored. The GBP figure uses a fixed planning rate so
two machines print the same number.

Rates below were taken from the provider pages in December 2026, standard
tier, per 1M tokens (input, output):

- ``gpt-4o-mini``: $0.15 / $0.60
- Claude Haiku 4.5: $1 / $5
- Claude Haiku 5.5, prompts up to 100k tokens: $0.10 / $0.50
- Claude Sonnet 4, 4.5, and 4.6: $3 / $15
- Claude Sonnet 5 and 5.5: $2 / $10
- Claude Opus 4.5 through 4.8: $5 / $25

``claude-3-5-haiku`` is the Anthropic adapter's default model id. It is priced
at the $0.80 / $4.00 list rate that model shipped with. It is not on the
current flagship table. Anything else uses the ``gpt-4o-mini`` rate and the
report says the rate is a fallback, so a missing row is obvious.
"""

from __future__ import annotations

from dataclasses import dataclass

from ai_eval_qa.runner import RunReport

# Chosen so the printed pounds figure does not move between runs. Not a quote.
GBP_PER_USD = 0.79

_FALLBACK = (0.15, 0.60)

# Longest prefix wins, so ``claude-sonnet-5-5`` is not priced as ``claude-sonnet-5``
# by accident if those rates ever diverge. Today several of them share a rate.
_PREFIXES: tuple[tuple[str, float, float], ...] = tuple(
    sorted(
        (
            ("gpt-4o-mini", 0.15, 0.60),
            ("claude-3-5-haiku", 0.80, 4.00),
            ("claude-haiku-4-5", 1.00, 5.00),
            ("claude-haiku-5-5", 0.10, 0.50),
            ("claude-sonnet-4-6", 3.00, 15.00),
            ("claude-sonnet-4-5", 3.00, 15.00),
            ("claude-sonnet-4", 3.00, 15.00),
            ("claude-sonnet-5-5", 2.00, 10.00),
            ("claude-sonnet-5", 2.00, 10.00),
            ("claude-opus-4-8", 5.00, 25.00),
            ("claude-opus-4-7", 5.00, 25.00),
            ("claude-opus-4-6", 5.00, 25.00),
            ("claude-opus-4-5", 5.00, 25.00),
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)


@dataclass(frozen=True, slots=True)
class CostEstimate:
    """Token totals and the estimated price of one run."""

    prompt_tokens: int
    completion_tokens: int
    usd: float
    gbp: float
    rate: str

    def as_dict(self) -> dict[str, float | int | str]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "usd": round(self.usd, 6),
            "gbp": round(self.gbp, 6),
            "rate": self.rate,
        }


def rates_for(model: str) -> tuple[float, float, bool]:
    """Return ``(input, output, used_fallback)`` USD per token, not per million."""
    key = model.strip().lower()
    for prefix, input_per_million, output_per_million in _PREFIXES:
        if key == prefix or key.startswith(prefix + "-"):
            return input_per_million / 1_000_000, output_per_million / 1_000_000, False
    return _FALLBACK[0] / 1_000_000, _FALLBACK[1] / 1_000_000, True


def estimate_run_cost(report: RunReport) -> CostEstimate:
    """Price ``report`` from its case token counts."""
    prompt_tokens = sum(case.prompt_tokens for case in report.cases)
    completion_tokens = sum(case.completion_tokens for case in report.cases)
    if report.adapter == "mock":
        return CostEstimate(prompt_tokens, completion_tokens, 0.0, 0.0, "mock")
    usd = 0.0
    fallback = False
    for case in report.cases:
        input_rate, output_rate, used_fallback = rates_for(case.model or report.model)
        fallback = fallback or used_fallback
        usd += case.prompt_tokens * input_rate
        usd += case.completion_tokens * output_rate
    rate = "fallback" if fallback else "table"
    return CostEstimate(prompt_tokens, completion_tokens, usd, usd * GBP_PER_USD, rate)


def format_cost(estimate: CostEstimate, *, note_fallback: bool = False) -> str:
    """Return ``£0.0000 ($0.0000)`` and, when asked, a fallback note."""
    text = f"£{estimate.gbp:.4f} (${estimate.usd:.4f})"
    if note_fallback and estimate.rate == "fallback":
        text += " (fallback rate, model not in the price table)"
    return text
