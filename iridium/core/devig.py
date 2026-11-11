"""
Devig: remove the bookmaker's margin to recover *fair* probabilities.

Why it matters
--------------
If Pinnacle posts Yankees -150 / Red Sox +135, the implied probabilities are
60.0% and 42.6%. They add to 102.6%. That extra 2.6% is the "vig" (the book's
margin). The true chances must add to 100%, so we have to decide how to shave
the extra 2.6% off. Different methods shave it differently, and for big
favorites/underdogs the difference is real money.

Methods
-------
multiplicative : divide every probability by the total. Simple, most common.
additive       : subtract an equal slice from every outcome.
power          : raise every probability to the same power k so they sum to 1.
                 Shaves more off longshots (which books over-price).
shin           : Shin (1993) models a share of bettors as "insiders"; solves
                 for that share. Also shaves longshots. Widely used by pros.
worst_case     : for each outcome, take the LOWEST fair probability across all
                 methods. Conservative: if a bet still looks good under the
                 harshest devig, it's a real edge.
consensus      : the average of all methods. A balanced default.

Everything returns a list of probabilities in the same order as the input,
summing to 1.0 (except worst_case, which is deliberately pessimistic).
"""
from __future__ import annotations

from typing import Iterable, List, Sequence

METHODS = ("multiplicative", "additive", "power", "shin", "worst_case", "consensus")


def _validate(implied: Sequence[float]) -> List[float]:
    p = [float(x) for x in implied]
    if len(p) < 2:
        raise ValueError("Need at least two outcomes to devig")
    if any(x <= 0.0 or x >= 1.0 for x in p):
        raise ValueError("Implied probabilities must be within (0, 1)")
    return p


def overround(implied: Sequence[float]) -> float:
    """Total implied probability minus 1. Also called the 'hold' or 'vig'."""
    return sum(_validate(implied)) - 1.0


def multiplicative(implied: Sequence[float]) -> List[float]:
    p = _validate(implied)
    s = sum(p)
    return [x / s for x in p]


def additive(implied: Sequence[float]) -> List[float]:
    p = _validate(implied)
    slice_ = (sum(p) - 1.0) / len(p)
    out = [x - slice_ for x in p]
    if any(x <= 0 for x in out):  # additive can go negative on extreme longshots
        return multiplicative(p)
    return out


def power(implied: Sequence[float], tol: float = 1e-10) -> List[float]:
    """Find k so that sum(p_i ** k) == 1 (k > 1 when there is vig). Bisection."""
    p = _validate(implied)
    lo, hi = 0.5, 5.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        s = sum(x ** mid for x in p)
        if abs(s - 1.0) < tol:
            break
        if s > 1.0:
            lo = mid
        else:
            hi = mid
    k = (lo + hi) / 2.0
    out = [x ** k for x in p]
    s = sum(out)
    return [x / s for x in out]


def shin(implied: Sequence[float], tol: float = 1e-10) -> List[float]:
    """
    Shin's method. Solve for z (the 'insider' share) such that the fair
    probabilities  p_i = (sqrt(z^2 + 4(1-z) q_i^2 / s) - z) / (2(1-z))
    sum to one, where q_i are the raw implied probabilities and s their sum.
    """
    p = _validate(implied)
    s = sum(p)
    if s <= 1.0:
        return multiplicative(p)

    def fair(z: float) -> List[float]:
        return [((z * z + 4.0 * (1.0 - z) * (q * q) / s) ** 0.5 - z) / (2.0 * (1.0 - z)) for q in p]

    lo, hi = 0.0, 0.5
    for _ in range(200):
        mid = (lo + hi) / 2.0
        total = sum(fair(mid))
        if abs(total - 1.0) < tol:
            break
        if total > 1.0:
            lo = mid
        else:
            hi = mid
    out = fair((lo + hi) / 2.0)
    t = sum(out)
    return [x / t for x in out]


def worst_case(implied: Sequence[float]) -> List[float]:
    """Per outcome, the minimum fair probability across the four base methods."""
    p = _validate(implied)
    cols = list(zip(multiplicative(p), additive(p), power(p), shin(p)))
    return [min(c) for c in cols]


def consensus(implied: Sequence[float]) -> List[float]:
    p = _validate(implied)
    cols = list(zip(multiplicative(p), additive(p), power(p), shin(p)))
    out = [sum(c) / 4.0 for c in cols]
    s = sum(out)
    return [x / s for x in out]


def devig(implied: Sequence[float], method: str = "power") -> List[float]:
    """Dispatch by name. Default is 'power': the pro-standard for 2-way markets."""
    m = method.lower()
    if m not in METHODS:
        raise ValueError(f"Unknown devig method '{method}'. Choose from {METHODS}")
    return globals()[m](implied)


def devig_decimal(decimals: Iterable[float], method: str = "power") -> List[float]:
    """Convenience: from decimal odds straight to fair probabilities."""
    return devig([1.0 / float(d) for d in decimals], method)


def all_methods(implied: Sequence[float]) -> dict:
    """Every method side by side: handy for the 'Why?' explanations."""
    return {m: devig(implied, m) for m in METHODS}
