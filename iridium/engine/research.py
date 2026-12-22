"""
Advanced research on the record Iridium already keeps. Nothing here changes a stake.

calibration()  Every decision snapshot stores two decision-time probabilities for the same selection: the
               market reference (Pinnacle, vig removed) and the experimental model. Once the game is graded,
               both are scored against the outcome: Brier score, log loss, and a reliability table (ten bins:
               predicted vs observed frequency with a Wilson range). Games are split CHRONOLOGICALLY and by
               game: the earliest 70% of games by start time are the "train" period, the last 30% the untouched
               holdout. The model is only ever promotable if, on the holdout, it beats the market baseline on log
               loss with at least MIN_PROMOTION_N decided games. Nothing in the stake path reads a model probability.
execution()    Your journal against the decisions it came from: modelled price vs placed price (drift), suggested
               vs actual stake (fill ratio), and wager CLV measured at the EXACT contract and the price you took,
               kept apart from signal movement. Positive CLV supports an evaluation; it does not promise profit.
portfolio()    Open risk by event, team and venue, capital tied up, and conservative stress scenarios: what the
               bankroll loses if every bet on one team (or one game) loses together.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ..data.store import Store
from ..models import utcnow

MIN_PROMOTION_N = 200
BINS = 10


def _wilson(k: int, n: int, z: float = 1.96) -> Optional[Dict[str, float]]:
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return {"lo": round(max(0.0, centre - half), 4), "hi": round(min(1.0, centre + half), 4)}


def _score(rows: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    pts = [(float(r[key]), 1.0 if r["result"] == "WIN" else 0.0) for r in rows if r.get(key) is not None]
    n = len(pts)
    if not n:
        return {"n": 0, "brier": None, "log_loss": None, "bins": []}
    brier = sum((p - y) ** 2 for p, y in pts) / n
    eps = 1e-6
    ll = -sum(y * math.log(max(eps, p)) + (1 - y) * math.log(max(eps, 1 - p)) for p, y in pts) / n
    bins = []
    for i in range(BINS):
        lo, hi = i / BINS, (i + 1) / BINS
        sub = [(p, y) for p, y in pts if lo <= p < hi or (i == BINS - 1 and p == 1.0)]
        if not sub:
            continue
        k = int(sum(y for _p, y in sub))
        bins.append({"lo": lo, "hi": hi, "n": len(sub), "predicted": round(sum(p for p, _y in sub) / len(sub), 4), "observed": round(k / len(sub), 4), "interval": _wilson(k, len(sub))})
    return {"n": n, "brier": round(brier, 4), "log_loss": round(ll, 4), "bins": bins}


OBSERVATION_UNIT = ("one selection in one game: the last decision snapshot written before the start that carried both a decision-time "
                    "model probability and a market reference for the same selection")
HORIZON = "decision time to the graded final result (WIN or LOSS); pushes are not scored"


def _paired(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One observation per selection per game: the latest decision before the start with BOTH probabilities present.
    Repeated scans of the same selection never add observations."""
    last: Dict[Any, Dict[str, Any]] = {}
    for r in rows:                                    # rows arrive ordered by created, so the last write wins
        if r.get("fair_prob") is None or r.get("model_prob") is None:
            continue
        last[(r["event_id"], r.get("selection_key") or (r.get("market"), r.get("side"), r.get("point")))] = r
    return list(last.values())


def _holdout_key(environment: str, run_id: str) -> str:
    return f"calibration_holdout:{environment}:{run_id}"


