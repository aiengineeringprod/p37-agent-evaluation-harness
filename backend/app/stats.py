"""Confidence intervals and percentiles. Pure functions, seeded, so the same inputs give the same numbers.

* Pass rates use the Wilson score interval, which behaves well for small n and extreme rates.
* Mean grader scores use a seeded percentile bootstrap, so the interval is reproducible.
* A baseline difference uses Newcombe's hybrid score interval built from two Wilson intervals.
"""

import math
import random
from collections.abc import Sequence

from .contracts import Interval

Z_95 = 1.959963984540054


def percentile(values: Sequence[float], pct: float) -> float:
    """Nearest-rank percentile. Empty input is 0.0 so an empty run still serialises."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return round(ordered[rank - 1], 2)


def wilson(successes: int, n: int, z: float = Z_95) -> Interval:
    """Wilson score interval for a binomial proportion. n = 0 yields the uninformative 0..1 range."""
    if n == 0:
        return Interval(estimate=0.0, low=0.0, high=1.0, n=0)
    if successes < 0 or successes > n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    low = max(0.0, centre - half)
    high = min(1.0, centre + half)
    return Interval(estimate=round(p, 4), low=round(low, 4), high=round(high, 4), n=n)


def bootstrap_mean(values: Sequence[float], resamples: int, seed: int) -> Interval:
    """Percentile bootstrap of the mean at 95 percent. The seed fixes every resample."""
    n = len(values)
    if n == 0:
        return Interval(estimate=0.0, low=0.0, high=0.0, n=0)
    mean = sum(values) / n
    if n == 1 or len(set(values)) == 1:
        return Interval(estimate=round(mean, 4), low=round(mean, 4), high=round(mean, 4), n=n)
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    low = means[max(0, math.floor(0.025 * resamples))]
    high = means[min(resamples - 1, math.ceil(0.975 * resamples) - 1)]
    return Interval(
        estimate=round(mean, 4), low=round(low, 4), high=round(high, 4), n=n
    )


def newcombe_difference(
    successes: int, n: int, base_successes: int, base_n: int, z: float = Z_95
) -> tuple[float, Interval]:
    """Difference current minus baseline pass rate with Newcombe's hybrid-score interval."""
    current = wilson(successes, n, z)
    base = wilson(base_successes, base_n, z)
    delta = current.estimate - base.estimate
    lower = delta - math.sqrt(
        (current.estimate - current.low) ** 2 + (base.high - base.estimate) ** 2
    )
    upper = delta + math.sqrt(
        (current.high - current.estimate) ** 2 + (base.estimate - base.low) ** 2
    )
    interval = Interval(
        estimate=round(delta, 4),
        low=round(lower, 4),
        high=round(upper, 4),
        n=n + base_n,
    )
    return round(delta, 4), interval
