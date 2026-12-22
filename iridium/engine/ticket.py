"""The bet ticket: is this exact contract still worth taking, at what price, and for how much.

build()       one contract at one venue, from a stored scan, read at `now`: the fill for the size, the fee, the edge after both, the
              break-even price, the best resting price, the score and the suggested stake. It asks no one for anything.
save()        the first ticket of every contract a scan found worth taking, whether or not a bet follows. Rows are sealed.
scoreboard()  those tickets graded against Pinnacle's close, per score band, and posted bids beside taken prices.
parlay()      the legs multiplied, beside the quote.

Iridium never places an order. A ticket that cannot be worked out says why and suggests nothing.

The stake is fractional Kelly on the edge after costs, times (1 - uncertainty / edge), under the cap for one bet and the room
left under the exposure limits. Uncertainty is the gap between the power and Shin no-vig methods plus AGE_POINTS x the
reference's age as a share of its limit."""
from __future__ import annotations

import json
import os
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..config import Settings
from ..core import devig, kelly
from ..core.ev import kalshi_maker_fee
from ..core.odds import american_to_decimal, decimal_to_american
from ..markets import book_name, bridge, settlement
from ..markets.contracts import TIE_PAYOUT, push_probability
from ..models import VenuePrice, utcnow
from .board import project_status
from .propgrade import eastern_offset
from .reportcard import spread

# ponytail: AGE_POINTS and the six limits below are stated choices, not fitted ones; the band table is what will test them
AGE_POINTS = 0.005                     # half a point of doubt by the time the reference reaches its age limit
MOVE_POINTS, STEP_POINTS = 0.01, 0.005  # a move that counts over the window, and a step that counts as "moving"
MOVE_MINUTES, START_MINUTES = 60, 360
BANDS = ((5, "5 to 6"), (3, "3 to 4"), (0, "0 to 2"))
PROVEN_AT = 200
RECHECK_POINTS = 0.10                  # an edge this wide is more often a stale price, a lineup change or another rule than a gift
REASONS = {
    "event_started": "the game has started", "reference_stale": "the Pinnacle price is stale", "reference_expired": "the Pinnacle price is far too old",
    "reference_unknown": "the age of the Pinnacle price is unknown", "no_pinnacle_reference": "there is no Pinnacle price for this line", "quote_not_current": "the venue's price is not current",
    "book_not_read": "the venue's order book was not read", "insufficient_depth": "the order book is too thin for this size", "fee_unknown": "the venue's fee is unknown",
    "settlement_unknown": "the venue's tie rule is unknown", "uncertainty_unknown": "Pinnacle's other side is missing, so the reference cannot be checked",
    "settlement_basis": "this venue settles the bet on a different period of play than the reference, or its rule has not been read",
    "settlement_suspect": "several venues of this kind price this side far above the reference, which usually means a different settlement rule",
    "exposure_unknown": "your open bets or your saved limits could not be read",
    "no_price": "no venue quotes this contract", "nonpositive_net_ev": "the price is past the break-even", "inside_uncertainty": "the edge is smaller than the doubt in the reference",
}


def governed(p: float, cost: float, uncertainty: float, fraction: float, cap: float) -> float:
    """The share of bankroll to stake on a $1 payout bought at `cost` all-in. Zero when the edge is not larger than its doubt."""
    edge = p - cost
    if edge <= uncertainty + 1e-9 or not 0.0 < cost < 1.0 or not 0.0 < p < 1.0:
        return 0.0
    return min(cap, kelly.kelly_fraction_contract(p, cost) * fraction * (1.0 - uncertainty / edge))


def _day_start(now: datetime) -> datetime:
    off = eastern_offset(now)
    return datetime.combine((now + off - timedelta(hours=6)).date(), time(6), timezone.utc) - off


