"""5. Depth view for Kalshi and Polymarket.

For a contract whose order book was read, the size on offer at each price near the ask, and the level at which net
expected value after fees turns negative. Every figure comes from the pricing functions the board itself uses (the
venue's own fee, rounded the venue's way; the cash-flow EV with the contract's tie rule), applied to the asks as stored
with the scan. Nothing is fetched and nothing is estimated: a price that was only displayed (no book read) has no depth,
and says so; an unknown fee gives no EV, never an assumed zero.

Two EV figures per level, because they answer different questions:
  ev       the contracts AT this price, taken alone (their own fee): is this level worth buying?
  ev_fill  everything from the best ask DOWN TO this price as one order: what the whole order is worth.
"""
from typing import Any, Dict, List, Optional

LEVELS = 8


def _ev(p_win: float, cost: float, p_void: float, tie_pay: Optional[float]) -> float:
    from ..core import ev as ev_mod
    return ev_mod.contract_cashflow_ev(p_win, cost, p_void, cost if tie_pay is None else tie_pay)


def ladder(pick: Dict[str, Any], v: Dict[str, Any], settings: Any, levels: int = LEVELS) -> Dict[str, Any]:
    """The asks of one venue quote `v` (a dict from the pick's all_venues) priced level by level."""
    from ..markets.bridge import contract_fee
    from ..markets.contracts import TIE_PAYOUT, fill_cost, push_probability
    venue = str(v.get("venue") or "")
    out: Dict[str, Any] = {"venue": venue, "name": v.get("name") or venue, "verification": v.get("verification"), "captured_ts": v.get("captured_ts"),
                           "quote_status": v.get("quote_status"), "tie_rule": v.get("tie_rule"), "levels": [], "turn": None}
    asks = sorted(((float(a[0]), float(a[1])) for a in (v.get("depth") or []) if len(a) >= 2 and float(a[1]) > 0 and 0 < float(a[0]) < 1), key=lambda a: a[0])
    if not asks:
        out["why_empty"] = ("This is a displayed price, not a book that was read, so the size behind it is unknown." if v.get("verification") != "book_read"
                            else "The book was read and had no asks on this side.")
        return out
    fair = float(pick["fair_prob"])
    p_tie = float((pick.get("contract") or {}).get("tie_probability") or 0.0)
    p_push = push_probability(pick["event"]["sport"], pick["market"], pick.get("point"))
    p_void = min(1.0, p_tie + p_push)
    p_win = fair * (1.0 - p_void)
    tie_pay = TIE_PAYOUT.get(v.get("tie_rule") or "loss")
    rate = v.get("fee_rate")
    out["total_levels"], out["total_size"] = len(asks), sum(q for _p, q in asks)
    cum, fee_known = 0.0, True
    for price, size in asks[:levels]:
        cum += size
        fee = contract_fee(venue, price, settings, size, rate)
        fl = fill_cost(asks, cum)
        fee_fill = contract_fee(venue, fl.avg_price, settings, cum, rate) if fl else None
        row: Dict[str, Any] = {"price": round(price, 4), "size": size, "cum_size": cum, "ev": None, "ev_fill": None, "cost": None, "debit_fill": None}
        if fee is None or fee_fill is None or fl is None:
            fee_known = False
        else:
            cost = price + fee / size
            cost_fill = (cum * fl.avg_price + fee_fill) / cum
            row.update(cost=round(cost, 4), ev=round(_ev(p_win, cost, p_void, tie_pay), 6), ev_fill=round(_ev(p_win, cost_fill, p_void, tie_pay), 6), debit_fill=round(cum * fl.avg_price + fee_fill, 2))
        out["levels"].append(row)
    out["fee_known"] = fee_known
    if fee_known:
        out["turn"] = next((i for i, r in enumerate(out["levels"]) if r["ev"] <= 0), None)      # the first level that is not worth buying by itself
        good = out["levels"][:out["turn"]] if out["turn"] is not None else out["levels"]
        out["positive_size"] = good[-1]["cum_size"] if good else 0.0
        out["positive_debit"] = good[-1]["debit_fill"] if good else 0.0
        out["more_below"] = out["turn"] is None and len(asks) > levels     # every level shown is positive and the book goes on
    return out


def view(last: Dict[str, Any], settings: Any, selection_key: str) -> Dict[str, Any]:
    pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == selection_key), None)
    if pick is None:
        raise KeyError(selection_key)
    venues: List[Dict[str, Any]] = [ladder(pick, v, settings) for v in (pick.get("all_venues") or []) if v.get("raw_price") is not None]
    return {"selection_key": selection_key, "fair_prob": pick.get("fair_prob"), "venues": venues,
            "note": "Sizes and prices are the asks as read at the scan. The fee is the venue's own, at that size. A level's EV is for the contracts at that price alone; the fill EV is for everything down to it as one order."}


def register(app: Any) -> None:
    from ..dashboard.server import HTTPError

    @app.route("GET", "/api/depth")
    def depth(params, q, body):
        """Size at each price near the ask for the prediction-market venues of one selection, and where net EV turns negative."""
        from ..engine.scan import apply_user_settings
        try:
            return view(app.need_last(), apply_user_settings(app.settings, app.store), str(q.get("selection_key") or ""))
        except KeyError:
            raise HTTPError(404, "That selection is not on the current board.")
