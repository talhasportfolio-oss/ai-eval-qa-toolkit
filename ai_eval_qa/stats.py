"""Small numeric helpers shared by the report and the baseline gate.

Percentiles use the linear position between sorted samples. With one sample,
p50 and p95 are that sample. With a handful of cases, p95 sits close to the
slowest one, which is what you want a gate to notice.
"""

from __future__ import annotations

import math


def percentile(values: list[float], pct: float) -> float:
    """Return the ``pct`` percentile of ``values`` (0-100)."""
    if not values:
        return 0.0
    if pct <= 0:
        return float(min(values))
    if pct >= 100:
        return float(max(values))
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * (pct / 100.0)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight
