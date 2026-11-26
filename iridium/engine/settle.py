"""
Settlement: an explicit, idempotent job. Reading a page never grades anything.

  settle_all(store, settings, environment)
    1. close-grade ledger rows whose games have started (qualified close only),
    2. result-grade ledger rows and decisions whose games have final scores,
    3. settle pending journal entries that are tied to a stored game,
    4. write one row to `settlements` so the UI can show "last settled at".

Every step is safe to re-run: graded rows are skipped, results never change
once written (corrections are separate, audited edits).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .. import sports
from ..config import Settings
from ..data.store import Store
from ..markets import view as mview
from ..models import utcnow
from ..signals.ledger import Ledger, grade_side


def settle_all(store: Store, settings: Settings, environment: str, now: Optional[datetime] = None, note: str = "") -> Dict[str, int]:
    now = now or utcnow()
    ledger = Ledger(store, environment=environment, close_window_min=float(getattr(settings, "close_window_min", 180.0)))
    n_close = n_res = 0
    for eid in ledger.ungraded_events():
        ev = store.get_event(eid)
        if not ev:
            continue
        spec = sports.get(ev.sport)
        if ev.commence <= now:
            history = store.snapshots(eid)
            before = [s for s in history if s.ts <= ev.commence]
            if before:
                vs = mview.all_markets(before[-1], settings.devig_method, spec.three_way)
                close = {m: {side: ov.fair for side, ov in mv.outcomes.items() if ov.fair is not None and ov.fair_source == "pinnacle"} for m, mv in vs.items()}
                points = {m: {side: ov.point for side, ov in mv.outcomes.items()} for m, mv in vs.items()}
                n_close += ledger.grade_close(eid, close, points, ev.sport, close_ts=before[-1].ts, commence=ev.commence)
            else:
                ledger.grade_close(eid, {}, None, ev.sport, close_ts=None, commence=ev.commence)
            res = store.get_result(eid)
            if res:
                n_res += ledger.grade_result(eid, ev.home, ev.away, res[0], res[1], spec.three_way, result_version=store.result_version(eid))
    n_dec = settle_decisions(store, environment)
    if environment == "live":                     # close-grade started decisions (60-min pre-registered window); never fetches
        from . import close_capture as cc
        started = [r[0] for r in store.query("SELECT DISTINCT d.event_id FROM decisions d JOIN events e ON e.id=d.event_id WHERE d.environment='live' AND d.run_id='live' "
                                             "AND d.close_status IS NULL AND d.market IN ('h2h','spreads','totals') AND e.commence<=?", (now.isoformat(),))]
        cc.grade_decisions(store, started, now, cc.WINDOW_MIN_DEFAULT, settings)
    from . import paper as paper_mod
    paper_mod.settle(store, environment)
    from ..journal import Journal
    n_j = Journal(store).settle_from_results(environment)
    unresolved = unresolved_items(store, environment, now)
    store.meta_set(f"settlement:{environment}:unresolved", json.dumps(unresolved, default=str))
    store.execute("INSERT INTO settlements(ran_at,environment,graded_close,graded_results,journal_settled,decisions_settled,note) VALUES(?,?,?,?,?,?,?)",
                  (now.isoformat(), environment, n_close, n_res, n_j, n_dec, (note + f"; unresolved {unresolved['n']}") if unresolved["n"] else note))
    return {"graded_close": n_close, "graded_results": n_res, "journal_settled": n_j, "decisions_settled": n_dec, "ran_at": now.isoformat(), "unresolved": unresolved}


GAME_OVER_HOURS = 4.0          # a game this long past its start should have a final score
PROVIDER_SCORES_DAYS = 3       # the Odds API scores endpoint reaches back at most 3 days


def unresolved_items(store: Store, environment: str, now: Optional[datetime] = None) -> Dict[str, object]:
    """Pending journal bets, open paper orders and ungraded decisions whose game should be over but has no final score,
    each with an explicit state: `awaiting_score` (the next scan can still fetch it) or `score_unavailable` (older than the
    provider reaches; needs an audited manual settlement or a manual score)."""
    now = now or utcnow()
    from ..models import parse_iso
    out: Dict[str, object] = {"n": 0, "journal": [], "paper": [], "decisions": 0, "as_of": now.isoformat(),
                              "states": {"awaiting_score": "the game is over but no final score has arrived yet; the next scan fetches scores up to 3 days back",
                                         "score_unavailable": "older than the provider's 3-day score window; settle the bet manually (every manual settlement is recorded in the correction history) or enter the score"}}
    def state(commence: datetime) -> Optional[str]:
        age_h = (now - commence).total_seconds() / 3600.0
        if age_h < GAME_OVER_HOURS:
            return None
        return "score_unavailable" if age_h > PROVIDER_SCORES_DAYS * 24 else "awaiting_score"
    try:
        for r in store.query("SELECT j.id, j.event_id, j.event_label, j.selection_key, j.stake, e.commence FROM journal j JOIN events e ON e.id=j.event_id LEFT JOIN results r ON r.event_id=e.id "
                             "WHERE j.result='PENDING' AND j.environment=? AND j.market<>'prop' AND r.event_id IS NULL", (environment,)):
            st = state(parse_iso(r["commence"]))
            if st:
                out["journal"].append({"id": r["id"], "event_id": r["event_id"], "label": r["event_label"], "selection_key": r["selection_key"], "stake": r["stake"], "commence": r["commence"], "state": st})
        for r in store.query("SELECT p.id, p.event_id, p.selection_key, p.stake, e.commence FROM paper_orders p JOIN events e ON e.id=p.event_id LEFT JOIN results r ON r.event_id=e.id "
                             "WHERE p.status='open' AND p.environment=? AND p.run_id=? AND r.event_id IS NULL", (environment, environment)):
            st = state(parse_iso(r["commence"]))
            if st:
                out["paper"].append({"id": r["id"], "event_id": r["event_id"], "selection_key": r["selection_key"], "stake": r["stake"], "commence": r["commence"], "state": st})
        out["decisions"] = int(store.query("SELECT COUNT(*) FROM decisions d JOIN events e ON e.id=d.event_id LEFT JOIN results r ON r.event_id=e.id WHERE d.result IS NULL AND d.environment=? AND r.event_id IS NULL AND e.commence<?",
                                           (environment, (now - timedelta(hours=GAME_OVER_HOURS)).isoformat()))[0][0])
    except Exception:
        pass
    out["n"] = len(out["journal"]) + len(out["paper"])
    return out


def settle_decisions(store: Store, environment: str, run_id: Optional[str] = None) -> int:
    """Result-grade decision snapshots (recommendations) once a final score exists. Never rewrites a graded row."""
    rows = store.query("SELECT id, event_id, market, side, point FROM decisions WHERE environment=? AND run_id=? AND result IS NULL", (environment, run_id or environment))
    n = 0
    for r in rows:
        res = store.get_result(r["event_id"])
        ev = store.get_event(r["event_id"])
        if not res or not ev:
            continue
        spec = sports.get(ev.sport)
        g = grade_side(r["market"], r["side"], r["point"], ev.home, ev.away, res[0], res[1], spec.three_way)
        if g:
            store.execute("UPDATE decisions SET result=?, settled_at=?, result_version=? WHERE id=?", (g, utcnow().isoformat(), store.result_version(r["event_id"]), r["id"]))
            n += 1
    return n


def regrade_event(store: Store, settings: Settings, event_id: str, note: str = "corrected score") -> Dict[str, object]:
    """Audited re-grade after a score correction: every ledger row, decision, paper order and journal entry graded under
    an older result version is graded again under the current one; the previous outcome and P&L are kept in the audit."""
    import json
    ev = store.get_event(event_id)
    res = store.get_result(event_id)
    version = store.result_version(event_id)
    if not ev or not res or not version:
        return {"event_id": event_id, "regraded": 0, "note": "no final score"}
    spec = sports.get(ev.sport)
    changes: List[Dict[str, object]] = []
    for env in ("live", "demo"):
        led = Ledger(store, env, float(getattr(settings, "close_window_min", 180.0)))
        for rid in led.events_graded_under_other_result_version(event_id, version):
            old = store.query("SELECT result FROM signal_ledger WHERE id=?", (rid,))[0][0]
            changes.append({"table": "signal_ledger", "id": rid, "old": old})
        led.grade_result(event_id, ev.home, ev.away, res[0], res[1], spec.three_way, result_version=version, regrade=True)
        for r in store.query("SELECT id, market, side, point, result, stake, decimal FROM decisions WHERE event_id=? AND environment=? AND result IS NOT NULL AND COALESCE(result_version,1)<>?", (event_id, env, version)):
            g = grade_side(r["market"], r["side"], r["point"], ev.home, ev.away, res[0], res[1], spec.three_way)
            if g:
                changes.append({"table": "decisions", "id": r["id"], "old": r["result"], "new": g})
                store.execute("UPDATE decisions SET result=?, settled_at=?, result_version=? WHERE id=?", (g, utcnow().isoformat(), version, r["id"]))
        from . import paper as paper_mod
        for r in store.query("SELECT id, result, profit FROM paper_orders WHERE event_id=? AND environment=? AND result IS NOT NULL AND COALESCE(result_version,1)<>?", (event_id, env, version)):
            changes.append({"table": "paper_orders", "id": r["id"], "old": r["result"], "old_profit": r["profit"]})
        paper_mod.settle(store, env, regrade=True)
    from ..journal import Journal
    j = Journal(store)
    for row in j.entries(limit=5000):
        if row.get("event_id") != event_id or row["market"] == "prop" or row["result"] not in ("WIN", "LOSS", "PUSH"):
            continue
        g = grade_side(row["market"], row["side"], row.get("point"), ev.home, ev.away, res[0], res[1], spec.three_way)
        if g and g != row["result"]:
            changes.append({"table": "journal", "id": row["id"], "old": row["result"], "old_profit": row["profit"], "new": g})
            j.settle(row["id"], g, by="result_feed", note=f"{note}: final score {res[0]:g}-{res[1]:g} (result v{version})")
    store.execute("INSERT INTO settlements(ran_at,environment,graded_close,graded_results,journal_settled,decisions_settled,note) VALUES(?,?,?,?,?,?,?)",
                  (utcnow().isoformat(), "regrade", 0, len([c for c in changes if c["table"] == "signal_ledger"]), len([c for c in changes if c["table"] == "journal"]),
                   len([c for c in changes if c["table"] == "decisions"]), json.dumps({"event_id": event_id, "result_version": version, "note": note, "changes": changes}, default=str)))
    return {"event_id": event_id, "result_version": version, "regraded": len(changes), "changes": changes}


def last_settlement(store: Store, environment: Optional[str] = None) -> Optional[Dict[str, object]]:
    q, args = "SELECT * FROM settlements", []
    if environment:
        q += " WHERE environment=?"
        args.append(environment)
    q += " ORDER BY id DESC LIMIT 1"
    rows = store.query(q, args)
    return dict(rows[0]) if rows else None