def frozen_holdout(store: Store, environment: str, run_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    raw = store.meta_get(_holdout_key(environment, run_id or environment))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _decided_games(store: Store, environment: str, run_id: str) -> Dict[str, str]:
    """event_id -> start time for every decided game with a paired observation, in this environment and run."""
    rows = [dict(r) for r in store.query("SELECT event_id, selection_key, market, side, point, created, fair_prob, model_prob FROM decisions WHERE environment=? AND run_id=? AND result IN ('WIN','LOSS') ORDER BY created", (environment, run_id))]
    starts: Dict[str, str] = {}
    for r in _paired(rows):
        if r["event_id"] not in starts:
            ev = store.get_event(r["event_id"])
            starts[r["event_id"]] = ev.commence.isoformat() if ev else r["created"]
    return starts


def freeze_holdout(store: Store, environment: str, run_id: Optional[str] = None, holdout_share: float = 0.3) -> Dict[str, Any]:
    """Freeze the chronological train/holdout split over the decided games on record today. The frozen set is versioned
    and never moves: later games are reported as unassigned until the next deliberate freeze."""
    run_id = run_id or environment
    starts = _decided_games(store, environment, run_id)
    games = sorted(starts, key=lambda e: starts[e])
    cut = int(round(len(games) * (1.0 - holdout_share)))
    prev = frozen_holdout(store, environment, run_id)
    frozen = {"version": (int(prev["version"]) + 1) if prev else 1, "frozen_at": utcnow().isoformat(), "rule": f"chronological by game start; earliest {int((1 - holdout_share) * 100)}% of decided games train, last {int(holdout_share * 100)}% holdout",
              "train_games": games[:cut], "holdout_games": games[cut:], "last_start": (starts[games[-1]] if games else None)}
    store.meta_set(_holdout_key(environment, run_id), json.dumps(frozen))
    return frozen


def calibration(store: Store, environment: str, sport: Optional[str] = None, market: Optional[str] = None, run_id: Optional[str] = None) -> Dict[str, Any]:
    run_id = run_id or environment
    q = "SELECT event_id, selection_key, sport, market, side, point, created, fair_prob, model_prob, result, policy_version FROM decisions WHERE environment=? AND run_id=? AND result IN ('WIN','LOSS')"
    args: List[Any] = [environment, run_id]
    if sport:
        q += " AND sport=?"
        args.append(sport)
    if market:
        q += " AND market=?"
        args.append(market)
    raw = [dict(r) for r in store.query(q + " ORDER BY created", args)]
    rows = _paired(raw)
    starts: Dict[str, str] = {}
    for r in rows:
        if r["event_id"] not in starts:
            ev = store.get_event(r["event_id"])
            starts[r["event_id"]] = ev.commence.isoformat() if ev else r["created"]
    games = sorted(set(starts), key=lambda e: starts[e])
    frozen = frozen_holdout(store, environment, run_id)
    if frozen:
        train_games = set(frozen["train_games"]) & set(games)
        hold_games = set(frozen["holdout_games"]) & set(games)
        unassigned = set(games) - train_games - hold_games
        split = {"method": frozen["rule"], "frozen": True, "version": frozen["version"], "frozen_at": frozen["frozen_at"], "train_games": len(train_games), "holdout_games": len(hold_games), "unassigned_games": len(unassigned),
                 "note": "The holdout was frozen and versioned; games decided after the freeze are unassigned until the next deliberate freeze."}
    else:
        cut = int(round(len(games) * 0.7))
        train_games, hold_games, unassigned = set(games[:cut]), set(games[cut:]), set()
        split = {"method": "provisional chronological split by game start (earliest 70% train, last 30% holdout)", "frozen": False, "version": None, "frozen_at": None, "train_games": len(train_games), "holdout_games": len(hold_games), "unassigned_games": 0,
                 "note": "Provisional: the split moves as games arrive, so it cannot support promotion. Freeze the holdout to make it a stable test set."}
    out: Dict[str, Any] = {"environment": environment, "run_id": run_id, "sport": sport, "market": market, "games": len(games), "observations": len(rows), "decisions": len(raw),
                           "definition": {"observation": OBSERVATION_UNIT, "horizon": HORIZON, "cohort": f"decided games in environment '{environment}', run '{run_id}'" + (f", sport {sport}" if sport else "") + (f", market {market}" if market else ""),
                                          "threshold": f"{MIN_PROMOTION_N} distinct holdout games"},
                           "split": split}
    by_horizon = {"all": rows, "train": [r for r in rows if r["event_id"] in train_games], "holdout": [r for r in rows if r["event_id"] in hold_games]}
    for name, sub in by_horizon.items():
        out[name] = {"market_reference": _score(sub, "fair_prob"), "model": _score(sub, "model_prob"), "games": len({r["event_id"] for r in sub}), "observations": len(sub)}
    h = out["holdout"]
    m, b = h["model"], h["market_reference"]
    n_games = h["games"]
    beats = bool(m["log_loss"] is not None and b["log_loss"] is not None and m["log_loss"] < b["log_loss"])
    eligible = bool(split["frozen"] and n_games >= MIN_PROMOTION_N and beats)
    if not split["frozen"]:
        reason = "the holdout is not frozen yet"
    elif n_games < MIN_PROMOTION_N:
        reason = f"not enough decided holdout games ({n_games} of {MIN_PROMOTION_N})"
    elif not beats:
        reason = "the model does not beat the market baseline on holdout log loss"
    else:
        reason = "beats the market baseline on the frozen holdout"
    out["promotion"] = {"eligible": eligible, "reason": reason, "min_n": MIN_PROMOTION_N, "holdout_games": n_games, "requires_frozen_holdout": True,
                        "note": "A Brier score alone does not isolate calibration; read the reliability bins with their ranges. Stakes never use the model until it is promoted, and promotion is a deliberate step, not automatic."}
    return out


# ------------------------------------------------------------------ Bet CLV qualification (one definition for Performance and the Lens)
CLV_REASON_TEXT = {
    "prop_market": "Closing-line comparison is not kept for player props.",
    "prop_details_missing": "The entry does not record the player, the stat, the side and the line, so it cannot be matched to a closing prop price.",
    "player_unbound": "The player on this entry could not be matched to one player in this game.",
    "no_prop_quotes_before_start": "No prop price for this player and stat was stored before the start.",
    "no_close_at_line": "No book quoted this exact line at the close; a price at another line is a different bet.",
    "one_sided_close": "The close at this line has no two-sided price from Pinnacle, an exchange or three books, so the vig cannot be removed.",
    "no_game_on_record": "No game on record for this entry.",
    "no_price_recorded": "The entry has no price, so there is nothing to compare with the close.",
    "no_snapshot_before_start": "No market snapshot was stored before the start.",
    "close_before_bet": "The last price stored before the start was captured before this bet was made, so it is the price the bet was made into, not a close.",
    "bet_time_unknown": "This bet was logged after the game day it carries, so whether it was made before the close is not on record.",
    "outside_close_window": "The last snapshot before the start is older than the close window.",
    "side_not_in_close": "The closing snapshot has no price for this side.",
    "no_sharp_reference": "The closing snapshot has no Pinnacle price for this market; a consensus price is not used as the close.",
    "line_changed": "The line at the close is not the line that was bet, so there is no like-for-like comparison.",
    "line_unknown": "The entry or the close has no line recorded, so the lines cannot be matched.",
    "settlement_basis_differs": "The venue contract and the sportsbook close settle a tie differently on this line, so the prices are not on the same basis.",
    "fee_basis_unknown": "The recorded contract price does not carry its fee basis, so it cannot be compared with a no-vig sportsbook close.",
}


def close_after_bet(row: Dict[str, Any], close_ts: datetime) -> Optional[bool]:
    """Was the close captured after the bet? True, False, or None when the bet's time is not known well enough to say.
    The bet's time is when it was logged. A bet logged on a later day than the day it carries (typed in afterwards) was made
    some time on that day: a close after that day has ended everywhere (36 hours past its UTC midnight) came after it, one
    before the day began anywhere (14 hours before) came before it, and anything between is unknown."""
    try:
        logged = datetime.fromisoformat(str(row.get("placed_at") or row.get("created") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    logged = logged if logged.tzinfo else logged.replace(tzinfo=timezone.utc)
    close_ts = close_ts if close_ts.tzinfo else close_ts.replace(tzinfo=timezone.utc)
    if close_ts > logged:
        return True
    try:
        day = datetime.fromisoformat(str(row.get("placed_on"))[:10]).replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    if (day + timedelta(hours=36)).date() >= logged.date():
        return False                                        # logged on the day it carries: the close was already there
    return True if close_ts >= day + timedelta(hours=36) else (False if close_ts < day - timedelta(hours=14) else None)


def qualified_close(store: Store, row: Dict[str, Any], close_window_min: float = 180.0, devig_method: str = "power") -> Dict[str, Any]:
    """Bet CLV for ONE recorded bet, or the reasons it is unavailable. Qualified means: a named sharp reference
    (Pinnacle, vig removed) at a dated snapshot inside the close window before the start, the exact signed line and
    period that was bet, and a comparable settlement and fee basis. Signal CLV (the ledger) is a different measure."""
    from .. import sports
    from ..markets import PREDICTION_MARKETS
    from ..markets import view as mview
    from ..markets.contracts import push_probability
    out: Dict[str, Any] = {"status": "unavailable", "reasons": [], "reference_source": None, "period": "full game", "line": row.get("point"), "side": row.get("side"), "market": row.get("market")}
    def fail(*codes: str) -> Dict[str, Any]:
        out["reasons"] = list(codes)
        out["note"] = " ".join(CLV_REASON_TEXT.get(c, c) for c in codes)
        return out
    if row.get("market") == "prop":
        from .proppipe import prop_bet_clv          # props have their own close: the same player, stat and LINE (engine/proppipe.py)
        return prop_bet_clv(store, row, close_window_min, devig_method)
    ev = store.get_event(row["event_id"]) if row.get("event_id") else None
    if not ev:
        return fail("no_game_on_record")
    if not row.get("odds_decimal"):
        return fail("no_price_recorded")
    before = [s for s in store.snapshots(ev.id) if s.ts <= ev.commence]
    if not before:
        return fail("no_snapshot_before_start")
    snap = before[-1]
    age_min = (ev.commence - snap.ts).total_seconds() / 60.0
    out.update({"close_ts": snap.ts.isoformat(), "close_age_min": round(age_min, 1), "close_window_min": close_window_min})
    if age_min > close_window_min:
        return fail("outside_close_window")
    after = close_after_bet(row, snap.ts)
    if not after:
        return fail("bet_time_unknown" if after is None else "close_before_bet")
    vs = mview.all_markets(snap, devig_method, sports.get(ev.sport).three_way)
    mv = vs.get(row.get("market") or "")
    ov = mv.outcomes.get(row.get("side") or "") if mv else None
    if ov is None:
        return fail("side_not_in_close")
    if ov.fair is None or ov.fair_source != "pinnacle" or ov.pinnacle is None:
        return fail("no_sharp_reference")
    out["reference_source"] = "pinnacle"
    out["reference_source_ts"] = ov.pinnacle.source_ts.isoformat() if ov.pinnacle.source_ts else None
    out["close_line"] = ov.point
    if row.get("market") in ("spreads", "totals"):
        if ov.point is None or row.get("point") is None:
            return fail("line_unknown")
        if abs(float(ov.point) - float(row["point"])) > 1e-9:
            return fail("line_changed")
    venue = (row.get("venue") or "").lower()
    if venue in PREDICTION_MARKETS:
        reasons = []
        if push_probability(ev.sport, row.get("market") or "", row.get("point")) > 0:
            reasons.append("settlement_basis_differs")
        reasons.append("fee_basis_unknown")
        return fail(*reasons)
    taken = 1.0 / float(row["odds_decimal"])
    out.update({"status": "qualified", "close_fair": round(ov.fair, 4), "taken_implied": round(taken, 4), "clv_points": round(ov.fair - taken, 4), "beat_close": ov.fair > taken,
                "fee_basis": "sportsbook decimal odds against a no-vig Pinnacle close", "note": "Bet CLV: the no-vig Pinnacle close for this exact contract against the price actually taken."})
    return out


def execution(store: Store, environment: str, close_window_min: float = 180.0) -> Dict[str, Any]:
    rows = [dict(r) for r in store.query("SELECT * FROM journal WHERE environment=? AND market<>'prop' AND COALESCE(entry_kind,'bet')='bet' ORDER BY id DESC LIMIT 2000", (environment,))]
    out_rows: List[Dict[str, Any]] = []
    drift, fill, clv = [], [], []
    partial = rejected = 0
    unavailable: Dict[str, int] = {}
    for r in rows:
        d: Dict[str, Any] = {"id": r["id"], "placed_on": r["placed_on"], "selection_key": r["selection_key"], "venue": r["venue"], "placed_decimal": r["odds_decimal"], "stake": r["stake"],
                             "side": r.get("side"), "market": r.get("market"), "point": r.get("point"), "event_label": r.get("event_label"), "sport": r.get("sport")}   # the UI shows the selection, never the key
        dec = None
        if r.get("decision_id"):
            x = store.query("SELECT decimal, stake, venue, quote_source_ts FROM decisions WHERE id=?", (r["decision_id"],))
            dec = dict(x[0]) if x else None
        if dec and dec["decimal"]:
            d["modelled_decimal"] = dec["decimal"]
            d["price_drift"] = round((r["odds_decimal"] - dec["decimal"]) / dec["decimal"], 4)      # + = you got a better price than modelled
            drift.append(d["price_drift"])
            if dec["stake"]:
                d["fill_ratio"] = round(float(r["stake"]) / float(dec["stake"]), 3)
                fill.append(d["fill_ratio"])
                if 0 < d["fill_ratio"] < 0.999:
                    partial += 1
                if float(r["stake"]) == 0:
                    rejected += 1
        elif r.get("suggested_stake") and r["suggested_stake"] > 0:
            d["fill_ratio"] = round(float(r["stake"]) / float(r["suggested_stake"]), 3)
            fill.append(d["fill_ratio"])
        c = qualified_close(store, r, close_window_min)
        d["close"] = c
        if c["status"] == "qualified":
            d["close_fair"] = c["close_fair"]
            d["wager_clv_points"] = c["clv_points"]
            clv.append(c["clv_points"])
        else:
            d["close_note"] = c.get("note")
            for code in c["reasons"]:
                unavailable[code] = unavailable.get(code, 0) + 1
        out_rows.append(d)
    avg = lambda xs: (round(sum(xs) / len(xs), 4) if xs else None)
    return {"environment": environment, "bets": len(rows), "price_drift_avg": avg(drift), "fill_ratio_avg": avg(fill), "partial_fills": partial, "rejections": rejected,
            "wager_clv_avg_points": avg(clv), "wager_clv_n": len(clv), "beat_close_rate": (round(sum(1 for c in clv if c > 0) / len(clv), 3) if clv else None),
            "unavailable": unavailable, "unavailable_text": {k: CLV_REASON_TEXT[k] for k in unavailable if k in CLV_REASON_TEXT},
            "definition": {"reference": "Pinnacle, vig removed, at the last stored snapshot inside the close window before the start", "line": "the exact signed line and period that was bet", "basis": "sportsbook decimal odds only; venue contracts need a recorded fee basis and the same tie settlement"},
            "rows": out_rows[:200], "note": "Bet CLV compares the closing reference for the exact contract with the price you took; it is kept apart from Signal CLV in the ledger. Positive CLV supports an evaluation; it does not establish future profits."}


def portfolio(store: Store, environment: str, bankroll: float, limits: Dict[str, float]) -> Dict[str, Any]:
    from .portfolio import open_exposure
    ex = open_exposure(store, environment)
    if ex.get("unknown"):
        raise OSError("open bets could not be read")      # the page shows its error state; a zero here would read as no risk
    rows = [dict(r) for r in store.query("SELECT id, event_id, event_label, side, market, venue, stake, odds_decimal, commence FROM journal WHERE result='PENDING' AND environment=?", (environment,))]
    # paper orders are simulated and are no part of a loss scenario (portfolio.open_exposure reports them apart)
    by_event: Dict[str, float] = {}
    for r in rows:
        by_event[r["event_id"] or "manual"] = by_event.get(r["event_id"] or "manual", 0.0) + float(r["stake"] or 0)
    scenarios = []
    for team, amt in sorted(ex["by_team"].items(), key=lambda kv: -kv[1])[:5]:
        scenarios.append({"scenario": f"every bet on {team} loses", "loss": round(amt, 2), "pct_bankroll": round(amt / bankroll, 4) if bankroll else None})
    for eid, amt in sorted(by_event.items(), key=lambda kv: -kv[1])[:5]:
        ev = store.get_event(eid)
        scenarios.append({"scenario": (f"every bet on {ev.label()} loses" if ev else "every bet without a linked game loses"), "loss": round(amt, 2), "pct_bankroll": round(amt / bankroll, 4) if bankroll else None})
    scenarios.append({"scenario": "every open bet loses", "loss": round(ex["total"], 2), "pct_bankroll": round(ex["total"] / bankroll, 4) if bankroll else None})
    settled = [dict(r) for r in store.query("SELECT profit, settled_at FROM journal WHERE environment=? AND result IN ('WIN','LOSS','PUSH') ORDER BY settled_at", (environment,))]
    peak = run = dd = 0.0
    for r in settled:
        run += float(r["profit"] or 0)
        peak = max(peak, run)
        dd = max(dd, peak - run)
    caps = {k: round(bankroll * float(v), 2) for k, v in limits.items()}
    return {"environment": environment, "bankroll": bankroll, "open_total": round(ex["total"], 2), "open_positions": ex["n"], "capital_tied_up_pct": (round(ex["total"] / bankroll, 4) if bankroll else None),
            "by_event": {k: round(v, 2) for k, v in by_event.items()}, "by_team": {k: round(v, 2) for k, v in ex["by_team"].items()}, "by_venue": {k: round(v, 2) for k, v in ex["by_venue"].items()},
            "limits": limits, "caps": caps, "remaining_total": round(max(0.0, caps.get("max_exposure_pct", 0) - ex["total"]), 2), "max_drawdown": round(dd, 2), "scenarios": scenarios,
            "note": "Dependence is assumed conservatively: bets on one game or one team are treated as moving together. The Kelly fraction is a risk choice you set; it does not make returns smooth."}
