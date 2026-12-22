"""
Portfolio allocation: every stake suggestion is sized against what is ALREADY at risk and what else
is being planned, not against the whole bankroll on its own.

Exposure is kept in three SCOPES that are never added together:
    actual    pending journal bets: money the user has really put at risk
    paper     open paper orders: the simulation's positions; they consume no real capital
    planned   the stakes this board proposes, in board order (what the user would add by acting on it)
Allocation draws only on `actual` (plus any stake the user has explicitly reserved by recording a
pending bet). Scanning, which opens paper orders, therefore never consumes real risk capacity, and a
recorded bet linked to a paper position counts once.

Limits (fractions of bankroll, set in the dashboard): total open risk, per event, per team or
player, per venue. Dependence between bets is not estimated; it is assumed CONSERVATIVELY: every
bet on the same game, and every bet on the same team today, draws on one shared cap, as if the
outcomes moved together. A covariance model can replace that assumption once it has been validated.

For each pick, in board order (eligible first, then tier, then EV):
    approved = min(unconstrained Kelly stake, room left under each limit)
then the pick is RE-QUOTED at the approved size (quantity, average fill price, the venue fee at that
quantity, total debit, net EV), because a smaller order has a different fee and may not buy a whole
number of contracts; the stake shown is the total debit of that order and always fits the budget.
Twenty-five individually capped 3% stakes are not a 3% portfolio risk.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..config import Settings
from ..core import risk_shock
from ..markets import book_class, bridge
from ..models import Pick

DEFAULT_LIMITS = {"max_exposure_pct": 0.15, "max_event_exposure_pct": 0.05, "max_team_exposure_pct": 0.05, "max_venue_exposure_pct": 0.50}
SCOPES = ("actual", "paper", "planned")


def limits_for(settings: Settings) -> Dict[str, float]:
    user = getattr(settings, "user_limits", None) or {}
    return {k: float(user.get(k, v) or v) for k, v in DEFAULT_LIMITS.items()}


def _empty() -> Dict[str, Any]:
    return {"total": 0.0, "by_event": {}, "by_team": {}, "by_venue": {}, "n": 0}


def _tally(out: Dict[str, Any], rows) -> None:
    for r in rows:
        st = float(r["stake"] or 0)
        if st <= 0:
            continue
        out["total"] += st
        out["n"] += 1
        if r["event_id"]:
            out["by_event"][r["event_id"]] = out["by_event"].get(r["event_id"], 0.0) + st
        if r["market"] in ("h2h", "spreads") and r["side"]:
            out["by_team"][r["side"]] = out["by_team"].get(r["side"], 0.0) + st
        if r["venue"]:
            out["by_venue"][r["venue"]] = out["by_venue"].get(r["venue"], 0.0) + st


def open_exposure(store, environment: str) -> Dict[str, Any]:
    """Money at risk right now, by scope. The top-level figures ARE the actual scope (pending journal bets); the paper scope
    rides along under `paper` for display and is never part of the allocation."""
    out: Dict[str, Any] = _empty()
    paper: Dict[str, Any] = _empty()
    try:
        _tally(out, store.query("SELECT event_id, side, venue, stake, market FROM journal WHERE result='PENDING' AND environment=?", (environment,)))
    except Exception as e:
        # a read that failed is not "nothing at risk": the total is unknown, and allocate() sizes nothing until it is read
        out = {**_empty(), "total": None, "n": None, "unknown": True, "error": type(e).__name__}
    try:
        _tally(paper, store.query("SELECT event_id, side, venue, stake, market FROM paper_orders WHERE status='open' AND environment=? AND run_id=?", (environment, environment)))
        paper["total"] = round(float(paper["total"]), 2)
    except Exception:
        paper = {**_empty(), "total": None, "n": None}
    try:                                          # the open positions for the risk meters, read on their own: a failure here leaves the paper scope as read
        out["positions"] = [{"event_id": r["event_id"], "market": r["market"], "stake": r["stake"], "odds_decimal": r["odds_decimal"], "p_entry": r["fair_prob"],
                             "direction": None if r["prop_player"] else {"over": 1, "under": -1}.get(str(r["side"] or "").lower()) if r["market"] == "totals"
                             else (1 if r["side"] and r["side"] == r["home"] else -1 if r["side"] and r["side"] == r["away"] else None)}
                            for r in store.query("SELECT j.event_id, j.market, j.side, j.stake, j.odds_decimal, j.fair_prob, j.prop_player, e.home, e.away FROM journal j "
                                                 "LEFT JOIN events e ON e.id = j.event_id WHERE j.result='PENDING' AND j.environment=?", (environment,))]
    except Exception:
        out["positions"] = None
    out["scope"] = "actual"
    out["paper"] = paper
    return out


def _requote(p: Pick, budget: float, settings: Settings, caps_room_venue: Dict[str, float], min_stake: float = 0.0) -> Optional[Dict[str, Any]]:
    """The order `budget` buys for this pick, at the best venue AT THAT SIZE among the usable venues the user can use.
    Returns None for a pick without a priced venue."""
    if p.best_venue is None or p.fair_prob is None:
        return None
    contract = p.contract or {}
    p_tie = float(contract.get("tie_probability") or 0.0)
    from ..markets.contracts import push_probability
    p_push = push_probability(p.event.sport, p.market, p.point)
    same_line = [v for v in bridge.allowed(p.all_venues, settings) if bridge.usable(v) and not v.not_sized and (v.point is None or p.point is None or abs(float(v.point) - float(p.point)) < 1e-9)
                 and (v.raw_price is None or v.tie_rule == p.best_venue.tie_rule or (p_tie + p_push) == 0)]
    if p.best_venue not in same_line:
        same_line.append(p.best_venue)
    quotes = []
    for v in same_line:
        fits = min(budget, caps_room_venue.get(v.venue, float("inf")))
        if v is not p.best_venue and fits < min(budget, min_stake):
            continue                                        # too full to take the smallest order: moving there would leave no stake at all
        q = bridge.quote_at_size(v, fits, settings, float(p.fair_prob), p_tie, p_push)
        if q.get("ev") is not None and q.get("quantity", 0) > 0:
            quotes.append((q, v))
    if not quotes:
        return bridge.quote_at_size(p.best_venue, budget, settings, float(p.fair_prob), p_tie, p_push)
    quotes.sort(key=lambda qv: -(qv[0]["ev"] or -9))
    q, v = quotes[0]
    if v is not p.best_venue and v.venue != p.best_venue.venue:
        q["venue_changed_from"] = p.best_venue.venue
        p.best_venue = v
    return q


def allocate(picks: List[Pick], settings: Settings, open_: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    lim = limits_for(settings)
    bank = float(settings.bankroll or 0)
    caps = {"total": bank * lim["max_exposure_pct"], "event": bank * lim["max_event_exposure_pct"], "team": bank * lim["max_team_exposure_pct"], "venue": bank * lim["max_venue_exposure_pct"]}
    open_ = open_ or {}
    # unknown is not zero: with the open bets or the user's own limits unread, no pick is sized
    unread = bool(open_.get("unknown") or getattr(settings, "settings_unread", False))
    actual_total = float(open_.get("total") or 0.0)
    used_total = actual_total
    used_event = dict(open_.get("by_event") or {})
    used_team = dict(open_.get("by_team") or {})
    used_venue = dict(open_.get("by_venue") or {})
    planned = 0.0
    binding_counts: Dict[str, int] = {}
    min_stake = float(getattr(settings, "min_stake", 1.0))
    for p in picks:
        if p.maker_plan:
            bridge.apply_inventory(p.maker_plan, float((open_.get("by_event") or {}).get(p.event.id, 0.0)), caps["event"], settings)
        want = float(p.portfolio.get("unconstrained_stake", p.stake) or 0.0)
        p.portfolio["unconstrained_stake"] = want
        seen = None if open_.get("unknown") else round(used_total, 2)      # what is at risk so far; unknown stays unknown
        p.portfolio["exposure_before"] = seen
        if p.eligibility not in ("eligible", "research_only") or want <= 0:
            p.portfolio.update({"approved_stake": 0.0, "binding": None, "exposure_after": seen})
            continue
        if unread:
            p.stake, p.kelly_pct, p.eligibility = 0.0, 0.0, "watch_price"
            p.reason_codes = sorted(set(p.reason_codes + ["exposure_unknown"]))
            p.explanation.insert(-1, "Note: your open bets or your saved limits could not be read, so no stake is sized. Scan again once the database answers.")
            p.portfolio.update({"approved_stake": 0.0, "binding": "exposure_unknown", "exposure_after": None})
            continue
        team = p.side if p.market in ("h2h", "spreads") else None
        venue = p.best_venue.venue if p.best_venue else None
        room = {"total": caps["total"] - used_total, "event": caps["event"] - used_event.get(p.event.id, 0.0),
                "venue": caps["venue"] - used_venue.get(venue, 0.0) if venue else float("inf")}
        if team:
            room["team"] = caps["team"] - used_team.get(team, 0.0)
        tight = min(room, key=lambda k: room[k])
        approved = max(0.0, min(want, room[tight]))
        approved = round(approved, 2)
        binding = tight if approved + 1e-9 < want else None
        quote = None
        if approved >= min_stake:
            # one reconciled quote at the FINAL size: quantity, fee at that quantity, total debit, EV; the venue is re-chosen at this size
            quote = _requote(p, approved, settings, {k: caps["venue"] - v for k, v in used_venue.items()}, min_stake)
            if quote is not None:
                venue = p.best_venue.venue if p.best_venue else venue
                if quote.get("venue_changed_from") and venue:
                    # the stake moved to a better price: it is cut to the room THAT venue has, and the pick's figures describe that venue
                    room["venue"] = caps["venue"] - used_venue.get(venue, 0.0)
                    if quote.get("kind") != "contract":
                        fits = round(max(0.0, min(approved, float(quote["total_debit"]), room["venue"])), 2)
                        if fits + 1e-9 < approved:
                            approved, binding, tight = fits, "venue", "venue"
                        if quote.get("ev") is not None:
                            p.ev, p.edge = float(quote["ev"]), float(quote["edge"])
                if quote.get("kind") == "contract":
                    if quote.get("quantity", 0) <= 0 or not quote.get("fee_known", True):
                        approved = 0.0
                    elif not quote.get("min_qty_ok", True):
                        approved, binding = 0.0, binding or "venue_minimum"
                        p.reason_codes = sorted(set(p.reason_codes + ["below_minimum"]))
                    else:
                        approved = float(quote["total_debit"])      # what the order really costs, fees included, <= the budget
                        if quote.get("ev") is not None:
                            p.ev = float(quote["ev"])
                            p.edge = float(quote["edge"])
                            if quote.get("decimal") and p.best_venue is not None:
                                p.best_venue.decimal = float(quote["decimal"])
                                p.best_venue.raw_price = float(quote["avg_price"])
                                p.best_venue.fee = float(quote["fee"])
                                p.best_venue.fill_qty = float(quote["quantity"])
                        if p.ev <= 0:
                            approved = 0.0
                            p.reason_codes = sorted(set(p.reason_codes + ["nonpositive_net_ev"]))
                    p.portfolio["quantity"] = quote.get("quantity")
        if approved < min_stake:
            approved = 0.0                                              # under the smallest order: nothing is approved, on every field
        p.portfolio.update({"approved_stake": approved, "binding": binding, "quote": quote,
                            "room_left": {k: round(max(0.0, v - approved), 2) for k, v in room.items() if v != float("inf")},      # room is the final venue's
                            "caps": {k: round(v, 2) for k, v in caps.items()}})
        if binding:
            binding_counts[binding] = binding_counts.get(binding, 0) + 1
        if approved < min_stake:
            p.stake, p.kelly_pct = 0.0, 0.0
            if p.eligibility in ("eligible", "research_only"):
                p.eligibility = "watch_price"
            code = "below_minimum" if (quote and quote.get("kind") == "contract" and binding == "venue_minimum") else ("nonpositive_net_ev" if p.ev <= 0 else "exposure_limit")
            if code not in p.reason_codes:
                p.reason_codes = sorted(set(p.reason_codes + [code]))
            if code == "exposure_limit":
                p.explanation.insert(-1, f"Note: no room left under the {tight} exposure limit ({caps[tight]:.0f} of bankroll); the unconstrained Kelly stake was {want:.2f}.")
            p.portfolio["exposure_after"] = round(used_total, 2)
            continue
        if approved + 1e-9 < want:
            p.stake = approved
            p.kelly_pct = approved / bank if bank else 0.0
            if binding:
                p.explanation.insert(-1, f"Note: stake reduced from {want:.2f} to {approved:.2f} by the {tight} exposure limit; the order was re-quoted at that size.")
        else:
            p.stake = approved
        used_total += approved
        planned += approved
        p.portfolio["exposure_after"] = round(used_total, 2)
        used_event[p.event.id] = used_event.get(p.event.id, 0.0) + approved
        if team:
            used_team[team] = used_team.get(team, 0.0) + approved
        if venue:
            used_venue[venue] = used_venue.get(venue, 0.0) + approved
    paper = open_.get("paper") or {}
    return {"bankroll": bank, "limits": lim, "caps": {k: round(v, 2) for k, v in caps.items()},
            "exposure_unknown": unread,
            "open": None if open_.get("unknown") else round(actual_total, 2), "open_positions": None if open_.get("unknown") else int(open_.get("n") or 0), "scope": "actual",
            "scopes": {"actual": {"total": None if open_.get("unknown") else round(actual_total, 2), "n": None if open_.get("unknown") else int(open_.get("n") or 0), "label": "Actual: pending bets in your journal"},
                       "paper": {"total": None if paper.get("total") is None and paper else round(float(paper.get("total") or 0.0), 2), "n": (paper.get("n") if paper else 0), "label": "Paper: open simulated orders; no real capital"},
                       "planned": {"total": round(planned, 2), "label": "Planned: the stakes on this board, in board order"}},
            "planned": round(planned, 2), "remaining": None if unread else round(max(0.0, caps["total"] - used_total), 2),
            "binding_counts": binding_counts,
            # the meters read the open positions: with those unread they are left out, never shown as "within limits"
            "meters": None if unread or open_.get("positions", []) is None else risk_shock.evaluate_portfolio_shocks(open_.get("positions") or [], bank, caps),
            "dependence": "conservative: bets on one game or one team share a single cap"}
