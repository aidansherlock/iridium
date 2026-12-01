"""
Replay of Pinnacle SIGNAL grading (environment "replay" for live-origin data, "demo" for synthetic data).

Scope, stated plainly: this replays the Pinnacle engine and grades its signals by closing line and
result. It does not evaluate the selection, staking or execution policy; `engine.paper.simulate()`
is the chronological paper-trading replay of the whole policy and is the only place strategy-level
ROI is reported.

Every replay runs under its OWN run id. Its ledger rows, grades and reliability live in that
namespace: a replay can never change live evidence, and the reliability it feeds back into the
engine is computed AS OF each decision's cutoff, from games that had already started by then.

Strict as-of rule: only snapshots captured at or before the cutoff are visible to the engine. If
fewer than two exist, the event is EXCLUDED with the reason `insufficient_history`; it is never
replaced by later data. The closing reference must be a pre-start snapshot inside the close window,
otherwise CLV is recorded as unavailable with the reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .. import sports
from ..config import Settings
from ..data.store import Store
from ..markets import view as mview
from ..models import utcnow
from ..signals.ledger import Ledger
from ..signals.pinnacle import PinnacleSignalEngine


@dataclass
class BacktestResult:
    events: int
    signals: int
    graded_close: int
    graded_results: int
    overall: Dict[str, Any]
    by_type: List[Dict[str, Any]]
    by_tier: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    excluded: Dict[str, int] = field(default_factory=dict)
    environment: str = "replay"
    hours_before: float = 3.0
    run_id: str = "replay"
    scope: str = "Pinnacle signal grading only (not the selection, staking or execution policy)"

    def describe(self) -> str:
        o = self.overall
        lines = [f"Signal replay {self.run_id} ({self.environment}, as of {self.hours_before:g}h before start): {self.events} events, {self.signals} Pinnacle signals fired, "
                 f"{self.graded_close} close-graded, {self.graded_results} result-graded. Scope: {self.scope}."]
        if self.excluded:
            lines.append("  excluded: " + ", ".join(f"{k} {v}" for k, v in self.excluded.items()))
        if o.get("beat_close_rate") is not None:
            lines.append(f"  Beat the close: {100*o['beat_close_rate']:.1f}%  |  avg CLV {100*o['avg_clv_points']:+.2f} pts  |  win rate {('%.1f%%' % (100*o['win_rate'])) if o.get('win_rate') is not None else 'n/a'}")
        for t, d in self.by_tier.items():
            lines.append(f"  {t:12s} n={d['n']:3d}  beat close {100*d['beat']:.0f}%  win {100*d['win']:.0f}%" if d["n"] else f"  {t:12s} n=0")
        for r in self.by_type[:12]:
            lines.append(f"  {r['sport']:6s} {r['type']:22s} fired {r['n_fired']:3d}  beat {('%.0f%%' % (100*r['beat_rate'])) if r['beat_rate'] is not None else 'n/a':>4}  mult {r['multiplier']:.2f}")
        return "\n".join(lines)


def run(store: Store, settings: Settings, hours_before: float = 3.0, sport: Optional[str] = None, use_reliability: bool = False,
        environment: Optional[str] = None, close_window_min: Optional[float] = None, now: Optional[datetime] = None, run_id: Optional[str] = None) -> BacktestResult:
    """Replay stored history in its own run. `environment` is 'demo' for synthetic data and 'replay' for live-origin data;
    'live' is never a replay environment."""
    events = store.events(sport=sport, until=now or utcnow())
    if environment in (None, "live"):
        environment = "demo" if events and all(e.environment == "demo" for e in events) else "replay"
    run_id = run_id or f"replay-{(now or utcnow()).strftime('%Y%m%dT%H%M%S')}"
    if run_id == environment and environment != "demo":
        run_id = f"replay-{run_id}"                          # a replay never shares a real scan namespace (demo seeding may: it is synthetic)
    ledger = Ledger(store, environment=environment, close_window_min=close_window_min if close_window_min is not None else float(getattr(settings, "close_window_min", 180.0)), run_id=run_id)
    n_ev = n_sig = n_close = n_res = 0
    excluded: Dict[str, int] = {}

    def skip(reason: str) -> None:
        excluded[reason] = excluded.get(reason, 0) + 1

    for ev in events:
        if ev.environment not in (environment, "demo" if environment == "demo" else "live"):
            skip("other_environment")
            continue
        res = store.get_result(ev.id)
        history = store.snapshots(ev.id)
        if not res:
            skip("no_result")
            continue
        if len(history) < 2:
            skip("insufficient_history")
            continue
        spec = sports.get(ev.sport)
        cutoff = ev.commence - timedelta(hours=hours_before)
        asof = [s for s in history if s.ts <= cutoff]          # strict: nothing after the cutoff is visible
        if len(asof) < 2:
            skip("insufficient_history")
            continue
        engine = PinnacleSignalEngine(spec, ledger.multiplier_as_of(cutoff) if use_reliability else None, settings.devig_method)
        sigs = engine.evaluate(asof, asof[-1].ts)
        vs_fire = mview.all_markets(asof[-1], settings.devig_method, spec.three_way)
        for s in sigs:
            fire_mv = vs_fire.get(s.market)
            ov = fire_mv.outcomes.get(s.side) if fire_mv else None
            ledger.log(s, ev.commence, ov.fair if ov else None, ov.best.decimal if ov and ov.best else None)
        n_sig += len(sigs)
        before = [s for s in history if s.ts <= ev.commence]
        if before:
            vs_close = mview.all_markets(before[-1], settings.devig_method, spec.three_way)
            close = {m: {side: ov.fair for side, ov in mv.outcomes.items() if ov.fair is not None and ov.fair_source == "pinnacle"} for m, mv in vs_close.items()}
            points = {m: {side: ov.point for side, ov in mv.outcomes.items()} for m, mv in vs_close.items()}
            n_close += ledger.grade_close(ev.id, close, points, ev.sport, close_ts=before[-1].ts, commence=ev.commence)
        else:
            ledger.grade_close(ev.id, {}, None, ev.sport, close_ts=None, commence=ev.commence)   # marks unavailable
        n_res += ledger.grade_result(ev.id, ev.home, ev.away, res[0], res[1], spec.three_way, result_version=store.result_version(ev.id))
        n_ev += 1
    # tier breakdown (this run only)
    rows = store.query("SELECT score, clv_points, result, close_status FROM signal_ledger WHERE family='pinnacle' AND environment=? AND run_id=?", (environment, run_id))
    from ..signals import tier_for
    agg: Dict[str, Dict[str, float]] = {}
    for r in rows:
        t = tier_for(r["score"] or 0)
        d = agg.setdefault(t, {"n": 0, "beat": 0, "graded": 0, "win": 0, "res": 0})
        d["n"] += 1
        if r["clv_points"] is not None and r["close_status"] == "qualified":
            d["graded"] += 1
            d["beat"] += 1 if r["clv_points"] > 0 else 0
        if r["result"] in ("WIN", "LOSS"):
            d["res"] += 1
            d["win"] += 1 if r["result"] == "WIN" else 0
    order = ["EXCEPTIONAL", "ELITE", "STRONG", "NOTABLE", "WEAK"]
    by_tier = {t: {"n": d["n"], "beat": (d["beat"] / d["graded"]) if d["graded"] else 0.0, "win": (d["win"] / d["res"]) if d["res"] else 0.0}
               for t, d in sorted(agg.items(), key=lambda kv: order.index(kv[0]))}
    return BacktestResult(n_ev, n_sig, n_close, n_res, ledger.overall(), ledger.report(sport), by_tier, excluded, environment, hours_before, run_id)
