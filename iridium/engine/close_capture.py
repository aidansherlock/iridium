"""
Close capture: fetch Pinnacle inside the close window and close-grade decisions, paper orders and ledger rows.

A scan runs hours before a game, so on its own it never yields a qualified close. This job runs near game
time instead (`python -m iridium close-capture --every 15`). Each pass:

  1. selects open live decisions (no result yet) and open paper orders whose game starts within the window;
  2. for only those games, fetches current prices from The Odds API for Pinnacle plus each row's own venue
     (the `bookmakers` filter: up to 10 books cost one region), one call per league, or the per-event
     endpoint when a league has one game; credits = markets x ceil(books / 10) per call;
  3. stores them as ordinary quotes with their three clocks, unless the prices are identical to what is
     already stored (a repeat pass with no new price adds nothing);
  4. close-grades the decisions (pre-registration formula, CLV_i = q_close + line_adj - 1/d_eff) and finalizes
     every decision whose game has started. Signal-ledger rows are close-graded by `settle` at the start with the
     app's own window and devig (one definition for all of Signal CLV); the quotes stored here are its closes too.

Honesty rules (docs/prereg/CLV_PREREGISTRATION_2026-11-21.md section 3):
  * the close is the LATEST pre-start snapshot carrying Pinnacle for the market; it is never replaced by an
    older one. If that latest snapshot fails a condition, the row is close-ungraded with the reason;
  * qualified only if fetched within the window before the start, after the scan that opened the row
    finished (a price from the opening scan is never its own close), with every Pinnacle outcome quoted;
  * before the start a qualified close is provisional and is replaced only by a LATER snapshot; at or after the
    start every grade is finalized once against the latest pre-start snapshot and the start time as then stored
    (re-graded if the start moves, e.g. a postponement), so a provisional close never survives a later failing one;
  * qualification always uses the pre-registered 60 min; --window-min only widens which games are fetched;
  * a Pinnacle quote whose clocks are impossible (book time after our capture) is never a qualified close;
  * the demo environment never fetches.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import sports
from ..core.clv import CLVRecord
from ..data.store import Store
from ..markets import PREDICTION_MARKETS
from ..markets import view as mview
from ..markets.view import clock_error
from ..models import Event, Snapshot, parse_iso, utcnow
from ..signals.ledger import opening_scan_end, point_value

log = logging.getLogger("iridium.close_capture")

WINDOW_MIN_DEFAULT = 60.0          # pre-registration section 3, condition 2
PREREG_DEVIG = "power"             # pre-registration section 2: power devig whatever DEVIG_METHOD says
GAME_MARKETS = ("h2h", "spreads", "totals")
ENV, RUN = "live", "live"          # only the live record is close-captured; demo never fetches


# ------------------------------------------------------------------ selection and cost
def select_targets(store: Store, now: datetime, window_min: float = WINDOW_MIN_DEFAULT) -> Dict[str, Dict[str, Any]]:
    """Games with an open live decision or paper order starting in (now, now + window]. event_id -> plan entry."""
    hi = now + timedelta(minutes=window_min)
    out: Dict[str, Dict[str, Any]] = {}
    rows = list(store.query("SELECT d.id, d.event_id, d.market, d.venue, 'decision' AS kind FROM decisions d WHERE d.environment=? AND d.run_id=? AND d.result IS NULL", (ENV, RUN)))
    rows += list(store.query("SELECT p.id, p.event_id, p.market, p.venue, 'order' AS kind FROM paper_orders p WHERE p.environment=? AND p.run_id=? AND p.status='open' AND p.decision_id IS NOT NULL", (ENV, RUN)))
    for r in rows:
        if r["market"] not in GAME_MARKETS:
            continue
        ev = store.get_event(r["event_id"])
        if not ev or ev.environment != ENV or not (now < ev.commence <= hi):
            continue
        t = out.setdefault(ev.id, {"event": ev, "markets": set(), "books": {"pinnacle"}, "decisions": [], "orders": []})
        t["markets"].add(r["market"])
        if r["venue"]:
            t["books"].add(str(r["venue"]).lower())
        t["decisions" if r["kind"] == "decision" else "orders"].append(r["id"])
    return out


def plan_calls(targets: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One call per league (per-event endpoint when the league has one game), cheapest first by start time."""
    by_league: Dict[str, List[Dict[str, Any]]] = {}
    for t in targets.values():
        by_league.setdefault(t["event"].league, []).append(t)
    calls = []
    for league, ts in by_league.items():
        markets = sorted(set().union(*(t["markets"] for t in ts)))
        books = sorted(set().union(*(t["books"] for t in ts)))
        calls.append({"league": league, "events": sorted(ts, key=lambda t: t["event"].commence), "markets": markets, "books": books,
                      "credits": len(markets) * math.ceil(len(books) / 10.0), "endpoint": "event" if len(ts) == 1 else "league"})
    calls.sort(key=lambda c: c["events"][0]["event"].commence)
    return calls


