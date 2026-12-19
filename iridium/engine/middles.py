"""Overlapping totals in the last scan: an Over at one book under an Under at another. It reads the prices the scan already
stored (the main line and the better numbers of each side) and asks no one for anything. The math is evaluate_middle in
iridium/core/arbitrage.py. Nothing here is a sure return: both orders have to fill, at these prices, at the same time."""
from __future__ import annotations

from typing import Any, Dict, List

from ..core.arbitrage import evaluate_middle

MAX_ZONE = 0.08        # a window that must land more than 8% of the time to pay for itself is not shown
TOP = 5


def _legs(side: Dict[str, Any]) -> List[Dict[str, Any]]:
    # ponytail: sportsbook totals only. A venue contract (contract_id set) does not carry its period or push rule here, so it is
    # left out, not assumed; spreads need each side's signed line. Add both when the scan stores those fields per quote.
    return [q for q in (side.get("quotes") or []) + (side.get("better_numbers") or [])
            if q.get("point") is not None and (q.get("decimal") or 0) > 1 and q.get("status") == "fresh" and not q.get("contract_id")]


def for_markets(markets: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The overlapping totals of one game, cheapest window first. An empty list when there is none."""
    sides = (markets.get("totals") or {}).get("sides") or {}
    found: List[Dict[str, Any]] = []
    for o in _legs(sides.get("Over") or {}):
        for u in _legs(sides.get("Under") or {}):
            if o["book"] == u["book"]:
                continue
            m = evaluate_middle(o["decimal"], o["point"], u["decimal"], u["point"], tie_rule_a="push", tie_rule_b="push")   # a sportsbook refunds a total that lands on the line
            if m and m["breakeven_zone_prob"] <= MAX_ZONE:
                leg = lambda q: {k: q.get(k) for k in ("book", "name", "decimal", "american", "point", "age_min")}
                found.append({**m, "over": leg(o), "under": leg(u)})
    return sorted(found, key=lambda m: m["breakeven_zone_prob"])[:TOP]
