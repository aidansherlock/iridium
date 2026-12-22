"""
The Signal Ledger: Iridium's honesty layer.

Every signal that fires is written down with the price at the time, in the
environment it came from (live, demo, replay). Later, two things happen:

  1. Closing-line grading. The last Pinnacle price before the start is the
     closing reference, but only if it is inside the close window (a scan
     three hours before kickoff is not a close). If the signal's side closed
     at a HIGHER fair probability than when the signal fired, the signal
     "beat the close". Unqualified closes are recorded as unavailable, with
     the reason, never silently treated as a close.
  2. Result grading. When the score comes in, WIN / LOSS / PUSH is recorded
     under the sport's settlement rules (a draw is a LOSS for a soccer 1X2
     side; a two-way tie is a PUSH).

From those two, each signal TYPE (per sport, per environment) gets a
reliability score that feeds back into the movement score as a multiplier
between 0.7 and 1.3, with Bayesian shrinkage for small samples. Demo and
replay evidence never touches the live multiplier.

Rows are immutable decisions: one row per exact selection (event, market,
side, signed line) is the FIRST time that signal fired. Nothing here picks
the highest score after the fact or moves a result between lines.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..data.store import Store
from ..models import Signal, parse_iso, selection_key, utcnow

PRIOR_N = 20.0            # pseudo-observations of a 50% beat-rate
PRIOR_BEAT = 0.50
MULT_LO, MULT_HI = 0.7, 1.3
RULES_VERSION = "settlement/2"      # v2: 3-way draw = loss, 2-way tie = push, integer lines push
SCORE_VERSION = "psr/3"             # v3 (22 December 2026): a movement score needs a Pinnacle price now; the value gap, head-to-head, form and arbitrage signals fire on the audit's corrected definitions
CLOSE_WINDOW_MIN_DEFAULT = 180.0    # a pre-start reference older than this is not a qualified close


@dataclass
class Reliability:
    sport: str
    family: str
    type: str
    n_fired: int
    n_graded_close: int
    beat_rate: Optional[float]         # raw share that beat the close
    avg_clv_points: Optional[float]
    n_results: int
    win_rate: Optional[float]
    shrunk_beat_rate: float
    multiplier: float
    environment: str = "live"

    def describe(self) -> str:
        if self.n_graded_close == 0 or self.beat_rate is None or self.avg_clv_points is None:
            return f"{self.type}: {self.n_fired} fired, none graded yet (multiplier 1.00)"
        return (f"{self.type}: {self.n_fired} fired, beat the close {100*self.beat_rate:.0f}% of {self.n_graded_close} "
                f"(avg CLV {100*self.avg_clv_points:+.2f} pts), win rate {('%.0f%%' % (100*self.win_rate)) if self.win_rate is not None else 'n/a'} "
                f"of {self.n_results}, multiplier {self.multiplier:.2f}")


class Ledger:
    """Every read and write is scoped to (environment, run_id). A live scan uses run_id "live", a demo scan "demo"; each
    replay gets its own run id, so an experiment can never touch, or be counted with, the live record."""

    def __init__(self, store: Store, environment: str = "live", close_window_min: float = CLOSE_WINDOW_MIN_DEFAULT, run_id: Optional[str] = None):
        self.store = store
        self.environment = environment
        self.run_id = run_id or environment
        self.close_window_min = close_window_min

    @property
    def _scope(self) -> str:
        return " AND environment=? AND run_id=?"

    @property
    def _scope_args(self) -> List[object]:
        return [self.environment, self.run_id]

    # ------------------------------------------------------------------ logging
    def log(self, sig: Signal, commence: datetime, pin_fair: Optional[float], best_decimal: Optional[float]) -> None:
        flags = sig.evidence.get("flags") if isinstance(sig.evidence, dict) else None
        # one row per (event, family, type, market, side, line): the FIRST time a signal fires is what gets graded
        self.store.execute(
            "INSERT OR IGNORE INTO signal_ledger(fired_at,sport,event_id,commence,family,type,flags,market,side,point,point_key,score,strength,pin_fair_at_fire,best_decimal_at_fire,environment,selection_key,rules_version,score_version,run_id) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sig.fired_at.isoformat(), sig.sport, sig.event_id, commence.isoformat(), sig.family, sig.type, json.dumps(flags or []),
             sig.market, sig.side, sig.point, (sig.point if sig.point is not None else 0.0), sig.score, sig.strength, pin_fair, best_decimal,
             self.environment, selection_key(sig.event_id, sig.market, sig.side, sig.point), RULES_VERSION, SCORE_VERSION, self.run_id),
        )

    def log_many(self, signals: List[Signal], commence: datetime, fair_lookup, best_lookup) -> int:
        n = 0
        for s in signals:
            self.log(s, commence, fair_lookup(s), best_lookup(s))
            n += 1
        return n

    # ------------------------------------------------------------------ grading
    def grade_close(self, event_id: str, close_fair: Dict[str, Dict[str, float]], close_points: Optional[Dict[str, Dict[str, Optional[float]]]] = None,
                    sport: Optional[str] = None, close_ts: Optional[datetime] = None, commence: Optional[datetime] = None) -> int:
        """
        close_fair:   {market: {side: fair_prob_at_close}} from the last Pinnacle snapshot before start.
        close_points: {market: {side: point_at_close}}; for spreads/totals the NUMBER matters as much as the price:
                      betting -3 and watching it close -4.5 is closing line value even at identical juice, so the
                      point change is converted to probability with the sport's margin/total spread.
        close_ts / commence: when given, the close is QUALIFIED only if it is inside the close window before the start.
        """
        qualified, reason = True, None
        if close_ts is not None and commence is not None:
            gap_min = (commence - close_ts).total_seconds() / 60.0
            if gap_min > self.close_window_min:
                qualified, reason = False, f"last pre-start reference is {gap_min:.0f} min before start (window {self.close_window_min:.0f} min)"
            elif gap_min < 0:
                qualified, reason = False, "reference captured after the start"
        rows = self.store.query("SELECT id, market, side, point, pin_fair_at_fire, fired_at FROM signal_ledger WHERE event_id=? AND close_status IS NULL" + self._scope, [event_id] + self._scope_args)
        n = 0
        for r in rows:
            cf = close_fair.get(r["market"], {}).get(r["side"])
            if cf is None or r["pin_fair_at_fire"] is None:
                self.store.execute("UPDATE signal_ledger SET close_status='unavailable', close_reason=?, graded_at=COALESCE(graded_at, ?) WHERE id=?",
                                   ("no Pinnacle reference for this side at the close", utcnow().isoformat(), r["id"]))
                continue
            opened = opening_scan_end(self.store, r["fired_at"], environment=self.environment)
            if close_ts is not None and opened is not None and close_ts <= opened:
                # the "close" is a price from the scan that fired the signal (or earlier): not a close for this signal
                self.store.execute("UPDATE signal_ledger SET close_status='unqualified', close_reason=?, close_ts=?, graded_at=COALESCE(graded_at, ?) WHERE id=?",
                                   ("last pre-start reference is from the scan that fired this signal; no later capture", close_ts.isoformat(), utcnow().isoformat(), r["id"]))
                continue
            if not qualified:
                self.store.execute("UPDATE signal_ledger SET close_status='unqualified', close_reason=?, close_ts=?, graded_at=COALESCE(graded_at, ?) WHERE id=?",
                                   (reason, close_ts.isoformat() if close_ts else None, utcnow().isoformat(), r["id"]))
                continue
            clv = cf - r["pin_fair_at_fire"]
            if close_points and r["market"] in ("spreads", "totals") and r["point"] is not None:
                cp = close_points.get(r["market"], {}).get(r["side"])
                if cp is not None and sport:
                    clv += point_value(sport, r["market"], r["side"], r["point"], cp)
            self.store.execute("UPDATE signal_ledger SET close_fair=?, clv_points=?, close_status='qualified', close_ts=?, graded_at=? WHERE id=?",
                               (cf, clv, close_ts.isoformat() if close_ts else None, utcnow().isoformat(), r["id"]))
            n += 1
        return n

    def grade_result(self, event_id: str, home: str, away: str, home_score: float, away_score: float, three_way: bool = False,
                     result_version: Optional[int] = None, regrade: bool = False) -> int:
        """Result-grade this run's rows for an event. `regrade=True` re-grades rows graded under an OLDER result version
        (an audited score correction); otherwise graded rows are never touched."""
        q = "SELECT id, market, side, point, result, result_version FROM signal_ledger WHERE event_id=?" + self._scope
        rows = self.store.query(q, [event_id] + self._scope_args)
        n = 0
        for r in rows:
            if r["result"] is not None and not (regrade and (r["result_version"] or 1) != (result_version or 1)):
                continue
            res = grade_side(r["market"], r["side"], r["point"], home, away, home_score, away_score, three_way)
            if res is None:
                continue
            self.store.execute("UPDATE signal_ledger SET result=?, graded_at=?, rules_version=?, result_version=? WHERE id=?",
                               (res, utcnow().isoformat(), RULES_VERSION, result_version, r["id"]))
            n += 1
        return n

    # ------------------------------------------------------------------ reliability
    def _env_clause(self) -> str:
        return " AND environment=?"

    def reliability(self, sport: str, family: str, type_: str, as_of: Optional[datetime] = None) -> Reliability:
        """Reliability of a signal type in THIS run. For pinnacle signals, `type_` is a flag (steam, ...).

        as_of: use only what was knowable at that moment: rows fired before it, for games that had already STARTED
        (a close is known at kickoff; a result only later, so results count only for games that started before as_of).
        Several signals from one game are one observation, not several: shrinkage uses the number of distinct games."""
        base = "SELECT event_id, commence, fired_at, clv_points, result, flags, close_status FROM signal_ledger WHERE sport=?" + self._scope
        args: List[object] = [sport] + self._scope_args
        if family == "pinnacle":
            rows = self.store.query(base + " AND family='pinnacle'", args)
            rows = [r for r in rows if type_ in json.loads(r["flags"] or "[]")]
        else:
            rows = self.store.query(base + " AND family=? AND type=?", args + [family, type_])
        if as_of is not None:
            cut = as_of.isoformat()
            rows = [r for r in rows if (r["fired_at"] or "") < cut and (r["commence"] or "") < cut]
        n_fired = len(rows)
        graded = [r for r in rows if r["clv_points"] is not None and r["close_status"] == "qualified"]
        results = [r["result"] for r in rows if r["result"] in ("WIN", "LOSS")]
        beat = (sum(1 for r in graded if r["clv_points"] > 0) / len(graded)) if graded else None
        avg_clv = (sum(r["clv_points"] for r in graded) / len(graded)) if graded else None
        win = (sum(1 for x in results if x == "WIN") / len(results)) if results else None
        n_eff = len({r["event_id"] for r in graded})                      # distinct games: the independent sample
        shrunk = ((beat or 0.0) * n_eff + PRIOR_N * PRIOR_BEAT) / (n_eff + PRIOR_N)
        mult = max(MULT_LO, min(MULT_HI, 1.0 + 1.2 * (shrunk - 0.5)))
        return Reliability(sport, family, type_, n_fired, len(graded), beat, avg_clv, len(results), win, shrunk, mult, self.environment)

    def multiplier(self, sport: str, family: str, type_: str, as_of: Optional[datetime] = None) -> float:
        return self.reliability(sport, family, type_, as_of).multiplier

    def multiplier_as_of(self, as_of: datetime):
        """A reliability callable frozen at `as_of` for a replay decision."""
        return lambda sport, family, type_: self.multiplier(sport, family, type_, as_of)

    def report(self, sport: Optional[str] = None) -> List[Dict[str, Any]]:
        """Reliability table for the dashboard / CLI (this environment)."""
        q = "SELECT DISTINCT sport, family, type, flags FROM signal_ledger WHERE environment=? AND run_id=?"
        args: List[object] = [self.environment, self.run_id]
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self.store.query(q, args)
        seen = set()
        out: List[Dict[str, Any]] = []
        for r in rows:
            keys = [(r["sport"], r["family"], r["type"])]
            if r["family"] == "pinnacle":
                keys = [(r["sport"], "pinnacle", f) for f in json.loads(r["flags"] or "[]")]
            for k in keys:
                if k in seen:
                    continue
                seen.add(k)
                rel = self.reliability(*k)
                out.append(rel.__dict__)
        out.sort(key=lambda d: (d["sport"], d["family"], -(d["n_fired"] or 0)))
        return out

    def by_tier(self, sport: Optional[str] = None) -> List[Dict[str, Any]]:
        """Hit rates of Pinnacle signals by strength bucket: the honest 'how often does an 80+ signal beat the close?'."""
        rows = self._rated_rows(sport)
        buckets = [("EXCEPTIONAL", 85, 1000), ("ELITE", 80, 85), ("STRONG", 65, 80), ("NOTABLE", 50, 65), ("WEAK", 0, 50)]
        out = []
        for name, lo, hi in buckets:
            sub = [r for r in rows if r["score"] is not None and lo <= r["score"] < hi]
            out.append({"tier": name, **_bucket_stats(sub)})
        return out

    def by_rating(self, sport: Optional[str] = None, thresholds=(86, 85, 84, 80, 75, 70)) -> List[Dict[str, Any]]:
        """Cumulative hit rates by rating ('86 and over: 4-0'), the way a bettor asks the question. Cumulative buckets
        OVERLAP by construction; `bands()` gives the disjoint version. Pending games are listed, not counted."""
        rows = self._rated_rows(sport)
        out = []
        for t in thresholds:
            sub = [r for r in rows if r["score"] >= t]
            out.append({"threshold": t, "label": f"{t}+", **_bucket_stats(sub)})
        return out

    def bands(self, sport: Optional[str] = None, edges=(86, 84, 80, 70, 0)) -> List[Dict[str, Any]]:
        """Disjoint rating bands (86+, 84-85, 80-83, 70-79, under 70) with Wilson intervals."""
        rows = self._rated_rows(sport)
        out = []
        top = 1000
        for lo in edges:
            sub = [r for r in rows if lo <= r["score"] < top]
            label = f"{lo}+" if top >= 1000 else (f"{lo}-{top-1}" if lo > 0 else f"under {top}")
            out.append({"lo": lo, "hi": top, "label": label, **_bucket_stats(sub)})
            top = lo
        return out

    def rated_picks(self, sport: Optional[str] = None, min_score: float = 70, limit: int = 40) -> List[Dict[str, Any]]:
        """The rows behind the hit rates: one row per exact selection as it FIRST fired, newest first."""
        rows = [r for r in self._rated_rows(sport) if r["score"] >= min_score]
        rows.sort(key=lambda r: (r["commence"] or "", r["score"]), reverse=True)
        return rows[:limit]

    def _rated_rows(self, sport: Optional[str]) -> List[Dict[str, Any]]:
        """Pinnacle rows in this environment, one per exact selection (event, market, side, signed line).
        Each row is the first firing of that selection; results are never transferred between lines."""
        q = "SELECT event_id, sport, market, side, point, score, clv_points, close_status, close_reason, result, commence, fired_at, selection_key, pin_fair_at_fire, best_decimal_at_fire FROM signal_ledger WHERE family='pinnacle' AND environment=? AND run_id=?"
        args: List[object] = [self.environment, self.run_id]
        if sport:
            q += " AND sport=?"
            args.append(sport)
        out: List[Dict[str, Any]] = []
        names: Dict[str, tuple] = {}
        for r in self.store.query(q, args):
            d = dict(r)
            d["score"] = float(d["score"] or 0)
            d["clv_available"] = d["close_status"] == "qualified"
            if d["event_id"] not in names:
                ev = self.store.get_event(d["event_id"])
                names[d["event_id"]] = (ev.home, ev.away) if ev else (None, None)
            d["home"], d["away"] = names[d["event_id"]]
            out.append(d)
        return out

    def overall(self, sport: Optional[str] = None) -> Dict[str, Any]:
        q = "SELECT clv_points, result, family, close_status, fired_at FROM signal_ledger WHERE environment=? AND run_id=?"
        args: List[object] = [self.environment, self.run_id]
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self.store.query(q, args)
        graded = [r["clv_points"] for r in rows if r["clv_points"] is not None and r["close_status"] == "qualified"]
        results = [r["result"] for r in rows if r["result"] in ("WIN", "LOSS")]
        fired_at = sorted(r["fired_at"] for r in rows if r["fired_at"])
        return {
            "environment": self.environment, "run_id": self.run_id,
            "fired": len(rows), "first_fired": (fired_at[0] if fired_at else None), "last_fired": (fired_at[-1] if fired_at else None),
            "graded_close": len(graded),
            "close_unqualified": sum(1 for r in rows if r["close_status"] in ("unqualified", "unavailable")),
            "beat_close_rate": (sum(1 for c in graded if c > 0) / len(graded)) if graded else None,
            "avg_clv_points": (sum(graded) / len(graded)) if graded else None,
            "results": len(results),
            "win_rate": (sum(1 for x in results if x == "WIN") / len(results)) if results else None,
        }

    def recent(self, limit: int = 100, sport: Optional[str] = None) -> List[Dict[str, Any]]:
        q = "SELECT * FROM signal_ledger WHERE environment=? AND run_id=?"
        args: List[object] = [self.environment, self.run_id]
        if sport:
            q += " AND sport=?"
            args.append(sport)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.store.query(q, args)]

    def ungraded_events(self) -> List[str]:
        return [r[0] for r in self.store.query("SELECT DISTINCT event_id FROM signal_ledger WHERE environment=? AND run_id=? AND (close_status IS NULL OR result IS NULL)", (self.environment, self.run_id))]

    def events_graded_under_other_result_version(self, event_id: str, version: int) -> List[int]:
        return [r[0] for r in self.store.query("SELECT id FROM signal_ledger WHERE event_id=? AND result IS NOT NULL AND COALESCE(result_version,1)<>?" + self._scope, [event_id, version] + self._scope_args)]


def _wilson(k: int, n: int, z: float = 1.96) -> Optional[Dict[str, float]]:
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return {"lo": max(0.0, centre - half), "hi": min(1.0, centre + half)}


def _bucket_stats(sub: List[Dict[str, Any]]) -> Dict[str, Any]:
    res = [r for r in sub if r["result"] in ("WIN", "LOSS")]
    wins = sum(1 for r in res if r["result"] == "WIN")
    graded = [r["clv_points"] for r in sub if r["clv_points"] is not None and r.get("clv_available")]
    return {"fired": len(sub), "wins": wins, "losses": len(res) - wins, "pushes": sum(1 for r in sub if r["result"] == "PUSH"),
            "pending": sum(1 for r in sub if r["result"] is None), "win_rate": (wins / len(res)) if res else None,
            "win_interval": _wilson(wins, len(res)), "results": len(res),
            "beat_rate": (sum(1 for c in graded if c > 0) / len(graded)) if graded else None, "graded_close": len(graded),
            "avg_clv_points": (sum(graded) / len(graded)) if graded else None, "small_sample": len(res) < 10}


def opening_scan_end(store: Store, opened_at: Optional[str], scan_id: Optional[int] = None, environment: Optional[str] = None) -> Optional[datetime]:
    """When the scan that opened a signal or decision finished (at least `opened_at` itself). A pre-start price captured at
    or before this moment came from the opening scan, so it can never be that row's close."""
    if not opened_at:
        return None
    t = parse_iso(opened_at)
    if scan_id is not None:
        r = store.query("SELECT finished FROM scans WHERE id=?", (scan_id,))
    else:
        # the row's own environment only: a demo scan running inside a live scan is not the live row's opening scan
        r = store.query("SELECT finished FROM scans WHERE started<=?" + (" AND environment=?" if environment else "") + " ORDER BY started DESC LIMIT 1",
                        (opened_at, environment) if environment else (opened_at,))
    if r and r[0]["finished"]:
        t = max(t, parse_iso(r[0]["finished"]))
    return t