# ------------------------------------------------------------------ storing
def _qkey(q) -> Tuple:
    return (q.book, q.market, q.outcome, q.point, round(float(q.decimal), 6), q.source_ts.isoformat() if q.source_ts else None)


def save_if_new(store: Store, snap: Snapshot) -> int:
    """Save the snapshot unless every quote in it is already in the latest stored snapshot (same price, line and
    source clock): a repeat pass with no new price is not a new observation."""
    if not snap.quotes:
        return 0
    last = store.latest_snapshot(snap.event.id)
    if last is not None:
        have = {_qkey(q) for q in last.quotes}
        if all(_qkey(q) in have for q in snap.quotes):
            return 0
    return store.save_snapshot(snap)


# ------------------------------------------------------------------ the close
def _pinnacle_complete(snap: Snapshot, market: str, three_way: bool) -> bool:
    need = 3 if (three_way and market == "h2h") else 2
    return len({q.outcome for q in snap.quotes if q.book == "pinnacle" and q.market == market}) >= need


def _pinnacle_clock_error(snap: Snapshot, market: str) -> str:
    for q in snap.quotes:
        if q.book == "pinnacle" and q.market == market:
            err = clock_error(q.source_ts, q.captured_ts or snap.ts, snap.ts)
            if err:
                return err
    return ""


def close_snapshot(store: Store, ev: Event, market: str) -> Optional[Snapshot]:
    """The latest snapshot at or before the start that carries any Pinnacle price for this market."""
    cands = [s for s in store.snapshots(ev.id) if s.ts <= ev.commence and any(q.book == "pinnacle" and q.market == market for q in s.quotes)]
    return cands[-1] if cands else None


def d_eff(venue: Optional[str], decimal: float, payload: Optional[Any] = None) -> Tuple[Optional[float], Optional[str]]:
    """Effective decimal at the open after venue fees (pre-registration section 2). (None, reason) when unknown.

    decisions.decimal is already the fee-inclusive effective decimal (models.VenuePrice.decimal, built in
    markets/bridge.py from the fill price plus the fee at the intended size), so it IS d_eff. Charging the fee
    again here would bias every prediction-market CLV down by about the fee per contract. A prediction-market
    decision whose fee was unknown at the open (fee_known False, so its decimal carries no fee) is not graded."""
    venue = (venue or "").lower()
    if venue in PREDICTION_MARKETS:
        try:
            bv = (json.loads(payload) if isinstance(payload, str) else (payload or {})).get("best_venue")
        except (ValueError, AttributeError):
            bv = None
        if isinstance(bv, dict) and bv.get("fee_known") is False:
            return None, "venue fee unknown at the open"
    return float(decimal), None


def is_final(d: Dict[str, Any], ev: Event) -> bool:
    """A decision's close grade is final once written at or after the start, for the start time it was written for."""
    return bool(d.get("close_commence")) and d.get("close_status") is not None and parse_iso(d["close_commence"]) == ev.commence


