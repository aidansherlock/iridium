"""
Sample statistics for a record: is an average far enough from zero to mean something, and how many wins the prices paid
called for. Standard library only. Too little data gives None, never 0.

    t = mean / (sample sd / sqrt(n))

T_BAR is 2.33: the one-sided 1% point of the normal curve. A record under it is not yet told apart from luck.
For how many bets an edge needs, see bets_needed in iridium/engine/reportcard.py.
"""
from __future__ import annotations

import math
from statistics import mean, stdev
from typing import Any, Dict, Optional, Sequence, Tuple

T_BAR = 2.33


def sample_t_stat(values: Sequence[float], threshold: float = T_BAR) -> Optional[Dict[str, Any]]:
    """The t-statistic of the mean against zero. None with fewer than two values; t is None when the values do not vary."""
    n = len(values)
    if n < 2:
        return None
    m, sd = mean(values), stdev(values)
    se = sd / math.sqrt(n)
    t = m / se if se > 0 else None
    return {"n": n, "mean": m, "sd": sd, "se": se, "t": t, "threshold": threshold, "clears": None if t is None else t >= threshold}


def expected_vs_actual_wins(entries: Sequence[Tuple[Optional[float], Optional[int]]]) -> Dict[str, Any]:
    """(price paid as a probability, won 1 or 0) per settled bet. Expected wins are the prices added up: at 25c, one win in four
    is what the price called for. A row missing either value, or with a price outside (0, 1), is left out."""
    rows = [(float(p), int(w)) for p, w in entries if p is not None and w in (0, 1) and 0.0 < p < 1.0]
    if not rows:
        return {"n": 0, "actual_wins": 0, "expected_wins": None, "wins_above_expected": None, "brier": None}
    won, called = sum(w for _, w in rows), sum(p for p, _ in rows)
    return {"n": len(rows), "actual_wins": won, "expected_wins": called, "wins_above_expected": won - called, "brier": sum((w - p) ** 2 for p, w in rows) / len(rows)}
