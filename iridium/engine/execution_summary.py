"""
One count of a set of fills, read by both trade-history views: the Fill detail (engine/autopsy.py) and the Report card
(engine/reportcard.py). Each view used to add up its own fees and its own matches, and the two could disagree on one file.

  fees()                        fees paid, and the most the same fills would have cost resting. One definition.
  compute_execution_summary()   the shared figures: fills, bets, fees, and how many entries each closing price could grade.

Nothing is filled in. A fill with no fee is counted in fee_unknown_fills and left out of the dollars; a fill whose role is not
known is never priced as if it had crossed.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core import ev as ev_mod
from ..markets import fees as fee_mod
from ..models import parse_iso

Fill = Dict[str, Any]          # one row in the trade history's shape (engine/tradehistory.FILL_COLS)


def _when(v: Optional[str]) -> Optional[datetime]:
    """The same reading of a stored time as reportcard._when."""
    if not v:
        return None
    t = parse_iso(v)
    return t if t.tzinfo else None


def fees(fills: List[Fill]) -> Dict[str, Any]:
    """Fees paid, and the most the same fills would have cost resting: Kalshi charges makers on some markets only, so its figure
    is the upper one. A fill that rested, or whose role is unknown, keeps the fee it paid: no saving is claimed for it."""
    rest = 0.0
    for f in fills:
        if f["fee"] is None:
            continue
        if None in (f["price"], f["contracts"]):             # the fee is known but not what it was charged on: no saving is claimed
            rest += f["fee"]
            continue
        combo, p, n = f["market_type"] == "parlay", f["price"], f["contracts"]
        if f["role"] != "taker":
            cost = f["fee"]
        elif f["venue"] == "kalshi":
            cost = fee_mod.SCHEDULES["kalshi"]["combo_maker"] * n * p * (1 - p) if combo else ev_mod.kalshi_maker_fee(p, n, multiplier=1.0)
        else:
            cost = fee_mod.polymarket_us_fee(p, n, combo=combo, maker=True, when=_when(f["ts"])) or 0.0
        rest += min(cost, f["fee"])
    paid = sum(f["fee"] for f in fills if f["fee"] is not None)
    count = lambda r: sum(1 for f in fills if f["role"] == r)
    return {"paid": paid, "unknown": sum(1 for f in fills if f["fee"] is None), "taker_fills": count("taker"), "maker_fills": count("maker"), "as_maker": rest, "saved": paid - rest,
            "read_on": fee_mod.SCHEDULES["kalshi"]["read_on"]}


def compute_execution_summary(fills: List[Fill], positions: List[Dict[str, Any]], closing: Dict[str, Any]) -> Dict[str, Any]:
    """The figures both views show. `positions` and `closing` are reportcard.positions() and reportcard.closing() of these fills."""
    fee = fees(fills)
    # an entry is a fill that opened a bet (a buy of the other side closes one). Where a market's fills cannot be read as bets
    # (a part is missing), its buys are counted, so nothing drops out of the total.
    unread = {p["market_id"] for p in positions if not p["opens"]}
    entries = sum(len(p["opens"]) for p in positions) + sum(1 for f in fills if f["market_id"] in unread and f["action"] == "buy")
    takers = [f for f in fills if f["role"] == "taker"]
    late = sum(1 for p in positions if p.get("start") is not None for o in p["opens"] if (_when(o[0]) or p["start"]) >= p["start"])
    known = [f for f in fills if f["fee"] is not None]
    pinnacle, venue = closing["pinnacle"]["fills"], closing["venue"]["fills"]
    return {"fills_total": len(fills), "entry_fills": entries, "bets_total": len(positions), "combo_fills": sum(1 for f in fills if f["market_type"] == "parlay"),
            "total_fees": (round(fee["paid"], 2) if known else None), "fee_unknown_fills": fee["unknown"],
            "taker_fees": (None if takers and all(f["fee"] is None for f in takers) else round(sum(f["fee"] for f in takers if f["fee"] is not None), 2)),
            "taker_fills": fee["taker_fills"], "maker_fills": fee["maker_fills"], "role_unknown_fills": len(fills) - fee["taker_fills"] - fee["maker_fills"],
            "counterfactual_maker_fee_savings": (round(fee["saved"], 2) if known else None),
            "pregame_pinnacle_matched_fills": pinnacle, "venue_mid_matched_fills": venue, "post_start_fills": late, "unmatched_fills": entries - pinnacle,
            "note": "An entry is a fill that opened a bet. An entry is matched when it came before the start and a closing price is on record for its market: Pinnacle's no-vig price "
                    "recorded by Iridium, or the venue's own midpoint (a same-venue diagnostic, not an independent check). The saving prices the same filled contracts "
                    "at resting maker fees; it assumes identical fills, and a resting order may not fill."}