def point_value(sport: str, market: str, side: str, p_fire: float, p_close: float) -> float:
    """Probability value of a line moving from p_fire to p_close in our favour (positive = we beat the close)."""
    from .. import sports
    from .pinnacle import _toward_points
    spec = sports.get(sport)
    toward = _toward_points(market, side, p_fire, p_close)    # market moving TOWARD our side after we bet = we hold the better number
    sd = spec.margin_sd if market == "spreads" else spec.total_sd
    density = 0.3989 / sd if sd else 0.0                       # normal density near the line, per point
    return toward * density


def grade_side(market: str, side: str, point: Optional[float], home: str, away: str, hs: float, as_: float, three_way: bool = False) -> Optional[str]:
    """WIN / LOSS / PUSH for a side of a market given the final score.

    three_way: the moneyline includes the Draw (soccer 1X2). A drawn match is then a LOSS for Home and Away and a WIN
    for Draw. In a two-way market a tie is a PUSH (draw-no-bet / refund). A separate draw-no-bet contract would be
    graded with three_way=False."""
    if market == "h2h":
        if side == home:
            return "WIN" if hs > as_ else ("LOSS" if (hs < as_ or three_way) else "PUSH")
        if side == away:
            return "WIN" if as_ > hs else ("LOSS" if (as_ < hs or three_way) else "PUSH")
        if side.lower() == "draw":
            return "WIN" if hs == as_ else "LOSS"
        return None
    if market == "spreads" and point is not None:
        margin = (hs - as_) if side == home else ((as_ - hs) if side == away else None)
        if margin is None:
            return None
        adj = margin + point
        return "WIN" if adj > 1e-9 else ("LOSS" if adj < -1e-9 else "PUSH")
    if market == "totals" and point is not None:
        tot = hs + as_
        if side.lower() == "over":
            return "WIN" if tot > point + 1e-9 else ("LOSS" if tot < point - 1e-9 else "PUSH")
        if side.lower() == "under":
            return "WIN" if tot < point - 1e-9 else ("LOSS" if tot > point + 1e-9 else "PUSH")
    return None
