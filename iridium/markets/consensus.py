"""A gated consensus reference for when Pinnacle is missing or stale.

It is a fallback and is labelled as one. It needs at least three fresh, low-hold books quoting both sides of the same line,
and it returns nothing when they disagree. One or two books are never called a consensus.
"""
from __future__ import annotations

import statistics
from typing import Any, Dict, Optional, Sequence

from ..core import devig

EXTRA_BUFFER = 0.01          # added to the required edge when the reference is a consensus, not Pinnacle


def devigged_consensus_reference(quotes: Sequence[Dict[str, Any]], max_hold: float = 0.055, min_books: int = 3,
                                 max_std: float = 0.025) -> Optional[Dict[str, Any]]:
    """`quotes`: one dict per book for the SAME market, line, period and tie rule, with `book`, `d_side`, `d_other` (decimal
    prices of this side and the other), `status` and `clock_error`. Returns the hold-weighted no-vig probability of this side
    (a lower hold weighs more), or None when fewer than `min_books` qualify or their answers spread wider than `max_std`."""
    valid = []
    for q in quotes:
        try:
            d1, d2 = float(q["d_side"]), float(q["d_other"])
        except (KeyError, TypeError, ValueError):
            continue
        if q.get("status") != "fresh" or q.get("clock_error") or d1 <= 1.0 or d2 <= 1.0:
            continue
        hold = 1.0 / d1 + 1.0 / d2 - 1.0
        if not 0.0 <= hold <= max_hold:
            continue
        valid.append((str(q.get("book")), devig.devig_decimal([d1, d2], "power")[0], 1.0 / max(hold, 0.005)))
    if len(valid) < max(2, min_books):
        return None
    std = statistics.stdev(p for _b, p, _w in valid)
    if std > max_std:
        return None                                   # dispersed quotes: no reference, never an average of a disagreement
    p_fair = sum(p * w for _b, p, w in valid) / sum(w for _b, _p, w in valid)
    return {"p_fair": p_fair, "std_p": std, "n_books": len(valid), "books": [b for b, _p, _w in valid],
            "reference_kind": "sharp_consensus", "extra_sigma_buffer": EXTRA_BUFFER}