def balance(store: Any, settings: Settings, environment: str) -> Dict[str, Any]:
    """Where the bankroll stands now: the stated figure plus every bet settled since it was stated (all of them when it was never
    restated, and on the sample desk). The one figure a screen shows as the current balance; a restated bankroll already holds
    the results before it, so they are not added a second time."""
    from ..journal import Journal
    user = Journal(store).settings()
    if environment != "demo" and not (user.get("setup_done") or os.getenv("BANKROLL")):
        return {"amount": None, "stated": None, "settled_since": 0.0, "restated": False}      # never stated: unknown, not the default figure
    stated = float(settings.bankroll if environment == "demo" or not user.get("setup_done") else user["bankroll"])
    since = None if environment == "demo" else store.meta_get("bankroll_set_at")
    moved = _moved(store, environment, since, None)
    return {"amount": round(stated + moved, 2), "stated": stated, "settled_since": round(moved, 2), "restated": bool(since)}


def _moved(store: Any, environment: str, since: Optional[str], before: Optional[datetime]) -> float:
    """What settled bets added to the bankroll from `since` (when it was stated; None = from the start) up to `before`: the amount
    of every bet first settled in that window, plus any later correction to a bet settled earlier (a row keeps its first
    settle time, so the correction is found in the audit log by its own date)."""
    at = lambda v: (lambda t: t if t.tzinfo else t.replace(tzinfo=timezone.utc))(datetime.fromisoformat(str(v).replace("Z", "+00:00")))
    inside = lambda v: (not since or at(v) >= at(since)) and (before is None or at(v) < before)
    rows = store.query("SELECT profit, settled_at FROM journal WHERE environment=? AND profit IS NOT NULL AND settled_at IS NOT NULL AND COALESCE(entry_kind,'bet')='bet'", (environment,))
    moved = sum(float(r["profit"]) for r in rows if inside(r["settled_at"]))
    if since:
        fixes = store.query("SELECT c.at, c.old_value, c.new_value, j.settled_at FROM journal_corrections c JOIN journal j ON j.id=c.journal_id "
                            "WHERE c.field='profit' AND j.environment=? AND j.settled_at IS NOT NULL AND COALESCE(j.entry_kind,'bet')='bet'", (environment,))
        num = lambda v: float(v) if v not in (None, "", "None") else 0.0
        moved += sum(num(f["new_value"]) - num(f["old_value"]) for f in fixes if at(f["settled_at"]) < at(since) and inside(f["at"]))
    return moved


