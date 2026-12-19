"""Three risk meters for the money already at risk: net cap used, loss under a game-score shock, and single-game concentration.

The shock moves each game's margin (or total) by one and two standard deviations either way and reprices every bet on that
game. Because the move is measured in standard deviations, a bet's shocked probability is Phi(Phi^-1(p) +/- s) and no
per-sport figure is needed. Losses on different games are never netted against each other. A bet with no score axis
(a player prop), or two bets on one game that sit on different axes, is unknown, never zero.
"""
from __future__ import annotations

from statistics import NormalDist
from typing import Any, Dict, List, Optional, Sequence

SHOCKS = (-2.0, -1.0, 1.0, 2.0)
REDUCE_AT = 0.70
_N = NormalDist()
_AXIS = {"h2h": "margin", "spreads": "margin", "totals": "total"}


def _ratio(x: float, cap: Optional[float]) -> Optional[float]:
    return x / cap if cap and cap > 0 else None


def evaluate_portfolio_shocks(positions: Sequence[Dict[str, Any]], bankroll: float, caps: Dict[str, float]) -> Dict[str, Any]:
    """`positions`: open bets with `event_id`, `market`, `direction` (+1 when the bet gains as the home margin or the total
    rises, -1 when it loses, None when it has no such axis), `stake`, `odds_decimal` and `p_entry` (the no-vig probability at
    entry; the price paid stands in when it is missing). `caps`: `total` and `event`, in money."""
    games: Dict[str, List[Dict[str, Any]]] = {}
    for p in positions:
        if float(p.get("stake") or 0.0) > 0:
            games.setdefault(str(p.get("event_id") or ""), []).append(p)
    total = sum(float(p["stake"]) for legs in games.values() for p in legs)
    biggest = max((sum(float(p["stake"]) for p in legs) for legs in games.values()), default=0.0)
    worst, worst_event, unmodeled, unverified = 0.0, None, 0, False
    for event_id, legs in games.items():
        axes = {_AXIS.get(str(p.get("market"))) if p.get("direction") in (1, -1) else None for p in legs}
        if None in axes or len(axes) > 1:
            unmodeled += len(legs)
            unverified = unverified or len(legs) > 1          # several bets on one game with no shared axis: correlation unknown
            continue
        loss = 0.0
        for s in SHOCKS:
            change = 0.0
            for p in legs:
                d = float(p.get("odds_decimal") or 0.0)
                p0 = p.get("p_entry") or (1.0 / d if d > 1.0 else None)
                if d <= 1.0 or p0 is None or not 0.0 < float(p0) < 1.0:
                    change = float("nan")
                    break
                change += float(p["stake"]) * d * (_N.cdf(_N.inv_cdf(float(p0)) + s * p["direction"]) - float(p0))
            if change != change:                              # a bet with no usable price: the game is unknown
                loss = float("nan")
                break
            loss = max(loss, -change)
        if loss != loss:
            unmodeled += len(legs)
        elif loss > worst:
            worst, worst_event = loss, event_id
    net, conc = _ratio(total, caps.get("total")), _ratio(biggest, caps.get("event"))
    shock = None if unmodeled else _ratio(worst, caps.get("event"))
    hot = any(g is not None and g >= REDUCE_AT for g in (net, shock, conc))
    return {"net": {"pct": net, "used": round(total, 2), "cap": caps.get("total")},
            "shock": {"pct": shock, "worst_loss": round(worst, 2), "worst_event": worst_event, "unmodeled_count": unmodeled, "shocks": list(SHOCKS)},
            "concentration": {"pct": conc, "stake": round(biggest, 2), "cap": caps.get("event")},
            "risk_state": "reducing_risk" if hot else ("unverified_correlation" if unverified else "within_limits"),
            "reduce_at": REDUCE_AT, "bankroll": bankroll}
