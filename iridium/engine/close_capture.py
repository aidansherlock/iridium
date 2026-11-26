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
  4. close-grades the decisions (pre-registration formula, CLV_i = q_close + line_adj - 1/d_eff) and the
     signal-ledger rows of those games, and finalizes rows whose game has started.

Honesty rules (docs/prereg/CLV_PREREGISTRATION_2026-11-21.md section 3):
  * the close is the LATEST pre-start snapshot carrying Pinnacle for the market; it is never replaced by an
    older one. If that latest snapshot fails a condition, the row is close-ungraded with the reason;
  * qualified only if fetched within the window before the start, after the scan that opened the row
    finished (a price from the opening scan is never its own close), with every Pinnacle outcome quoted;
  * before the start a qualified close is provisional and is replaced only by a LATER snapshot;
  * the demo environment never fetches.
"""
from __future__ import annotations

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
from ..models import Event, Snapshot, parse_iso, utcnow
from ..signals.ledger import Ledger, opening_scan_end, point_value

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
    rows += list(store.query("SELECT p.id, p.event_id, p.market, p.venue, 'order' AS kind FROM paper_orders p WHERE p.environment=? AND p.run_id=? AND p.status='open'", (ENV, RUN)))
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


def close_snapshot(store: Store, ev: Event, market: str) -> Optional[Snapshot]:
    """The latest snapshot at or before the start that carries any Pinnacle price for this market."""
    cands = [s for s in store.snapshots(ev.id) if s.ts <= ev.commence and any(q.book == "pinnacle" and q.market == market for q in s.quotes)]
    return cands[-1] if cands else None


def d_eff(venue: str, decimal: float, stake: Optional[float], settings=None) -> Tuple[Optional[float], Optional[str]]:
    """Effective decimal at the open after venue fees (pre-registration section 2). (None, reason) when unknown."""
    venue = (venue or "").lower()
    if venue not in PREDICTION_MARKETS:
        return float(decimal), None
    from ..core.ev import kalshi_fee, polymarket_fee
    p = 1.0 / float(decimal)
    c = max(1, math.floor(float(stake or 0) / p))
    if venue == "kalshi":
        fee = kalshi_fee(p, c, float(getattr(settings, "kalshi_fee_rate", 0.07) or 0.07))
    else:
        fee = polymarket_fee(p, c, getattr(settings, "polymarket_fee_rate", None))
        if fee is None:
            return None, "venue fee rate unknown"
    return c / (c * p + fee), None


def grade_decision(store: Store, d: Dict[str, Any], now: datetime, window_min: float = WINDOW_MIN_DEFAULT, settings=None) -> Optional[Dict[str, Any]]:
    """The close grade for one decision, or None when nothing should be written yet (game not started and no
    qualified close so far). Never returns a grade older than the one already stored."""
    ev = store.get_event(d["event_id"])
    if not ev:
        return None
    started = ev.commence <= now
    spec = sports.get(ev.sport)
    snap = close_snapshot(store, ev, d["market"])
    if snap is None:
        return {"close_status": "unavailable", "close_reason": "no qualified close: no Pinnacle snapshot of this market before the start"} if started else None
    prev = parse_iso(d["close_ts"]) if d.get("close_ts") else None
    if prev is not None and snap.ts <= prev and d.get("close_status") in ("qualified", "unqualified", "unavailable"):
        return None                                                       # same or older snapshot: already graded on it
    gap = (ev.commence - snap.ts).total_seconds() / 60.0
    base = {"close_ts": snap.ts.isoformat()}
    def ungraded(reason: str) -> Optional[Dict[str, Any]]:
        return dict(base, close_status="unqualified", close_reason=reason) if started else None
    opened = opening_scan_end(store, d.get("created"), d.get("scan_id"))
    if opened is not None and snap.ts <= opened:
        return ungraded("close fetched before the open: the last pre-start Pinnacle price is from the scan that opened this decision")
    if gap > window_min:
        return ungraded(f"no qualified close: last pre-start Pinnacle snapshot is {gap:.0f} min before the start (window {window_min:.0f} min)")
    if not _pinnacle_complete(snap, d["market"], spec.three_way):
        return ungraded("market missing at the close: Pinnacle does not quote every outcome")
    mv = mview.build(snap, d["market"], PREREG_DEVIG, spec.three_way)
    ov = mv.outcomes.get(d["side"]) if mv else None
    if ov is None or ov.pinnacle is None or ov.fair is None or ov.fair_source != "pinnacle":
        return ungraded("market missing at the close: no Pinnacle price for this side at its main line")
    if not d.get("decimal"):
        return ungraded("other: the decision has no price")
    de, why = d_eff(d.get("venue"), d["decimal"], d.get("stake"), settings)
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


def grade_decisions(store: Store, event_ids: Sequence[str], now: datetime, window_min: float = WINDOW_MIN_DEFAULT, settings=None) -> Dict[str, int]:
    out = {"qualified": 0, "unqualified": 0, "unavailable": 0}
    rows = [r for eid in event_ids for r in store.query("SELECT * FROM decisions WHERE environment=? AND run_id=? AND market IN ('h2h','spreads','totals') AND event_id=?", (ENV, RUN, eid))]
    for r in rows:
        g = grade_decision(store, dict(r), now, window_min, settings)
        if not g:
            continue
        store.execute("UPDATE decisions SET close_status=?, close_reason=?, close_ts=?, close_fair=?, clv_points=? WHERE id=?",
                      (g["close_status"], g.get("close_reason"), g.get("close_ts"), g.get("close_fair"), g.get("clv_points"), r["id"]))
        out[g["close_status"]] += 1
    return out


def grade_ledger(store: Store, ev: Event, now: datetime, window_min: float = WINDOW_MIN_DEFAULT) -> int:
    """Pre-start signal-ledger close grading of a captured game through Ledger.grade_close (the existing logic) with
    this window. A grade written by an earlier pass is cleared and redone only when a LATER snapshot exists. Games
    that start without such a grade are left to `settle` (the app's own window), as before."""
    if ev.commence <= now:
        return 0
    spec = sports.get(ev.sport)
    pre = [s for s in store.snapshots(ev.id) if s.ts <= ev.commence and any(q.book == "pinnacle" for q in s.quotes)]
    if not pre:
        return 0
    snap = pre[-1]
    if (ev.commence - snap.ts).total_seconds() / 60.0 > window_min:
        return 0
    rows = store.query("SELECT id, fired_at FROM signal_ledger WHERE event_id=? AND environment=? AND run_id=? AND result IS NULL "
                       "AND (close_status IS NULL OR (close_status IN ('qualified','unqualified','unavailable') AND COALESCE(close_ts, graded_at, '')<?))",
                       (ev.id, ENV, RUN, snap.ts.isoformat()))
    if not rows or any((opening_scan_end(store, r["fired_at"]) or snap.ts) >= snap.ts for r in rows):
        return 0                              # nothing newer, or a row would be graded on its own scan: wait for a later capture
    for r in rows:
        store.execute("UPDATE signal_ledger SET close_status=NULL, close_reason=NULL, close_fair=NULL, clv_points=NULL, close_ts=NULL WHERE id=?", (r["id"],))
    vs = mview.all_markets(snap, PREREG_DEVIG, spec.three_way)
    close = {m: {side: ov.fair for side, ov in mv.outcomes.items() if ov.fair is not None and ov.fair_source == "pinnacle"}
             for m, mv in vs.items() if _pinnacle_complete(snap, m, spec.three_way)}
    points = {m: {side: (ov.pinnacle.point if ov.pinnacle else ov.point) for side, ov in mv.outcomes.items()} for m, mv in vs.items()}
    return Ledger(store, ENV, window_min).grade_close(ev.id, close, points, ev.sport, close_ts=snap.ts, commence=ev.commence)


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
                           "quotes_saved": 0, "skipped": [], "graded": {}, "ledger_graded": 0}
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
    # grade: the in-window games just captured, and any started game still holding ungraded rows
    started = [r[0] for r in store.query("SELECT DISTINCT d.event_id FROM decisions d JOIN events e ON e.id=d.event_id WHERE d.environment=? AND d.run_id=? "
                                         "AND d.close_status IS NULL AND d.market IN ('h2h','spreads','totals') AND e.commence<=?", (ENV, RUN, now.isoformat()))]
    eids = sorted(set(targets) | set(started))
    out["graded"] = grade_decisions(store, eids, now, window_min, settings)
    for eid in targets:
        ev = store.get_event(eid)                 # the commence time as the provider now reports it
        if ev:
            out["ledger_graded"] += grade_ledger(store, ev, now, window_min)
    return out


def loop(store: Store, settings, api, every_min: float, **kw) -> None:
    while True:
        r = run_pass(store, settings, api, **kw)
        print(format_pass(r), flush=True)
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
        lines.append(f"  fetched {r['fetched']} call(s), saved {r['quotes_saved']} new quotes; decisions graded {r['graded']}; ledger rows graded {r['ledger_graded']}"
                     + (f"; credits remaining {r['remaining_after']}" if r.get("remaining_after") is not None else ""))
    for s in r["skipped"]:
        lines.append(f"  skipped: {s}")
    return "\n".join(lines)
