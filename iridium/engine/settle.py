"""
Settlement: an explicit, idempotent job. Reading a page never grades anything.

  settle_all(store, settings, environment)
    1. close-grade ledger rows whose games have started (qualified close only),
    2. result-grade ledger rows and decisions whose games have final scores,
    3. settle pending journal entries that are tied to a stored game,
    4. grade player props from official stats by each venue's rule (engine/propgrade.py),
    5. write one row to `settlements` so the UI can show "last settled at".

Every step is safe to re-run: graded rows are skipped, results never change
once written (corrections are separate, audited edits).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .. import sports
from ..config import Settings
from ..data.store import Store
from ..markets import view as mview
from ..models import utcnow
from ..signals.ledger import Ledger, grade_side


def settle_all(store: Store, settings: Settings, environment: str, now: Optional[datetime] = None, note: str = "", prop_sources: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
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
        cc.grade_decisions(store, cc.started_unfinal_events(store, now), now, settings)
    from . import paper as paper_mod
    paper_mod.settle(store, environment)
    from ..journal import Journal
    n_j = Journal(store).settle_from_results(environment)
    # 5. player props: official stats (versioned) and one grade per proposition per venue, by that venue's rule. Idempotent;
    #    a stat source that fails or is not licensed leaves the props pending and never stops the rest of settlement.
    props = {"prop_results": 0, "props_changed": 0, "props_graded": 0, "props_pending": 0, "journal_props_settled": 0}
    try:
        from . import propgrade
        props = propgrade.settle(store, settings, environment, now, sources=prop_sources)
    except Exception as e:      # noqa: BLE001
        import logging
        logging.getLogger("iridium.settle").warning("prop grading failed: %s", e)
    unresolved = unresolved_items(store, environment, now)
    store.meta_set(f"settlement:{environment}:unresolved", json.dumps(unresolved, default=str))
    store.execute("INSERT INTO settlements(ran_at,environment,graded_close,graded_results,journal_settled,decisions_settled,note,props_graded,props_pending) VALUES(?,?,?,?,?,?,?,?,?)",
                  (now.isoformat(), environment, n_close, n_res, n_j + props["journal_props_settled"], n_dec, (note + f"; unresolved {unresolved['n']}") if unresolved["n"] else note,
                   props["props_graded"], props["props_pending"]))
    return {"graded_close": n_close, "graded_results": n_res, "journal_settled": n_j + props["journal_props_settled"], "decisions_settled": n_dec, "ran_at": now.isoformat(),
            "unresolved": unresolved, **props}


GAME_OVER_HOURS = 4.0          # a game this long past its start should have a final score
PROVIDER_SCORES_DAYS = 3       # the Odds API scores endpoint reaches back at most 3 days


def unresolved_items(store: Store, environment: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Pending journal bets, open paper orders and ungraded decisions whose game should be over but has no final score,
    each with an explicit state: `awaiting_score` (the next scan can still fetch it) or `score_unavailable` (older than the
    provider reaches; needs an audited manual settlement or a manual score)."""
    now = now or utcnow()
    from ..models import parse_iso
    out: Dict[str, Any] = {"n": 0, "journal": [], "paper": [], "decisions": 0, "as_of": now.isoformat(),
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
    try:
        # a non-prop bet still pending although its game has a final score is held: a tie at a contract venue with no tie rule on record
        out["held"] = [{"id": r["id"], "event_id": r["event_id"], "label": r["event_label"], "venue": r["venue"], "stake": r["stake"], "state": "tie_rule_unknown"}
                       for r in store.query("SELECT j.id, j.event_id, j.event_label, j.venue, j.stake FROM journal j JOIN results r ON r.event_id=j.event_id "
                                            "WHERE j.result='PENDING' AND j.environment=? AND j.market<>'prop'", (environment,))]
    except Exception:
        out["held"] = None
    out["states"]["tie_rule_unknown"] = "the game ended level and this venue's contract has no tie rule on record; settle the bet by hand from the venue's own statement"
    out["states"]["protected_unknown"] = "the venue offered a Protected contract on this proposition and the bet does not say which was bought; settle it by hand"
    try:
        out["tie_review"] = tie_review(store, environment)
    except Exception:
        out["tie_review"] = None                                 # unread, not "nothing to review"
    try:
        from .propgrade import protected_review
        out["protected_review"] = protected_review(store, environment)
    except Exception:
        out["protected_review"] = None
    return out


def by_tie_rule(grade: Optional[str], tie_rule: Optional[str], venue: Optional[str]) -> Optional[str]:
    """A tie at a venue contract is settled by the contract's own declared rule, not the sportsbook refund (paper.settle does
    the same). None = the venue is a contract venue and its rule was not recorded: the row is left for the user, not guessed."""
    from ..markets import PREDICTION_MARKETS
    if grade != "PUSH":
        return grade
    if tie_rule in ("loss", "win"):
        return tie_rule.upper()
    if (venue or "").lower() in PREDICTION_MARKETS and tie_rule not in ("push", "half"):
        return None
    return "PUSH"


def _payload_tie_rule(payload: Any, venue: Optional[str]) -> Optional[str]:
    try:
        best = (json.loads(payload) if isinstance(payload, str) else (payload or {})).get("best_venue") or {}
    except (ValueError, AttributeError):
        return None
    return best.get("tie_rule") if (best.get("venue") or "").lower() == (venue or "").lower() else None


def tie_review(store: Store, environment: str) -> Dict[str, Any]:
    """Rows settled PUSH at a contract venue before ties were graded by the venue's rule. Listed for review, never rewritten."""
    from ..markets import PREDICTION_MARKETS
    from ..journal import Journal
    j = Journal(store)
    # reviewed: a refund at a contract venue, unless the rule on record says a tie there is not a loss or a win
    at_venue = lambda r, rule: (r["venue"] or "").lower() in PREDICTION_MARKETS and rule not in ("push", "half")
    cut = lambda r, *drop: {k: v for k, v in dict(r).items() if k not in drop}
    return {"journal": [cut(r, "quote_json", "decision_id") for r in store.query("SELECT id, event_id, event_label, venue, stake, settled_at, quote_json, decision_id FROM journal WHERE environment=? AND result='PUSH' AND market<>'prop'", (environment,))
                        if at_venue(r, j.tie_rule(dict(r)))],
            "decisions": [cut(r, "payload") for r in store.query("SELECT id, event_id, venue, stake, settled_at, payload FROM decisions WHERE environment=? AND result='PUSH'", (environment,))
                          if at_venue(r, _payload_tie_rule(r["payload"], r["venue"]))],
            "note": "Settled as a refund at a venue whose contract may pay a tie differently. Check each against the venue and correct it by hand if needed."}


def settle_decisions(store: Store, environment: str, run_id: Optional[str] = None) -> int:
    """Result-grade decision snapshots (recommendations) once a final score exists. Never rewrites a graded row."""
    rows = store.query("SELECT id, event_id, market, side, point, venue, payload FROM decisions WHERE environment=? AND run_id=? AND result IS NULL", (environment, run_id or environment))
    n = 0
    for r in rows:
        res = store.get_result(r["event_id"])
        ev = store.get_event(r["event_id"])
        if not res or not ev:
            continue
        spec = sports.get(ev.sport)
        g = by_tie_rule(grade_side(r["market"], r["side"], r["point"], ev.home, ev.away, res[0], res[1], spec.three_way), _payload_tie_rule(r["payload"], r["venue"]), r["venue"])
        if g:
            store.execute("UPDATE decisions SET result=?, settled_at=?, result_version=? WHERE id=?", (g, utcnow().isoformat(), store.result_version(r["event_id"]), r["id"]))
            n += 1
    return n


def regrade_event(store: Store, settings: Settings, event_id: str, note: str = "corrected score") -> Dict[str, Any]:
    """Audited re-grade after a score correction: every ledger row, decision, paper order and journal entry graded under
    an older result version is graded again under the current one; the previous outcome and P&L are kept in the audit."""
    import json
    ev = store.get_event(event_id)
    res = store.get_result(event_id)
    version = store.result_version(event_id)
    if not ev or not res or not version:
        return {"event_id": event_id, "regraded": 0, "note": "no final score"}
    spec = sports.get(ev.sport)
    changes: List[Dict[str, Any]] = []
    for env in ("live", "demo"):
        led = Ledger(store, env, float(getattr(settings, "close_window_min", 180.0)))
        for rid in led.events_graded_under_other_result_version(event_id, version):
            old = store.query("SELECT result FROM signal_ledger WHERE id=?", (rid,))[0][0]
            changes.append({"table": "signal_ledger", "id": rid, "old": old})
        led.grade_result(event_id, ev.home, ev.away, res[0], res[1], spec.three_way, result_version=version, regrade=True)
        for r in store.query("SELECT id, market, side, point, result, stake, decimal, venue, payload FROM decisions WHERE event_id=? AND environment=? AND result IS NOT NULL AND COALESCE(result_version,1)<>?", (event_id, env, version)):
            raw = grade_side(r["market"], r["side"], r["point"], ev.home, ev.away, res[0], res[1], spec.three_way)
            g = r["result"] if raw == r["result"] == "PUSH" else by_tie_rule(raw, _payload_tie_rule(r["payload"], r["venue"]), r["venue"])   # an old refund that is still a tie is not rewritten
            if g:
                changes.append({"table": "decisions", "id": r["id"], "old": r["result"], "new": g})
                store.execute("UPDATE decisions SET result=?, settled_at=?, result_version=? WHERE id=?", (g, utcnow().isoformat(), version, r["id"]))
        from . import paper as paper_mod
        for r in store.query("SELECT id, result, profit FROM paper_orders WHERE event_id=? AND environment=? AND result IS NOT NULL AND COALESCE(result_version,1)<>?", (event_id, env, version)):
            changes.append({"table": "paper_orders", "id": r["id"], "old": r["result"], "old_profit": r["profit"]})
        paper_mod.settle(store, env, regrade=True)
    from ..journal import Journal
    j = Journal(store)
    for row in j.entries(limit=None):
        if row.get("event_id") != event_id or row["market"] == "prop" or row["result"] not in ("WIN", "LOSS", "PUSH"):
            continue
        raw = grade_side(row["market"], row["side"], row.get("point"), ev.home, ev.away, res[0], res[1], spec.three_way)
        rule = j.tie_rule(row)
        g = row["result"] if raw == row["result"] == "PUSH" else by_tie_rule(raw, rule, row.get("venue"))
        if g is None:                                         # now a tie at a contract venue whose rule is not on record: said, not guessed
            changes.append({"table": "journal", "id": row["id"], "old": row["result"], "old_profit": row["profit"], "new": None, "note": "tie at a contract venue with no tie rule on record: left as it was, review by hand"})
        elif g != row["result"]:
            half = round(float(row["stake"] or 0) * (0.5 * float(row["odds_decimal"]) - 1.0), 2) if raw == "PUSH" and rule == "half" else None
            changes.append({"table": "journal", "id": row["id"], "old": row["result"], "old_profit": row["profit"], "new": g})
            j.settle(row["id"], g, profit=half, by="result_feed", note=f"{note}: final score {res[0]:g}-{res[1]:g} (result v{version})")
    store.execute("INSERT INTO settlements(ran_at,environment,graded_close,graded_results,journal_settled,decisions_settled,note) VALUES(?,?,?,?,?,?,?)",
                  (utcnow().isoformat(), "regrade", 0, len([c for c in changes if c["table"] == "signal_ledger"]), len([c for c in changes if c["table"] == "journal"]),
                   len([c for c in changes if c["table"] == "decisions"]), json.dumps({"event_id": event_id, "result_version": version, "note": note, "changes": changes}, default=str)))
    return {"event_id": event_id, "result_version": version, "regraded": len(changes), "changes": changes}


def last_settlement(store: Store, environment: Optional[str] = None) -> Optional[Dict[str, Any]]:
    q, args = "SELECT * FROM settlements", []
    if environment:
        q += " WHERE environment=?"
        args.append(environment)
    q += " ORDER BY id DESC LIMIT 1"
    rows = store.query(q, args)
    return dict(rows[0]) if rows else None