def grade_decision(store: Store, d: Dict[str, Any], now: datetime, settings=None) -> Optional[Dict[str, Any]]:
    """The close grade for one decision, or None when nothing should be written (before the start: no snapshot newer
    than the provisional grade; after the start: already final for this start time). Qualification always uses the
    pre-registered WINDOW_MIN_DEFAULT, whatever window was used to pick the games to fetch."""
    window_min = WINDOW_MIN_DEFAULT
    ev = store.get_event(d["event_id"])
    if not ev:
        return None
    started = ev.commence <= now
    if started and is_final(d, ev):
        return None
    spec = sports.get(ev.sport)
    fin = {"close_commence": ev.commence.isoformat()} if started else {}
    snap = close_snapshot(store, ev, d["market"])
    if snap is None:
        return dict(fin, close_status="unavailable", close_reason="no qualified close: no Pinnacle snapshot of this market before the start") if started else None
    prev = parse_iso(d["close_ts"]) if d.get("close_ts") else None
    if not started and prev is not None and snap.ts <= prev and d.get("close_status") in ("qualified", "unqualified", "unavailable"):
        return None                                                       # provisional, and no newer snapshot yet
    gap = (ev.commence - snap.ts).total_seconds() / 60.0
    base = dict(fin, close_ts=snap.ts.isoformat())
    def ungraded(reason: str) -> Optional[Dict[str, Any]]:
        return dict(base, close_status="unqualified", close_reason=reason) if started else None
    opened = opening_scan_end(store, d.get("created"), d.get("scan_id"))
    if opened is not None and snap.ts <= opened:
        return ungraded("close fetched before the open: the last pre-start Pinnacle price is from the scan that opened this decision")
    if gap > window_min:
        return ungraded(f"no qualified close: last pre-start Pinnacle snapshot is {gap:.0f} min before the start (window {window_min:.0f} min)")
    if not _pinnacle_complete(snap, d["market"], spec.three_way):
        return ungraded("market missing at the close: Pinnacle does not quote every outcome")
    cerr = _pinnacle_clock_error(snap, d["market"])
    if cerr:
        return ungraded(f"other: clock error at the close ({cerr})")
    mv = mview.build(snap, d["market"], PREREG_DEVIG, spec.three_way)
    ov = mv.outcomes.get(d["side"]) if mv else None
    if ov is None or ov.pinnacle is None or ov.fair is None or ov.fair_source != "pinnacle":
        return ungraded("market missing at the close: no Pinnacle price for this side at its main line")
    if not d.get("decimal"):
        return ungraded("other: the decision has no price")
    de, why = d_eff(d.get("venue"), d["decimal"], d.get("payload"))
    if de is None:
        return ungraded(f"other: {why}")
    line_adj = 0.0
    if d["market"] in ("spreads", "totals"):
        if d.get("point") is None or ov.pinnacle.point is None:
            return ungraded("other: line unknown at the open or the close")
        if abs(float(ov.pinnacle.point) - float(d["point"])) > 1e-9:
            line_adj = point_value(ev.sport, d["market"], d["side"], float(d["point"]), float(ov.pinnacle.point))
    clv = CLVRecord(bet_decimal=de, close_fair_prob=ov.fair + line_adj).clv_points
    return dict(base, close_status="qualified", close_fair=ov.fair, clv_points=clv,
                close_reason=f"q_close={ov.fair:.4f} line_adj={line_adj:+.4f} d_eff={de:.4f} close {gap:.0f} min before the start")


def grade_decisions(store: Store, event_ids: Sequence[str], now: datetime, settings=None) -> Dict[str, int]:
    out = {"qualified": 0, "unqualified": 0, "unavailable": 0}
    rows = [r for eid in event_ids for r in store.query("SELECT * FROM decisions WHERE environment=? AND run_id=? AND market IN ('h2h','spreads','totals') AND event_id=?", (ENV, RUN, eid))]
    for r in rows:
        g = grade_decision(store, dict(r), now, settings)
        if not g:
            continue
        store.execute("UPDATE decisions SET close_status=?, close_reason=?, close_ts=?, close_fair=?, clv_points=?, close_commence=? WHERE id=?",
                      (g["close_status"], g.get("close_reason"), g.get("close_ts"), g.get("close_fair"), g.get("clv_points"), g.get("close_commence"), r["id"]))
        out[g["close_status"]] += 1
    return out


def started_unfinal_events(store: Store, now: datetime) -> List[str]:
    """Games that have started (compared as datetimes, not ISO strings) and still hold a live decision whose close
    grade is not final for the game's current start time."""
    out, evs = set(), {}
    for r in store.query("SELECT event_id, close_status, close_commence FROM decisions WHERE environment=? AND run_id=? AND market IN ('h2h','spreads','totals')", (ENV, RUN)):
        eid = r["event_id"]
        if eid in out:
            continue
        if eid not in evs:
            evs[eid] = store.get_event(eid)
        ev = evs[eid]
        if ev and ev.commence <= now and not is_final(dict(r), ev):
            out.add(eid)
    return sorted(out)


# ------------------------------------------------------------------ one pass
def credits_check(store: Store, settings, estimate: int, max_credits: Optional[int]) -> Tuple[bool, str]:
    rem = store.meta_get("odds_api_remaining")
    remaining = int(float(rem)) if rem not in (None, "") else None
    reserve = float(getattr(settings, "credits_reserve", 0) or 0)
    if max_credits is not None and estimate > max_credits:
        return False, f"the pass needs {estimate} credits; --max-credits is {max_credits}"
    if remaining is not None and remaining - estimate < reserve:
        return False, f"the pass needs {estimate} credits; {remaining} remain and the reserve is {reserve:g}"
    return True, f"{estimate} credits; remaining before {remaining if remaining is not None else 'unknown'}, reserve {reserve:g}"


