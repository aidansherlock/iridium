"""
Paper orders: the board's recommendations as a ledger of UNIQUE simulated positions.

A scan writes a decision snapshot every time it prices a selection; three scans of the same game are
three observations of one idea, not three bets. The paper ledger applies an explicit entry policy:

    first_eligible/1   the first time a selection is eligible it becomes one open paper order at that
                       quote and that approved stake; later observations of the same selection in the
                       same run are ignored (UNIQUE(environment, run_id, selection_key)).

Orders settle from the versioned final score and keep the result version they were graded under.
Paper results are reported as unique orders and unique games, never as a count of observations.

`simulate()` is the chronological paper-trading replay of the whole price-evidence policy (signals ->
confluence -> eligibility -> freshness -> portfolio -> order -> settlement) on one clock: a game's result
only frees capital once the game could be over, so overlapping games share the same limits and nothing
after a decision's cutoff can reach it. It runs in its own replay run id and never touches live evidence.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .. import sports
from ..config import Settings
from ..data.store import Store
from ..markets import book_class, settlement
from ..markets import view as mview
from ..models import Pick, utcnow
from ..signals import market as market_signals
from ..signals import scoring
from ..signals.ledger import Ledger, grade_side
from ..signals.pinnacle import PinnacleSignalEngine

ENTRY_POLICY = "first_eligible/1"


def price_inputs(v, settings: Optional[Settings] = None) -> Dict[str, Optional[float]]:
    """The raw inputs behind an order's fee-inclusive decimal, so the fee can be recomputed later from the venue schedule:
    sportsbook = the quoted decimal and no fee; prediction venue = average fill price, contracts filled, the fee rate the fee
    was actually computed at (Kalshi's series multiplier is already inside the rate), multiplier 1, and the order's fee."""
    if book_class(v.venue) != "prediction" or v.raw_price is None:
        return {"open_price_raw": v.decimal, "contracts": None, "fee_rate": 0.0, "fee_multiplier": None, "venue_fee": 0.0}
    rate = v.fee_rate
    if rate is None and settings is not None:
        rate = {"kalshi": settings.kalshi_fee_rate, "polymarket": settings.polymarket_fee_rate, "polymarket_us": settings.polymarket_us_fee_rate}.get(v.venue)
    return {"open_price_raw": v.raw_price, "contracts": v.fill_qty, "fee_rate": rate, "fee_multiplier": 1.0, "venue_fee": v.fee}


def place_from_board(store: Store, environment: str, run_id: str, scan_id: Optional[int], picks: List[Pick], policy_version: str,
                     settings: Optional[Settings] = None) -> int:
    n = 0
    for p in picks:
        if p.eligibility not in ("eligible", "research_only") or p.stake <= 0 or p.best_venue is None:
            continue
        v = p.best_venue
        raw = price_inputs(v, settings)
        rows = store.execute(
            "INSERT OR IGNORE INTO paper_orders(created,environment,run_id,policy_version,scan_id,decision_id,sport,event_id,selection_key,market,side,point,venue,decimal,stake,quote_source_ts,quote_captured_ts,entry_policy,status,tie_rule,"
            "open_price_raw,contracts,fee_rate,fee_multiplier,venue_fee,commence_at_open) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'open',?,?,?,?,?,?,?)",
            (utcnow().isoformat(), environment, run_id, policy_version, scan_id, p.decision_id, p.event.sport, p.event.id, p.selection, p.market, p.side, p.point,
             v.venue, v.decimal, p.stake, v.source_ts.isoformat() if v.source_ts else None, v.captured_ts.isoformat() if v.captured_ts else None, ENTRY_POLICY, v.tie_rule,
             raw["open_price_raw"], raw["contracts"], raw["fee_rate"], raw["fee_multiplier"], raw["venue_fee"], p.event.commence.isoformat() if p.event.commence else None))
        n += int(store.query("SELECT changes()")[0][0])
    return n


def settle(store: Store, environment: str, run_id: Optional[str] = None, regrade: bool = False, event_ids: Optional[List[str]] = None) -> int:
    """Settle open paper orders from the versioned final score. `event_ids` restricts settlement to those games (the replay
    uses it so a result is only applied once the game could have been over)."""
    run_id = run_id or environment
    rows = store.query("SELECT id, event_id, market, side, point, decimal, stake, result, result_version, tie_rule FROM paper_orders WHERE environment=? AND run_id=? AND (status='open' OR ?=1)",
                       (environment, run_id, 1 if regrade else 0))
    n = 0
    for r in rows:
        if event_ids is not None and r["event_id"] not in event_ids:
            continue
        res = store.get_result(r["event_id"])
        ev = store.get_event(r["event_id"])
        if not res or not ev:
            continue
        version = store.result_version(r["event_id"])
        if r["result"] is not None and (r["result_version"] or 1) == (version or 1):
            continue
        g = grade_side(r["market"], r["side"], r["point"], ev.home, ev.away, res[0], res[1], sports.get(ev.sport).three_way)
        if not g:
            continue
        profit = round(r["stake"] * (r["decimal"] - 1.0), 2) if g == "WIN" else (round(-r["stake"], 2) if g == "LOSS" else 0.0)
        if g == "PUSH" and r["tie_rule"] in ("loss", "win", "half"):      # a venue contract settles by ITS declared tie rule, not the sportsbook push
            g = {"loss": "LOSS", "win": "WIN", "half": "PUSH"}[r["tie_rule"]]
            profit = {"LOSS": round(-r["stake"], 2), "WIN": round(r["stake"] * (r["decimal"] - 1.0), 2), "PUSH": round(r["stake"] * (0.5 * r["decimal"] - 1.0), 2)}[g]
        store.execute("UPDATE paper_orders SET status='settled', result=?, profit=?, settled_at=?, result_version=? WHERE id=?", (g, profit, utcnow().isoformat(), version, r["id"]))
        n += 1
    return n


def report(store: Store, environment: str, run_id: Optional[str] = None, sport: Optional[str] = None, limit: int = 200) -> Dict[str, Any]:
    run_id = run_id or environment
    q, args = "SELECT * FROM paper_orders WHERE environment=? AND run_id=?", [environment, run_id]
    if sport:
        q += " AND sport=?"
        args.append(sport)
    rows = [dict(r) for r in store.query(q + " ORDER BY id DESC", args)]
    settled = [r for r in rows if r["result"] in ("WIN", "LOSS", "PUSH")]
    wins = sum(1 for r in settled if r["result"] == "WIN")
    losses = sum(1 for r in settled if r["result"] == "LOSS")
    profit = sum(float(r["profit"] or 0) for r in settled)
    staked = sum(float(r["stake"] or 0) for r in settled)
    peak = run = dd = 0.0
    for r in sorted(settled, key=lambda x: x["settled_at"] or ""):
        run += float(r["profit"] or 0)
        peak = max(peak, run)
        dd = max(dd, peak - run)
    opened = sorted(r["created"] for r in rows if r["created"])
    return {"environment": environment, "run_id": run_id, "entry_policy": ENTRY_POLICY, "orders": len(rows), "games": len({r["event_id"] for r in rows}), "first_order": (opened[0] if opened else None), "last_order": (opened[-1] if opened else None),
            "settled": len(settled), "wins": wins, "losses": losses, "pushes": sum(1 for r in settled if r["result"] == "PUSH"),
            "win_rate": (wins / (wins + losses)) if (wins + losses) else None, "profit": round(profit, 2), "staked": round(staked, 2),
            "roi": (profit / staked) if staked else None, "max_drawdown": round(dd, 2), "open": sum(1 for r in rows if r["status"] == "open"),
            "rows": rows[:limit], "clv": close_report(store, environment, run_id, sport),
            "note": "Unique paper orders under the entry policy: one order per selection the first time it is eligible, at the quoted price and the approved stake. Repeated scans never add fills. Not your bets."}


CLV_CI_MIN_N = 30           # below this many qualified closes the interval is not reported
CLV_BOOT_RESAMPLES = 2000
CLV_BOOT_SEED = 20261125


def close_report(store: Store, environment: str, run_id: Optional[str] = None, sport: Optional[str] = None) -> Dict[str, Any]:
    """CLV vs the close for paper orders, read from each order's linked decision. Only close_status='qualified' counts
    (the same meaning the signal ledger uses); orders without a linked decision or a qualified close stay unknown."""
    run_id = run_id or environment
    q = ("SELECT p.id, p.venue, p.sport AS p_sport, p.market, d.clv_points, d.close_status FROM paper_orders p LEFT JOIN decisions d ON d.id = p.decision_id "
         "WHERE p.environment=? AND p.run_id=?")
    args: List[object] = [environment, run_id]
    if sport:
        q += " AND p.sport=?"
        args.append(sport)
    rows = store.query(q, args)
    # an order at a venue that settles by another rule than the close (markets/settlement.py) is not a comparison: counted apart
    apart = [r for r in rows if not settlement.comparable(r["venue"] or "", r["p_sport"] or "", r["market"] or "")]
    xs = sorted(float(r["clv_points"]) for r in rows if r not in apart and r["close_status"] == "qualified" and r["clv_points"] is not None)
    n = len(xs)
    out: Dict[str, Any] = {"n_orders": len(rows), "n_not_comparable": len(apart), "n_with_qualified_close": n, "mean_clv_points": None, "median_clv_points": None,
                              "beat_close_share": None, "ci95": None, "ci95_status": "not enough data", "ci_min_n": CLV_CI_MIN_N}
    if not n:
        return out
    mean = sum(xs) / n
    out["mean_clv_points"] = round(mean, 6)
    out["median_clv_points"] = round(xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0, 6)
    out["beat_close_share"] = round(sum(1 for x in xs if x > 0) / n, 4)
    if n >= CLV_CI_MIN_N:
        import random
        rng = random.Random(CLV_BOOT_SEED)
        means = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(CLV_BOOT_RESAMPLES))
        out["ci95"] = [round(means[int(0.025 * CLV_BOOT_RESAMPLES)], 6), round(means[int(0.975 * CLV_BOOT_RESAMPLES) - 1], 6)]
        out["ci95_status"] = "ok"
    return out


# ------------------------------------------------------------------ chronological replay of the whole policy
SETTLE_LAG_HOURS = 3.5      # a result becomes available this long after the start; until then the stake stays open capital


def simulate(store: Store, settings: Settings, environment: str, run_id: str, hours_before: float = 3.0, sport: Optional[str] = None,
             now: Optional[datetime] = None, settle_lag_hours: float = SETTLE_LAG_HOURS) -> Dict[str, Any]:
    """Replay the policy on ONE clock. Every game yields two moments: its decision cutoff (start minus `hours_before`) and
    its settlement (start plus `settle_lag_hours`). The moments are walked in time order, so at each decision only games
    that could already be over have freed their capital; overlapping games share the same exposure limits, and a result
    can never reach an allocation made before the game ended."""
    from . import board as board_mod
    from . import portfolio as portfolio_mod
    events = sorted(store.events(sport=sport, until=now or utcnow()), key=lambda e: e.commence)
    ledger = Ledger(store, environment=environment, close_window_min=float(getattr(settings, "close_window_min", 180.0)), run_id=run_id)
    excluded: Dict[str, int] = {}
    n_ev = 0
    timeline = []                                       # (moment, order, event) with order 1 = settle before 2 = decide at the same moment
    for ev in events:
        if ev.environment == "replay" or (environment == "demo" and ev.environment != "demo") or (environment == "replay" and ev.environment != "live"):
            excluded["other_environment"] = excluded.get("other_environment", 0) + 1
            continue
        if not store.get_result(ev.id):
            excluded["no_result"] = excluded.get("no_result", 0) + 1
            continue
        timeline.append((ev.commence - timedelta(hours=hours_before), 2, ev))
        timeline.append((ev.commence + timedelta(hours=settle_lag_hours), 1, ev))
    timeline.sort(key=lambda t: (t[0], t[1], t[2].id))
    for moment, kind, ev in timeline:
        spec = sports.get(ev.sport)
        history = store.snapshots(ev.id)
        if kind == 1:                                   # settlement: the score is known from this moment on
            res = store.get_result(ev.id)
            before = [s for s in history if s.ts <= ev.commence]
            if before:
                vs_close = mview.all_markets(before[-1], settings.devig_method, spec.three_way)
                close = {m: {side: ov.fair for side, ov in mv.outcomes.items() if ov.fair is not None and ov.fair_source == "pinnacle"} for m, mv in vs_close.items()}
                points = {m: {side: ov.point for side, ov in mv.outcomes.items()} for m, mv in vs_close.items()}
                ledger.grade_close(ev.id, close, points, ev.sport, close_ts=before[-1].ts, commence=ev.commence)
            if res:                                     # always true here: an event without a result never enters the timeline
                ledger.grade_result(ev.id, ev.home, ev.away, res[0], res[1], spec.three_way, result_version=store.result_version(ev.id))
            settle(store, environment, run_id, event_ids=[ev.id])
            continue
        cutoff = moment
        asof = [s for s in history if s.ts <= cutoff]
        if len(asof) < 2:
            excluded["insufficient_history"] = excluded.get("insufficient_history", 0) + 1
            continue
        latest = asof[-1]
        views = mview.all_markets(latest, settings.devig_method, spec.three_way)
        sigs = PinnacleSignalEngine(spec, ledger.multiplier_as_of(cutoff), settings.devig_method).evaluate(asof, cutoff)
        sigs += market_signals.evaluate(spec, latest, settings.devig_method, cutoff, settings)
        for s_ in sigs:
            sig_mv = views.get(s_.market)
            ov = sig_mv.outcomes.get(s_.side) if sig_mv else None
            ledger.log(s_, ev.commence, ov.fair if ov else None, ov.best.decimal if ov and ov.best else None)
        for s_ in sigs:
            if s_.point is None and s_.market in ("spreads", "totals") and s_.market in views and s_.side in views[s_.market].outcomes:
                s_.point = views[s_.market].outcomes[s_.side].point
        confs = scoring.evaluate_all(sigs, require_pinnacle=True)
        picks = board_mod.build_picks(ev, spec, views, confs, sigs, settings, None, cutoff, "live")
        for p in picks:                                   # replay decisions are never "live" recommendations
            p.policy_version = board_mod.POLICY_VERSION + "+replay"
        exposure = _run_exposure(store, environment, run_id)      # only orders still open on this clock tie up capital
        board = board_mod.assemble(picks, settings, exposure)
        place_from_board(store, environment, run_id, None, board.picks, board.policy_version)
        n_ev += 1
    out = report(store, environment, run_id, sport)
    out.update({"events": n_ev, "excluded": excluded, "hours_before": hours_before, "settle_lag_hours": settle_lag_hours,
                "scope": "chronological paper-trading replay of the price-evidence policy (Pinnacle and market signals, confluence, eligibility, freshness, portfolio limits, entry policy) on one clock: decisions at start minus hours_before, settlements at start plus settle_lag_hours; stats-based evidence is not replayed",
                "signals": ledger.overall(sport)})
    return out


def _run_exposure(store: Store, environment: str, run_id: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"total": 0.0, "by_event": {}, "by_team": {}, "by_venue": {}, "n": 0}
    for r in store.query("SELECT event_id, side, venue, stake, market FROM paper_orders WHERE status='open' AND environment=? AND run_id=?", (environment, run_id)):
        st = float(r["stake"] or 0)
        out["total"] += st
        out["n"] += 1
        out["by_event"][r["event_id"]] = out["by_event"].get(r["event_id"], 0.0) + st
        if r["market"] in ("h2h", "spreads"):
            out["by_team"][r["side"]] = out["by_team"].get(r["side"], 0.0) + st
        out["by_venue"][r["venue"]] = out["by_venue"].get(r["venue"], 0.0) + st
    return out
