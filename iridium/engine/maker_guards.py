"""
Cancel guards: a resting bid the trader has on a venue, watched for the two moments it should come down.

    price    Pinnacle's no-vig probability for the side is at or below the guard's cancel trigger: the bid is now worth 0% or
             less after its fee, and the only people left to fill it know something.
    tipoff   the game starts inside the guard's window (10 minutes unless set): a bid still resting at the start is filled
             only by someone watching the game.

A guard is the user's own note of an order placed elsewhere. Iridium never places, changes or cancels an order: a guard that
fires changes its own status to "triggered" and, when alerts are on, sends one message through the user's own channel.
The reference is read from the latest stored capture of the game. When it is missing, stale or for another line, the guard
shows a warning and no probability: an unknown reference is never treated as a price.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..models import parse_iso, utcnow

COLS = ("id, created_at, status, environment, event_id, event_label, sport, commence, market, side, point, limit_price_cents, contracts, maker_mult, tie_rule, "
        "cancel_trigger_prob, pre_tipoff_cancel_min, last_pinnacle_prob, last_checked_at, triggered_at, trigger_reason, alert_sent_at, notes")
STATUSES = ("active", "triggered", "cancelled", "filled")


def create_guard(store: Any, event_id: str, market: str, side: str, limit_price_cents: int, contracts: float, cancel_trigger_prob: float, *,
                 environment: str = "live", event_label: Optional[str] = None, sport: Optional[str] = None, commence: Optional[str] = None,
                 point: Optional[float] = None, maker_mult: float = 0.0, tie_rule: Optional[str] = None, pre_tipoff_cancel_min: float = 10.0,
                 notes: str = "") -> Dict[str, Any]:
    cents = int(limit_price_cents)
    if not 1 <= cents <= 99:
        raise ValueError("the resting price is a whole number of cents from 1 to 99")
    if not float(contracts) > 0:
        raise ValueError("contracts must be positive")
    if not 0.0 < float(cancel_trigger_prob) < 1.0:
        raise ValueError("the cancel trigger is a probability between 0 and 1")
    if float(pre_tipoff_cancel_min) < 0 or float(maker_mult) < 0:
        raise ValueError("the pre-start window and the maker fee multiplier cannot be negative")
    if not event_id or not market or not side:
        raise ValueError("a guard needs its game, market and side")
    with store.tx() as c:
        cur = c.execute("INSERT INTO maker_guards(created_at, status, environment, event_id, event_label, sport, commence, market, side, point, limit_price_cents, contracts, "
                        "maker_mult, tie_rule, cancel_trigger_prob, pre_tipoff_cancel_min, notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (utcnow().isoformat(), "active", environment, event_id, event_label, sport, commence, market, side, point, cents, float(contracts),
                         float(maker_mult), tie_rule, float(cancel_trigger_prob), float(pre_tipoff_cancel_min), str(notes or "")[:200]))
        gid = int(cur.lastrowid or 0)
    return get_guard(store, gid)


def get_guard(store: Any, guard_id: int) -> Dict[str, Any]:
    r = store.query("SELECT " + COLS + " FROM maker_guards WHERE id=?", (int(guard_id),))
    return dict(r[0]) if r else {}


def list_guards(store: Any, status: Optional[str] = None, environment: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT " + COLS + " FROM maker_guards WHERE 1=1", []
    for col, v in (("status", status), ("environment", environment)):
        if v:
            sql += " AND " + col + "=?"
            args.append(v)
    return [dict(r) for r in store.query(sql + " ORDER BY id DESC", tuple(args))]


def _close(store: Any, guard_id: int, status: str) -> Dict[str, Any]:
    store.execute("UPDATE maker_guards SET status=? WHERE id=? AND status IN ('active', 'triggered')", (status, int(guard_id)))
    return get_guard(store, guard_id)


def cancel_guard(store: Any, guard_id: int) -> Dict[str, Any]:
    """The user took the bid down (or no longer wants it watched)."""
    return _close(store, guard_id, "cancelled")


def mark_filled(store: Any, guard_id: int) -> Dict[str, Any]:
    """The bid was filled: nothing is left to guard."""
    return _close(store, guard_id, "filled")


def _pinnacle(store: Any, settings: Any, g: Dict[str, Any], now: datetime) -> Tuple[Optional[float], str]:
    """(Pinnacle's no-vig probability for the guarded side, "fresh"), or (None, why there is none to use)."""
    from .. import sports
    from ..markets import bridge
    from ..markets import view as mview
    ev = store.get_event(g["event_id"])
    snap = store.latest_snapshot(g["event_id"]) if ev else None      # ponytail: reads the game's whole history for its last capture; a LIMIT query if guards get slow
    if ev is None or snap is None:
        return None, "missing"
    try:
        three_way = bool(sports.get(ev.sport).three_way and g["market"] == "h2h")
    except KeyError:
        three_way = False
    mv = mview.build(snap, g["market"], settings.devig_method, three_way)
    ov = mv.outcomes.get(g["side"]) if mv else None
    if ov is None or ov.fair is None or ov.fair_source != "pinnacle":
        return None, "missing"
    if g["point"] is not None and (ov.point is None or abs(float(ov.point) - float(g["point"])) > 1e-9):
        return None, "line_moved"
    status = bridge._reference(ov, settings, now, (ev.commence - now).total_seconds() / 60.0)["status"]
    return (float(ov.fair), "fresh") if status == "fresh" else (None, status)


def _minutes(m: float) -> str:
    return "the game has started" if m <= 0 else f"the game starts in {m:.0f} minute{'' if round(m) == 1 else 's'}"


def _check(store: Any, settings: Any, g: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    """What one active guard looks like at `now`. Reads only: nothing is written and nothing is sent."""
    prob, ref = _pinnacle(store, settings, g, now)
    mts: Optional[float] = None
    try:
        mts = (parse_iso(g["commence"]) - now).total_seconds() / 60.0 if g["commence"] else None
    except (TypeError, ValueError):
        mts = None
    price_hit = prob is not None and prob <= float(g["cancel_trigger_prob"]) + 1e-12
    tipoff_hit = mts is not None and mts <= float(g["pre_tipoff_cancel_min"])
    reasons = []
    if price_hit and prob is not None:
        reasons.append(f"Pinnacle is at {100 * prob:.1f}%, at or below the {100 * float(g['cancel_trigger_prob']):.1f}% cancel trigger")
    if tipoff_hit and mts is not None:
        reasons.append(_minutes(mts))
    display = "cancel_now" if price_hit else ("tipoff_soon" if tipoff_hit else ("safe" if prob is not None else "warning_stale_ref"))
    return {"display_status": display, "pinnacle_prob": prob, "reference_status": ref, "minutes_to_commence": mts, "reason": "; ".join(reasons)}


def evaluate_guards(store: Any, settings: Any, now: Optional[datetime] = None, notify: bool = False) -> List[Dict[str, Any]]:
    """Check every active guard once. Each returned row is the guard plus `display_status` (safe | cancel_now | tipoff_soon |
    warning_stale_ref), `pinnacle_prob`, `reference_status`, `minutes_to_commence` and `triggered`. A guard that fires leaves
    the active list, so it fires, and alerts, once."""
    now = now or utcnow()
    out: List[Dict[str, Any]] = []
    for g in list_guards(store, status="active"):
        c = _check(store, settings, g, now)
        prob, reason, stamp = c["pinnacle_prob"], c.pop("reason"), now.isoformat()
        if reason:
            store.execute("UPDATE maker_guards SET status='triggered', triggered_at=?, trigger_reason=?, last_pinnacle_prob=COALESCE(?, last_pinnacle_prob), last_checked_at=? "
                          "WHERE id=? AND status='active'", (stamp, reason, prob, stamp, g["id"]))
        else:
            store.execute("UPDATE maker_guards SET last_pinnacle_prob=COALESCE(?, last_pinnacle_prob), last_checked_at=? WHERE id=?", (prob, stamp, g["id"]))
        out.append({**get_guard(store, g["id"]), **c, "triggered": bool(reason)})
    fired = [g for g in out if g["triggered"] and not g["alert_sent_at"]]
    if fired and notify:
        from ..alerts.push import Notifier
        n = Notifier(settings, store)
        if n.channels():
            body = "\n".join(f"Cancel resting bid on {g['event_label'] or g['event_id']} {g['side']} @ {g['limit_price_cents']}c: {g['trigger_reason']}" for g in fired[:8])
            n.send(f"Iridium cancel guard: {len(fired)} triggered", body + "\nNothing was cancelled for you. Iridium never places or cancels an order.", "high")
            for g in fired:
                store.execute("UPDATE maker_guards SET alert_sent_at=? WHERE id=?", (now.isoformat(), g["id"]))
                g["alert_sent_at"] = now.isoformat()
    return out


def view(store: Any, settings: Any, now: Optional[datetime] = None, recent: int = 20) -> Dict[str, Any]:
    """What the screen shows: every active guard as it stands now, then the fired ones, then the latest closed ones. Looking
    writes nothing: a guard is fired, and its alert sent, by the scan (evaluate_guards), never by a page that happens to be open."""
    now = now or utcnow()
    active = []
    for g in list_guards(store, status="active"):
        c = _check(store, settings, g, now)
        c.pop("reason")
        active.append({**g, **c, "triggered": False})
    rows = list_guards(store)
    return {"active": active, "triggered": [g for g in rows if g["status"] == "triggered"], "recent": [g for g in rows if g["status"] in ("cancelled", "filled")][:recent]}