def run_pass(store: Store, settings, api=None, now: Optional[datetime] = None, window_min: float = WINDOW_MIN_DEFAULT, dry_run: bool = False,
             max_credits: Optional[int] = None, environment: str = "live") -> Dict[str, Any]:
    now = now or utcnow()
    out: Dict[str, Any] = {"now": now.isoformat(), "window_min": window_min, "dry_run": dry_run, "environment": environment, "calls": [], "fetched": 0,
                           "quotes_saved": 0, "skipped": [], "graded": {}}
    if environment != "live":
        out["skipped"].append("demo environment never fetches")
        return out
    targets = select_targets(store, now, window_min)
    calls = plan_calls(targets)
    out["estimate"] = sum(c["credits"] for c in calls)
    for c in calls:
        out["calls"].append({"league": c["league"], "endpoint": c["endpoint"], "markets": c["markets"], "books": c["books"], "credits": c["credits"],
                             "events": [{"id": t["event"].id, "label": t["event"].label(), "commence": t["event"].commence.isoformat(),
                                         "decisions": len(t["decisions"]), "orders": len(t["orders"])} for t in c["events"]]})
    if dry_run:
        out["credits"] = credits_check(store, settings, out["estimate"], max_credits)[1]
        return out
    if calls and api is None:
        out["skipped"].append("no Odds API adapter (no ODDS_API_KEY): nothing fetched")
        calls = []
    spent = 0
    for c in calls:
        if api is None:                                 # not reached: the calls were emptied above when there is no adapter
            break
        ok, why = credits_check(store, settings, spent + c["credits"], max_credits)
        if not ok:
            out["skipped"].append(f"{c['league']}: refused, {why}")
            continue
        want = {t["event"].id for t in c["events"]}
        try:
            api.markets = ",".join(c["markets"])
            if c["endpoint"] == "event":
                s = api.event_odds(c["league"], c["events"][0]["event"].id, markets=",".join(c["markets"]), bookmakers=",".join(c["books"]))
                snaps = [s] if s else []
            else:
                lo = min(t["event"].commence for t in c["events"]) - timedelta(minutes=1)
                hi = max(t["event"].commence for t in c["events"]) + timedelta(minutes=1)
                snaps = api.odds(c["league"], commence_from=lo, commence_to=hi, bookmakers=",".join(c["books"]))
        except Exception as e:
            out["skipped"].append(f"{c['league']}: fetch failed: {e}")
            continue
        spent += c["credits"]
        out["fetched"] += 1
        for s in snaps:
            if s.event.id not in want or s.ts > s.event.commence:         # never store a post-start price as a close candidate
                continue
            s.event.environment = ENV
            out["quotes_saved"] += save_if_new(store, s)
    out["spent_estimate"] = spent
    out["remaining_after"] = getattr(api, "remaining", None) if api is not None else None
    # grade: the in-window games just captured, and every started game whose decisions are not final yet
    eids = sorted(set(targets) | set(started_unfinal_events(store, now)))
    out["graded"] = grade_decisions(store, eids, now, settings)
    return out


def loop(store: Store, settings, api, every_min: float, **kw) -> None:
    """Repeat passes until stopped. One failing pass (sqlite busy during a scan, a network error) is reported and the
    loop carries on; only Ctrl+C ends it."""
    while True:
        try:
            print(format_pass(run_pass(store, settings, api, **kw)), flush=True)
        except Exception as e:
            log.exception("close-capture pass failed")
            print(f"close-capture pass failed at {utcnow().isoformat()}: {e}; retrying next pass", flush=True)
        time.sleep(max(60.0, every_min * 60.0))


def format_pass(r: Dict[str, Any]) -> str:
    lines = [f"close-capture {'DRY RUN ' if r['dry_run'] else ''}at {r['now']} (window {r['window_min']:g} min, {r['environment']})"]
    if not r["calls"]:
        lines.append("  no open live decision or paper order starts within the window")
    for c in r["calls"]:
        lines.append(f"  {c['league']} [{c['endpoint']} endpoint] markets={','.join(c['markets'])} books={','.join(c['books'])}  ~{c['credits']} credits")
        for e in c["events"]:
            lines.append(f"    {e['commence']}  {e['label']}  ({e['decisions']} decisions, {e['orders']} paper orders)  id={e['id']}")
    if "estimate" in r:
        lines.append(f"  estimate: {r['estimate']} credits" + (f"  ({r['credits']})" if r.get("credits") else ""))
    if not r["dry_run"]:
        lines.append(f"  fetched {r['fetched']} call(s), saved {r['quotes_saved']} new quotes; decisions graded {r['graded']}"
                     + (f"; credits remaining {r['remaining_after']}" if r.get("remaining_after") is not None else ""))
    for s in r["skipped"]:
        lines.append(f"  skipped: {s}")
    return "\n".join(lines)