def day_bankroll(store: Any, settings: Settings, environment: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The stated bankroll plus bets settled since it was stated and before this betting day began (6 AM Eastern), so a result
    today cannot raise the next stake today. None when no bankroll was ever stated; the sample desk uses the sample figure."""
    from ..journal import Journal
    now = now or utcnow()
    if environment == "demo":
        return {"amount": float(settings.bankroll), "source": "sample"}
    if not (Journal(store).settings().get("setup_done") or os.getenv("BANKROLL")):
        return {"amount": None, "source": "not set"}
    user = Journal(store).settings()
    stated = float(user["bankroll"] if user.get("setup_done") else settings.bankroll)
    since = store.meta_get("bankroll_set_at")
    moved = _moved(store, environment, since, _day_start(now)) if since else 0.0
    total = round(stated + moved, 2)
    return {"amount": total if total > 0 else None, "source": "stated", "stated": stated, "settled_since": round(moved, 2)}


# ------------------------------------------------------------------ the parts
def _find(last: Dict[str, Any], key: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == key), None)
    if pick is None:
        raise KeyError(key)
    event = next((e for e in last.get("events") or [] if e["event"]["id"] == pick["event"]["id"]), {})
    return pick, ((event.get("markets") or {}).get(pick["market"]) or {}).get("sides") or {}


def _methods(pick: Dict[str, Any], sides: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """This side's no-vig probability by power and by Shin. None when Pinnacle's market is not complete at this exact line."""
    pins = {name: s.get("pinnacle") for name, s in sides.items()}
    mine = pins.get(pick["side"])
    if len(pins) < 2 or not mine or any(not q or not q.get("decimal") or q["decimal"] <= 1 for q in pins.values()):
        return None
    if pick.get("point") is not None and mine.get("point") is not None and abs(float(mine["point"]) - float(pick["point"])) > 1e-9:
        return None
    i, implied = list(pins).index(pick["side"]), [1.0 / q["decimal"] for q in pins.values()]
    out = {name: devig.devig(implied, m)[i] for name, m in (("power", "power"), ("shin", "shin"), ("proportional", "multiplicative"))}
    return out if min(abs(v - float(pick["fair_prob"])) for v in out.values()) < 0.005 else None


def _second_source(sides: Dict[str, Any], side: str, point: Optional[float], cost: Optional[float]) -> Optional[bool]:
    """Does a second sharp-leaning book, with its own margin removed, also rate this side above the cost? None without one."""
    by_book: Dict[str, Dict[str, float]] = {}
    for name, s in sides.items():
        for q in s.get("quotes") or []:
            if q.get("class") == "semi_sharp" and (q.get("decimal") or 0) > 1 and (point is None or q.get("point") is None or abs(abs(float(q["point"])) - abs(float(point))) < 1e-9):
                by_book.setdefault(q["book"], {})[name] = 1.0 / q["decimal"]
    full = [b for b in by_book.values() if len(b) == len(sides) and len(b) > 1]
    if not full or cost is None:
        return None
    return any(devig.power(list(b.values()))[list(b).index(side)] > cost for b in full)


def _since_move(pick: Dict[str, Any], now: datetime) -> Tuple[Optional[float], Optional[float]]:
    """(size of Pinnacle's move toward this side, minutes since its last real step)."""
    for s in pick.get("signals") or []:
        ev = s.get("evidence") or {}
        if s.get("family") == "pinnacle" and "net_prob_move" in ev:
            path = [(datetime.fromisoformat(x["ts"]), x["fair"]) for x in (ev.get("story") or {}).get("path") or [] if x.get("ts") and x.get("fair") is not None]
            steps = [t for (_, a), (t, b) in zip(path, path[1:]) if b - a >= STEP_POINTS]
            return ev["net_prob_move"], ((now - steps[-1]).total_seconds() / 60.0 if steps else None)
    return None, None


def _cents(x: float) -> str:
    return f"{round(100 * x, 1):g}¢"


def _american(x: float) -> str:
    return f"{x:+.0f}"


def _break_even(v: VenuePrice, p: float, qty: float, fill: Optional[float], settings: Settings) -> Dict[str, Any]:
    if v.raw_price is None:
        want = decimal_to_american(1.0 / p)
        while american_to_decimal(want) < 1.0 / p:
            want += 1
        return {"price": want, "text": f"Worth taking at {_american(want)} or better; now {_american(decimal_to_american(v.decimal))}"}
    n = max(1.0, qty)
    fees = {c: bridge.contract_fee(v.venue, c / 100.0, settings, n, v.fee_rate) for c in range(99, 0, -1)}
    if None in fees.values():
        return {"price": None, "text": "Break-even unknown, because the venue's fee is unknown"}
    best = next((c / 100.0 for c, fee in fees.items() if c / 100.0 + fee / n < p), None)
    if best is None:
        return {"price": None, "text": "Not worth taking at any price"}
    return {"price": best, "text": f"Worth taking at {_cents(best)} or better" + (f"; now {_cents(fill)}" if fill else "")}


def _score(edge: Optional[float], doubt: Optional[float], move: Optional[float], since: Optional[float], mts: Optional[float], depth: Optional[bool], second: Optional[bool]) -> Dict[str, Any]:
    checks = [("edge", "Edge After Costs Above The Doubt", None if edge is None or doubt is None else edge > doubt),
              ("move", "Pinnacle Moved A Point Or More", None if move is None else move >= MOVE_POINTS),
              ("recent", "Moved In The Last Hour", None if since is None else since <= MOVE_MINUTES),
              ("start", "Starts Within Six Hours", None if mts is None else 0 < mts <= START_MINUTES),
              ("depth", "Book Fills The Whole Size", depth), ("second_source", "A Second Sharp Book Agrees", second)]
    passed = sum(1 for c in checks if c[2])
    return {"passed": passed, "of": len(checks), "band": next(name for low, name in BANDS if passed >= low), "checks": [{"key": k, "label": label, "pass": ok} for k, label, ok in checks]}


# ------------------------------------------------------------------ one ticket
def build(last: Dict[str, Any], settings: Settings, key: str, now: Optional[datetime] = None, venue: Optional[str] = None, size: Optional[float] = None, bank: Optional[float] = None) -> Dict[str, Any]:
    now = now or utcnow()
    pick, sides = _find(last, key)
    limited = set(bridge.limited_books(settings))
    rows = [v for v in pick.get("all_venues") or [] if str(v["venue"]).lower() not in limited]
    venue = venue or (pick.get("best_venue") or {}).get("venue")
    row = next((v for v in rows if v["venue"] == venue), None)
    out: Dict[str, Any] = {"selection_key": key, "as_of": now.isoformat(), "side": pick["side"], "point": pick.get("point"), "market": pick["market"], "venue": venue, "venue_name": book_name(venue) if venue else None,
                           "venues": [{"venue": v["venue"], "name": book_name(v["venue"])} for v in rows], "price": {}, "edge": {}, "break_even": None, "maker": None}
    reasons: List[str] = []
    status = project_status({**pick, "best_venue": row}, settings, now)
    mts, ref = status["minutes_to_start"], status.get("reference") or {}
    if mts is not None and mts <= 0:
        reasons.append("event_started")
    if (pick.get("portfolio") or {}).get("binding") == "exposure_unknown":
        reasons.append("exposure_unknown")                               # the room under the limits is unknown: not eligible, and never sealed as a ticket
    methods, doubt = _methods(pick, sides), None
    if pick.get("fair_source") != "pinnacle":
        reasons.append("no_pinnacle_reference")
    else:
        if ref.get("status") != "fresh":
            reasons.append({"stale": "reference_stale", "expired": "reference_expired"}.get(str(ref.get("status")), "reference_unknown"))
        if methods is None:
            reasons.append("uncertainty_unknown")
        elif ref.get("age_min") is not None and ref.get("stale_after_min"):
            doubt = abs(methods["power"] - methods["shin"]) + AGE_POINTS * max(0.0, ref["age_min"]) / ref["stale_after_min"]
    out["reference"] = {"source": pick.get("fair_source"), "fair": float(pick["fair_prob"]), "status": ref.get("status"), "age_min": ref.get("age_min"), "uncertainty": doubt, "method": settings.devig_method,
                        "power": (methods or {}).get("power"), "shin": (methods or {}).get("shin"), "proportional": (methods or {}).get("proportional")}

    fair, amount, shown, p, thin = float(pick["fair_prob"]), 0.0, {}, float(pick["fair_prob"]), False
    staked: Dict[str, Any] = {}                                          # the order the suggested stake itself buys (not the size typed in to look at)
    if row is None:
        reasons.append("no_price")
    else:
        sport = pick["event"]["sport"]
        # the scan's own verdict on this price; a board stored before the verdict existed is looked up in the registry
        not_sized = row.get("not_sized") or ("" if settlement.comparable(str(row["venue"]), sport, pick["market"]) else "settlement_basis")
        if not_sized:
            reasons.append(not_sized)
        if row.get("fee_known") is False and row.get("raw_price") is None:
            reasons.append("fee_unknown")                                # an exchange whose commission has not been read
        contract = row.get("raw_price") is not None
        depth = [(float(a[0]), float(a[1])) for a in row.get("depth") or []]
        ask = (min(depth)[0] if depth else float(row["raw_price"])) if contract else None
        v = VenuePrice(venue=row["venue"], decimal=float(row["decimal"]), raw_price=ask, point=row.get("point"), size=row.get("size"), tie_rule=row.get("tie_rule"), depth=depth or None, fee_rate=row.get("fee_rate"))
        if (status.get("offer") or {}).get("status") != "fresh":
            reasons.append("quote_not_current")
        p_tie, p_push = float((pick.get("contract") or {}).get("tie_probability") or 0.0), push_probability(sport, pick["market"], pick.get("point"))
        void = min(1.0, p_tie + p_push)
        quote = lambda money: bridge.quote_at_size(v, money, settings, fair, p_tie, p_push)
        cost_of = lambda q: (1.0 / v.decimal if not contract else q.get("cost_per_share"))
        if contract and void and not v.tie_rule:
            reasons.append("settlement_unknown")
        # what one contract is worth: a tie pays the venue's own rule; a refund gives the cost back, which changes nothing
        tie_pay = TIE_PAYOUT.get(v.tie_rule or "loss") if contract else None
        p = fair if tie_pay is None or not void else fair * (1.0 - void) + void * tie_pay
        # the stake and its price depend on each other: start at the cap and step down until the order fits its own answer
        cap = settings.max_stake_pct * bank if bank else 0.0
        plan = pick.get("portfolio") or {}
        if "approved_stake" in plan:                                     # what the board's exposure limits allow on this contract
            # the plan's own amount and no more: the room left over belongs to the whole board, and handing it to every
            # ticket let the stakes on screen add up past the cap beside them
            cap = min(cap, float(plan["approved_stake"] or 0.0))
        budget = cap
        for _ in range(12):
            q = quote(budget)
            c = cost_of(q)
            want = round(bank * governed(p, c, doubt, settings.kelly_fraction, settings.max_stake_pct), 2) if bank and c and doubt is not None else 0.0
            if want >= budget - 0.005:
                break
            budget = want
        staked = quote(budget) if budget > 0 else {}
        amount = float(staked.get("total_debit") or 0.0)
        ask_for = float(size) if size else (budget or float(getattr(settings, "unit_size", 0) or 10.0))
        shown = quote(ask_for)
        if contract:
            if not shown["fee_known"]:
                reasons.append("fee_unknown")
            if shown["available"] in (None, float("inf")):
                reasons.append("book_not_read")
                shown["available"] = None
            else:
                wanted = ask_for / ask
                thin = shown["available"] < wanted
                if shown["available"] < (1.0 - bridge.MAX_PARTIAL_SHORTFALL) * wanted:
                    reasons.append("insufficient_depth")
        cost = cost_of(shown)
        edge = p - cost if cost else None
        qty = shown["quantity"] if contract else None
        out["price"] = {"kind": shown["kind"], "ask": ask, "decimal": v.decimal, "fill": shown["avg_price"], "fee": shown["fee"] if shown["fee_known"] else None, "cost": cost, "quantity": qty,
                        "total": shown["total_debit"], "available": shown["available"], "asked": round(ask_for, 2)}
        out["edge"] = {"points": edge, "dollars": None if edge is None else round(edge * (qty if contract else shown["total_debit"] / cost) * (1.0 if contract else 1.0 - p_push), 2)}
        out["break_even"] = _break_even(v, p, qty or 1.0, shown["avg_price"], settings)
        if contract and ask:
            # most Kalshi series charge a resting order nothing, but the feed does not say which: the bid for one that does is beside it
            n, below = max(1.0, qty or 1.0), range(round(100 * ask + 0.49) - 1, 0, -1)
            highest = lambda mult: next((c / 100.0 for c in below if c / 100.0 < ask and c / 100.0 + kalshi_maker_fee(c / 100.0, n, multiplier=mult) / n < p), None)
            rest = highest(0.0)
            if rest and shown["fee_known"]:
                out["maker"] = {"price": rest, "fee_saved": shown["fee"], "quantity": qty, "price_if_fee": highest(1.0) if v.venue == "kalshi" else None, "keeps": round(p - rest, 6)}

    edge = out["edge"].get("points")
    # how far the reference can fall before the edge is no larger than its doubt; a very wide edge is flagged, never sized up or down here
    out["edge"]["room"] = edge - doubt if edge is not None and doubt is not None else None
    out["recheck"] = edge is not None and edge >= RECHECK_POINTS
    blocked = list(reasons)
    if edge is not None and edge <= 0:
        reasons.append("nonpositive_net_ev")
    elif edge is not None and doubt is not None and edge <= doubt:
        reasons.append("inside_uncertainty")
    out["eligible"], out["reasons"] = not blocked, reasons
    out["reason_text"] = [REASONS[r] for r in reasons]
    out["verdict"] = f"Not eligible: {REASONS[blocked[0]]}." if blocked else f"No stake: {REASONS[reasons[0]]}." if reasons else "Worth taking at this price."
    note = ""
    if reasons:
        amount = 0.0
    elif not bank:
        amount, note = 0.0, "Set your bankroll to see a stake."
    elif amount < settings.min_stake or not staked.get("min_qty_ok", True):
        amount, note = 0.0, "The stake would be below the smallest order."
    out["stake"] = {"amount": round(amount, 2), "pct": round(amount / bank, 5) if bank else None, "bankroll": bank, "cap_pct": settings.max_stake_pct, "kelly_fraction": settings.kelly_fraction, "note": note}
    move, since = _since_move(pick, now)
    out["minutes_to_start"] = mts
    out["score"] = _score(edge, doubt, move, since, mts, None if out["price"].get("available") is None else not thin, _second_source(sides, pick["side"], pick.get("point"), out["price"].get("cost")))
    return out


# ------------------------------------------------------------------ saved, then graded
def save(store: Any, last: Dict[str, Any], settings: Settings, now: Optional[datetime] = None, stakes: Optional[Dict[str, float]] = None, closed: Sequence[Dict[str, Any]] = ()) -> int:
    """Keep the first ticket of every contract this scan found worth taking. Returns how many were new. `stakes`, when given, is
    filled with every contract's ticket stake, for the alert that follows the scan. `closed` is why Session Guard has the day shut,
    if it has: the ticket is kept with its own stake and marked blocked, so the rule can be graded, and the alert suggests nothing."""
    from . import guard
    now, env, new = now or utcnow(), last["environment"], 0
    bank = day_bankroll(store, settings, env, now)["amount"]
    for pick in last["board"]["picks"]:
        t = build(last, settings, pick["selection_key"], now, bank=bank)
        if stakes is not None:
            stakes[pick["selection_key"]] = 0.0 if closed else t["stake"]["amount"]
        if t["reasons"]:
            continue
        with store.tx() as c:
            row = c.execute("INSERT OR IGNORE INTO tickets(created,scan_id,environment,run_id,selection_key,decision_id,event_id,sport,commence,market,side,point,venue,cost,maker_price,fair,uncertainty,score,band,stake,payload) "
                             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (now.isoformat(), last.get("scan_id"), env, env, pick["selection_key"], pick.get("decision_id"), pick["event"]["id"], pick["event"]["sport"], pick.get("commence"), pick["market"], pick["side"],
                              pick.get("point"), t["venue"], t["price"]["cost"], (t["maker"] or {}).get("price"), t["reference"]["fair"], t["reference"]["uncertainty"], t["score"]["passed"], t["score"]["band"],
                              t["stake"]["amount"], json.dumps(t)))
        new += row.rowcount
        if row.rowcount and closed:
            guard.log(store, env, "blocked", [x["rule"] for x in closed], ticket_id=row.lastrowid)
    return new


def scoreboard(store: Any, environment: str, sport: Optional[str] = None) -> Dict[str, Any]:
    """Saved tickets against Pinnacle's no-vig close, after the fee, by score band. The close is the one the decision was graded
    with, at the ticket's own line. Then the same close for prices taken, for bids a recorded ask reached and for bids it missed."""
    rows = [dict(r) for r in store.query("SELECT t.*, d.decimal AS d_decimal, d.clv_points AS d_clv, d.close_status AS d_status FROM tickets t LEFT JOIN decisions d ON d.id=t.decision_id "
                                         "WHERE t.environment=? AND (? IS NULL OR t.sport=?)", (environment, sport, sport))]
    for r in rows:
        r["close"] = r["d_clv"] + 1.0 / r["d_decimal"] if r["d_status"] == "qualified" and r["d_clv"] is not None and r["d_decimal"] else None
    graded = [r for r in rows if r["close"] is not None]
    bands = []
    for _low, name in BANDS:
        mine = [r["close"] - r["cost"] for r in graded if r["band"] == name]
        bands.append({"band": name, "alerts": sum(1 for r in rows if r["band"] == name), "graded": len(mine), "beat": sum(1 for x in mine if x > 0), "clv": spread(mine), "unproven": len(mine) < PROVEN_AT})
    reached, missed, taken = [], [], []
    for r in graded:
        if r["maker_price"] is None:
            continue
        asks = [1.0 / q["decimal"] for q in store.query("SELECT decimal FROM quotes WHERE event_id=? AND book=? AND market=? AND outcome=? AND (point IS ? OR point=?) AND captured_ts>? AND captured_ts<?",
                                                        (r["event_id"], r["venue"], r["market"], r["side"], r["point"], r["point"], r["created"], r["commence"])) if q["decimal"]]
        if not asks:
            continue                                                     # no later look at this book: whether the bid filled is unknown
        taken.append(r["close"] - r["cost"])
        (reached if min(asks) <= r["maker_price"] + 1e-9 else missed).append(r["close"] - r["maker_price"])
    return {"environment": environment, "needed": PROVEN_AT, "bands": bands, "resting": {"taken": spread(taken), "reached": spread(reached), "missed": spread(missed)}}


# ------------------------------------------------------------------ parlays
def kalshi_legs(last: Dict[str, Any], market: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """A Kalshi combo's legs as (selections on this board, tickers that are not on it)."""
    on_board = {str(v["contract"]): p["selection_key"] for p in last["board"]["picks"] for v in p.get("all_venues") or [] if v["venue"] == "kalshi" and v.get("contract")}
    keys, missing = [], []
    for leg in market.get("mve_selected_legs") or []:
        key = on_board.get(str(leg.get("market_ticker"))) if leg.get("side") == "yes" else None
        keys.append(key) if key else missing.append(f"{leg.get('market_ticker')} {leg.get('side')}")
    return keys, missing


def parlay(last: Dict[str, Any], settings: Settings, keys: Sequence[str], quote: float, now: Optional[datetime] = None, bank: Optional[float] = None, venue: str = "kalshi") -> Dict[str, Any]:
    """The legs' no-vig probabilities multiplied, beside a quote in dollars per $1 paid. No stake for legs that share a game."""
    keys = list(dict.fromkeys(keys))
    if not 2 <= len(keys) <= 20 or not 0.0 < quote < 1.0:
        raise ValueError("a parlay needs two or more different legs and a price between 1c and 99c")
    legs, fair, doubt, games = [], 1.0, 0.0, []
    for k in keys:
        t, pick = build(last, settings, k, now), _find(last, k)[0]
        bad = [REASONS[r] for r in t["reasons"] if r in ("event_started", "reference_stale", "reference_expired", "reference_unknown", "no_pinnacle_reference", "uncertainty_unknown")]
        games.append(pick["event"]["id"])
        legs.append({"selection_key": k, "side": pick["side"], "point": pick.get("point"), "market": pick["market"], "fair": t["reference"]["fair"], "age_min": t["reference"]["age_min"], "problem": bad[0] if bad else None})
        fair *= t["reference"]["fair"]
        doubt += (t["reference"]["uncertainty"] or 0.0) / t["reference"]["fair"]
    shared = len(set(games)) < len(games)
    out: Dict[str, Any] = {"legs": legs, "quote": quote, "correlated": shared, "fair": None, "keeps": None, "stake": 0.0, "text": "", "note": ""}
    if any(x["problem"] for x in legs):
        out["note"] = "One leg has no usable Pinnacle price, so the parlay is not priced."
        return out
    keeps = 1.0 - fair / quote
    out.update(fair=fair, keeps=keeps, text=f"This quote keeps {100 * keeps:.1f}% for the seller" if keeps >= 0 else f"This quote pays {-100 * keeps:.1f}% more than the legs are worth")
    if shared:
        out["note"] = "Legs that share a game move together, so multiplying them is only a rough guide. No stake is suggested."
    elif bank:
        cost = quote + (bridge.contract_fee(venue, quote, settings, 100.0) or 0.0) / 100.0
        stake = round(bank * governed(fair, cost, fair * doubt, settings.kelly_fraction, settings.max_stake_pct / len(keys)), 2)
        out["stake"] = stake if stake >= settings.min_stake else 0.0
    return out
