"""
The scan: one pass over every game in every enabled sport.

  fetch prices ─► save snapshot (three clocks) ─► Pinnacle engine ─► market signals
  ─► team profiles ─► trend / matchup / model / situational signals
  ─► Signal Ledger (log, scoped by environment) ─► Confluence ─► decisions (eligibility)
  ─► Explain-It ─► settlement job ─► published atomically as one scan snapshot

Environments never mix: a demo scan logs to the demo ledger and writes demo
decisions; live evidence is untouched. A live scan without an API key is an
error, not a silent demo.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .. import __version__, sports
from ..config import Settings
from ..data.providers import DemoProvider, LiveProvider, Provider
from ..data.store import Store
from ..markets import view as mview
from ..models import Event, Signal, Snapshot, utcnow
from ..signals import market as market_signals
from ..signals import scoring, stat_signals
from ..signals.ledger import Ledger
from ..signals.pinnacle import PinnacleSignalEngine
from ..sports.base import ModelOutput
from . import board as board_mod
from . import settle as settle_mod

log = logging.getLogger("iridium.scan")


class LiveUnavailable(RuntimeError):
    """Raised when a live scan is requested without the credentials it needs."""


@dataclass
class EventView:
    event: Event
    snapshot_count: int
    markets: Dict[str, Any]                 # summarised market view for the UI
    signals: List[Signal]
    confluence: List[Dict[str, Any]]
    trend_table: Dict[str, Any]
    matchup_info: Dict[str, Any]
    model: Optional[Dict[str, Any]]
    pinnacle_history: Dict[str, List[Dict[str, Any]]]   # market -> [{ts, side: fair...}]
    windows: Dict[str, Any] = field(default_factory=dict)   # L10 / ATS / O-U / H2H brief for both teams (Stat Tracker)
    props: Dict[str, Any] = field(default_factory=dict)     # player props fetched for this game (demo: generated)
    freshness: Dict[str, Any] = field(default_factory=dict) # quote ages / status for the latest snapshot
    coverage: Dict[str, Any] = field(default_factory=dict)  # which inputs were available for this game
    forecasts: List[Dict[str, Any]] = field(default_factory=list)   # this scan's model forecast per exact side (stored by run_scan, not sent to the UI)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event": self.event.to_dict(), "snapshot_count": self.snapshot_count, "markets": self.markets,
            "signals": [s.to_dict() for s in self.signals], "confluence": self.confluence, "trend_table": self.trend_table,
            "matchup_info": self.matchup_info, "model": self.model, "pinnacle_history": self.pinnacle_history,
            "windows": self.windows, "props": self.props, "freshness": self.freshness, "coverage": self.coverage,
        }


@dataclass
class ScanResult:
    started: datetime
    finished: datetime
    mode: str
    sports: List[str]
    events: List[EventView]
    signals: List[Signal]
    board: board_mod.Board
    graded_close: int = 0
    graded_results: int = 0
    errors: List[str] = field(default_factory=list)
    credits_remaining: Optional[int] = None
    user: Dict[str, Any] = field(default_factory=dict)      # bankroll / unit size / my books used for this scan
    scan_id: Optional[int] = None
    settlement: Dict[str, Any] = field(default_factory=dict)
    data_health: Dict[str, Any] = field(default_factory=dict)
    ticket_stakes: Dict[str, float] = field(default_factory=dict)      # what the screen and the alert suggest, by selection

    @property
    def environment(self) -> str:
        return self.mode

    def to_dict(self) -> Dict[str, Any]:
        pins = sorted([s for s in self.signals if s.family == "pinnacle"], key=lambda s: -s.score)
        board = self.board.to_dict()
        for p in board["picks"]:
            p["scan_at"], p["scan_id"] = self.finished.isoformat(), self.scan_id     # lets a reader age the snapshot from the moment it was priced
        return {
            "started": self.started.isoformat(), "finished": self.finished.isoformat(), "mode": self.mode, "environment": self.mode, "sports": self.sports,
            "n_events": len(self.events), "n_signals": len(self.signals), "board": board,
            "pinnacle_signals": [s.to_dict() for s in pins], "events": [e.to_dict() for e in self.events],
            "graded_close": self.graded_close, "graded_results": self.graded_results, "errors": self.errors,
            "credits_remaining": self.credits_remaining, "user": self.user, "scan_id": self.scan_id, "settlement": self.settlement,
            "data_health": self.data_health,
        }


from typing import Literal, overload     # noqa: E402  (here, not in the import block, so the annotation commit before this one still reverts alone)


@overload
def make_provider(mode: Literal["demo"], store: Store, settings: Settings, seed: int = 7) -> DemoProvider: ...
@overload
def make_provider(mode: str, store: Store, settings: Settings, seed: int = 7) -> Provider: ...


def make_provider(mode: str, store: Store, settings: Settings, seed: int = 7) -> Provider:
    if mode == "demo":
        return DemoProvider(store, settings, seed=seed)
    if not settings.live_possible:
        raise LiveUnavailable("Live mode needs ODDS_API_KEY in .env. Choose demo mode explicitly to use synthetic data.")
    return LiveProvider(store, settings)


def apply_user_settings(settings: Settings, store: Store) -> Settings:
    """Overlay what the user set in the dashboard (bankroll, unit size, my sportsbooks) on the .env settings.
    Returns a copy; the .env values are never touched."""
    import copy
    from ..journal import Journal
    s = copy.copy(settings)
    try:
        u = Journal(store).settings()
    except Exception:
        s.settings_unread = True      # type: ignore[attr-defined]  # the user's bankroll, books and limits are unknown: portfolio.allocate sizes nothing
        return s
    if u.get("setup_done"):
        try:
            if float(u.get("bankroll") or 0) > 0:
                s.bankroll = float(u["bankroll"])
        except (TypeError, ValueError):
            pass
    s.my_books = [str(b).lower() for b in (u.get("my_books") or [])]   # type: ignore[attr-defined]
    s.unit_size = float(u.get("unit_size") or 0) or round(s.bankroll * 0.01, 2)   # type: ignore[attr-defined]
    s.user_limits = {k: u.get(k) for k in ("max_exposure_pct", "max_event_exposure_pct", "max_team_exposure_pct", "max_venue_exposure_pct") if u.get(k) is not None}   # type: ignore[attr-defined]
    from .. import newuser
    newuser.apply_user_settings(s, u)                              # the new-user round's own settings (iridium/newuser)
    for k in ("maker_default_contracts", "maker_min_ev_pct"):      # the maker desk's order size and edge buffer (markets.bridge.maker_plan)
        if u.get(k) is not None:
            setattr(s, k, float(u[k]))
    return s


def _summarise_markets(views: Dict[str, mview.MarketView], now: datetime, settings: Settings, commence: Optional[datetime] = None) -> Dict[str, Any]:
    from ..core.odds import decimal_to_american
    from ..markets import book_class, book_name
    mts = (commence - now).total_seconds() / 60.0 if commence else None

    def q_dict(q) -> Dict[str, Any]:
        f = mview.freshness(q, now, settings, mts)
        return {"book": q.book, "name": book_name(q.book), "class": book_class(q.book), "decimal": q.decimal,
                "american": decimal_to_american(q.decimal) if q.decimal > 1 else None, "point": q.point,
                "source_ts": q.source_ts.isoformat() if q.source_ts else None, "captured_ts": q.captured_ts.isoformat() if q.captured_ts else None,
                "age_min": (round(q.age_minutes(now), 1) if q.ts else None), "status": f["status"], "verification": q.verification, "size": q.size,
                "contract_id": q.contract_id, "tie_rule": q.tie_rule, "stale_after_min": f["stale_after_min"]}

    out: Dict[str, Any] = {}
    for m, mv in views.items():
        sides = {}
        for name, ov in mv.outcomes.items():
            sides[name] = {
                "point": ov.point, "fair": ov.fair, "fair_source": ov.fair_source, "consensus_soft": ov.consensus_soft,
                "pinnacle": (q_dict(ov.pinnacle) if ov.pinnacle else None),
                "best": (q_dict(ov.best) if ov.best else None),
                "prediction": {k: {"decimal": q.decimal, "price": round(1 / q.decimal, 3), "american": decimal_to_american(q.decimal)} for k, q in ov.prediction.items()},
                "quotes": [q_dict(q) for q in sorted(ov.quotes, key=lambda q: -q.decimal)],
                "better_numbers": [q_dict(q) for q in ov.better_numbers],
                "n_books": ov.n_books,
            }
        out[m] = {"main_point": mv.main_point, "pinnacle_hold": mv.pinnacle_hold, "books": mv.books_at_main, "sides": sides}
    return out


def _pinnacle_history(history: List[Snapshot], devig_method: str, three_way: bool) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    for s in history:
        vs = mview.all_markets(s, devig_method, three_way)
        for m, mv in vs.items():
            row: Dict[str, Any] = {"ts": s.ts.isoformat()}
            for name, ov in mv.outcomes.items():
                if ov.fair_source == "pinnacle" and ov.fair is not None:
                    row[name] = round(ov.fair, 4)
                    row[f"{name}__point"] = ov.point
                    if ov.pinnacle is not None:
                        row[f"{name}__pin"] = round(ov.pinnacle.decimal, 4)      # raw Pinnacle price -> the odds-movement chart
                        row[f"{name}__src"] = ov.pinnacle.source_ts.isoformat() if ov.pinnacle.source_ts else None
                if ov.consensus_soft is not None:
                    row[f"{name}__soft"] = round(ov.consensus_soft, 4)
                if ov.best is not None:
                    row[f"{name}__best"] = round(ov.best.decimal, 4)
                    row[f"{name}__best_book"] = ov.best.book
            out.setdefault(m, []).append(row)
    return out


def _freshness(latest: Snapshot, now: datetime, settings: Settings) -> Dict[str, Any]:
    mts = (latest.event.commence - now).total_seconds() / 60.0
    pin = [q for q in latest.quotes if q.book == "pinnacle"]
    ages = [a for a in (q.age_minutes(now) for q in latest.quotes) if a is not None]
    pin_ages = [a for a in (q.age_minutes(now) for q in pin) if a is not None]
    pf = mview.freshness(pin[0], now, settings, mts) if pin else None
    return {"captured_ts": latest.ts.isoformat(), "ingested_ts": latest.ingested_ts.isoformat() if latest.ingested_ts else None,
            "oldest_quote_min": (round(max(ages), 1) if ages else None), "newest_quote_min": (round(min(ages), 1) if ages else None),
            "pinnacle_age_min": (round(max(pin_ages), 1) if pin_ages else None),
            "pinnacle_status": pf["status"] if pf else "missing", "stale_after_min": (pf["stale_after_min"] if pf else None),
            "n_books": len(latest.books()), "n_quotes": len(latest.quotes)}


def analyse_event(event: Event, history: List[Snapshot], profiles, settings: Settings, ledger: Optional[Ledger], now: datetime,
                  environment: str = "live") -> Tuple[EventView, List[Signal], List[board_mod.Pick]]:
    spec = sports.get(event.sport)
    latest = history[-1]
    views = mview.all_markets(latest, settings.devig_method, spec.three_way)
    rel = ledger.multiplier if ledger else None
    signals: List[Signal] = []
    signals += PinnacleSignalEngine(spec, rel, settings.devig_method).evaluate(history, now)
    signals += market_signals.evaluate(spec, latest, settings.devig_method, now, settings)
    home_prof, away_prof = profiles
    # Pinnacle's fair only: a model edge and a ledger row's "Pinnacle fair when fired" are never formed against a fallback reference
    fair = {m: {side: ov.fair for side, ov in mv.outcomes.items() if ov.fair is not None and ov.fair_source == "pinnacle"} for m, mv in views.items()}
    lines: Dict[str, Optional[float]] = {"spread_home": None, "total_line": None}
    if "spreads" in views and event.home in views["spreads"].outcomes:
        lines["spread_home"] = views["spreads"].outcomes[event.home].point
    if "totals" in views:
        lines["total_line"] = views["totals"].main_point
    t_sigs, trend_table = stat_signals.evaluate_trends(spec, event, home_prof, away_prof, now)
    m_sigs, matchup_info = stat_signals.evaluate_matchups(spec, event, home_prof, away_prof, now)
    mo_sigs, model_out = stat_signals.evaluate_model(spec, event, home_prof, away_prof, fair, lines, now, float(getattr(settings, "model_min_confidence", 0.5)))
    s_sigs = stat_signals.evaluate_situational(spec, event, home_prof, away_prof, now)
    signals += t_sigs + m_sigs + mo_sigs + s_sigs
    if ledger:
        def fair_lookup(s: Signal):
            return fair.get(s.market, {}).get(s.side)

        def best_lookup(s: Signal):
            mv = views.get(s.market)
            best = mv.outcomes[s.side].best if mv and s.side in mv.outcomes else None
            return best.decimal if best else None
        ledger.log_many(signals, event.commence, fair_lookup, best_lookup)
    # evidence without a line (a totals lean, a pitcher-form total) was formed against the current main line: bind it there
    # explicitly, so it can never be pooled with evidence about another number
    for s_ in signals:
        if s_.point is None and s_.market in ("spreads", "totals") and s_.market in views and s_.side in views[s_.market].outcomes:
            s_.point = views[s_.market].outcomes[s_.side].point
    confs = scoring.evaluate_all(signals, require_pinnacle=True)
    picks = board_mod.build_picks(event, spec, views, confs, signals, settings, model_out, now, environment)
    model_dict = None
    if model_out is not None:
        model_dict = {"home_prob": model_out.home_prob, "away_prob": model_out.away_prob, "draw_prob": model_out.draw_prob,
                      "expected_total": model_out.expected_total, "expected_margin": model_out.expected_margin, "over_prob": model_out.over_prob,
                      "under_prob": model_out.under_prob, "home_cover_prob": model_out.home_cover_prob, "away_cover_prob": model_out.away_cover_prob,
                      "total_triple": model_out.over_triple.as_dict() if model_out.over_triple else None,
                      "spread_triple": model_out.cover_triple.as_dict() if model_out.cover_triple else None,
                      "confidence": model_out.confidence, "missing_inputs": model_out.missing_inputs, "status": model_out.status,
                      "notes": model_out.notes, "inputs": model_out.inputs_used, "version": f"iridium {__version__}"}
    try:
        from ..stats import windows as win
        windows = win.event_windows_summary(home_prof, away_prof)
    except Exception as e:  # the tracker must never break a scan
        log.warning("windows summary failed for %s: %s", event.label(), e)
        windows = {}
    coverage = {"profiles": {"home": home_prof.source, "away": away_prof.source}, "player_logs": {"home": len(home_prof.player_logs), "away": len(away_prof.player_logs)},
                "starters": {"home": home_prof.starter, "away": away_prof.starter}, "model_inputs_missing": (model_out.missing_inputs if model_out else []),
                "notes": list(dict.fromkeys((home_prof.notes or []) + (away_prof.notes or [])))}
    ev_view = EventView(
        event, len(history), _summarise_markets(views, now, settings, event.commence), signals,
        [{"market": c.market, "side": c.side, "score": c.score, "families_for": c.families_for, "families_against": c.families_against, "breakdown": c.breakdown, "explanation": c.explanation} for c in confs],
        trend_table, matchup_info, model_dict, _pinnacle_history(history, settings.devig_method, spec.three_way), windows, {}, _freshness(latest, now, settings), coverage,
    )
    if model_out is not None:
        for m, mv in views.items():
            for name, ov in mv.outcomes.items():
                prob = board_mod.decided_prob(model_out, m, name, event.home, event.away)
                tri = model_out.side_triple(m, name, event.home, event.away)
                if prob is None or tri is None:
                    continue
                ev_view.forecasts.append({"market": m, "side": name, "point": ov.point, "prob": prob, "p_win": tri.win, "p_loss": tri.loss, "p_push": tri.push,
                                          "basis": "P(win | decided)", "status": model_out.status, "confidence": model_out.confidence})
    return ev_view, signals, picks


def _track_stats(store: Store, ev: Event, profiles, ev_view: EventView, mode: str) -> None:
    """Cache both team profiles for the Research tab (keyed by EVENT, so a doubleheader keeps two identities);
    in demo mode also generate player props (live props are fetched on demand)."""
    from ..stats import props as props_mod
    from ..stats import windows as win
    try:
        win.cache_profiles(store, ev, profiles[0], profiles[1])
    except Exception as e:
        log.warning("profile cache failed for %s: %s", ev.label(), e)
    try:
        from . import proppipe
        if mode == "demo":
            proppipe.demo_sweeps(store, None, ev, profiles[0], profiles[1])          # generated from the demo world; no request
        cached = proppipe.payload(store, ev.id)          # the latest sweep in prop_quotes (live props arrive by a click or a budgeted sweep)
        if cached:
            summ = props_mod.summarize(cached.get("markets") or {})
            ev_view.props = {"source": cached.get("source"), "fetched": cached.get("fetched"), "rows": cached.get("rows", 0), "market_keys": cached.get("market_keys", []),
                             "source_oldest": summ["source_oldest"], "source_newest": summ["source_newest"], "quotes_without_source": summ["quotes_without_source"]}
    except Exception as e:
        log.warning("props failed for %s: %s", ev.label(), e)


def grade_pending(store: Store, ledger: Ledger, provider: Optional[Provider], now: datetime, settings: Settings) -> Tuple[int, int]:
    """Kept for callers: the explicit settlement job now lives in engine/settle.py."""
    r = settle_mod.settle_all(store, settings, ledger.environment, now, note="grade_pending")
    return r["graded_close"], r["graded_results"]


class CreditsReserve(RuntimeError):
    """A live scan would spend the Odds API credits below the configured reserve. Carries the estimate."""

    def __init__(self, estimate: Dict[str, Any]):
        super().__init__(f"the scan needs about {estimate['total']} credits; {estimate['remaining']} remain and the reserve is {estimate['reserve']}")
        self.estimate = estimate


SCORES_CREDITS_PER_LEAGUE = 2       # /scores with daysFrom costs 2 per call (the-odds-api.com/liveapi/guides/v4, read 2026-10-31)


def estimate_credits(settings: Settings, store: Store, sport_keys: Optional[List[str]] = None, mode: Optional[str] = None) -> Dict[str, Any]:
    """What the next scan will cost in Odds API credits, before any request is made: one credit per region per market per
    league for odds, plus the scores call per league. Player props are fetched on demand and are not included."""
    mode = mode or settings.mode()
    sport_keys = [s for s in (sport_keys or settings.sports) if s in sports.SPECS]
    regions = [r for r in str(settings.odds_regions).split(",") if r.strip()]
    markets = [m for m in str(settings.odds_markets).split(",") if m.strip()]
    leagues: Dict[str, int] = {}
    uncertain = []
    for sk in sport_keys:
        spec = sports.get(sk)
        if sk == "soccer":
            keys = [l for l in settings.soccer_leagues if l in spec.odds_api_keys] or spec.odds_api_keys[:1]
            leagues[sk] = len(keys)
            continue
        n = 0
        for k in spec.odds_api_keys:
            if k.endswith("*"):
                active = store.cache_get("odds:sports", 6 * 3600) if store else None
                found = [x for x in (active or []) if str(x.get("key", "")).startswith(k[:-1]) and x.get("active", True)]
                n += len(found) if active is not None else 1
                if active is None:
                    uncertain.append(sk)
            else:
                n += 1
        leagues[sk] = n
    n_leagues = sum(leagues.values())
    odds_credits = n_leagues * len(regions) * len(markets)
    scores_credits = n_leagues * SCORES_CREDITS_PER_LEAGUE if mode == "live" else 0
    total = (odds_credits + scores_credits) if mode == "live" else 0
    rem = store.meta_get("odds_api_remaining") if store else None
    remaining = int(float(rem)) if rem not in (None, "") else None
    reserve = float(getattr(settings, "credits_reserve", 0) or 0)
    allowed = mode != "live" or remaining is None or (remaining - total) >= reserve
    return {"mode": mode, "sports": sport_keys, "leagues": leagues, "n_leagues": n_leagues, "regions": regions, "markets": markets,
            "odds_credits": odds_credits, "scores_credits": scores_credits, "total": total, "remaining": remaining, "reserve": reserve,
            "after": (remaining - total) if remaining is not None else None, "allowed": allowed, "uncertain": uncertain,
            "note": "regions x markets per league for odds, plus the scores call per league; player props are extra and fetched only on request" + (" ; tennis leagues are discovered live, so the count is a lower bound" if uncertain else "")}


def _pending_result_age_days(store: Store, environment: str, now: datetime) -> float:
    """Age of the oldest game that still needs a final score for a pending journal bet, paper order or decision."""
    oldest = None
    for sql, args in (("SELECT MIN(e.commence) FROM journal j JOIN events e ON e.id=j.event_id LEFT JOIN results r ON r.event_id=e.id WHERE j.result='PENDING' AND j.environment=? AND r.event_id IS NULL", (environment,)),
                      ("SELECT MIN(e.commence) FROM paper_orders p JOIN events e ON e.id=p.event_id LEFT JOIN results r ON r.event_id=e.id WHERE p.status='open' AND p.environment=? AND r.event_id IS NULL", (environment,)),
                      ("SELECT MIN(e.commence) FROM decisions d JOIN events e ON e.id=d.event_id LEFT JOIN results r ON r.event_id=e.id WHERE d.result IS NULL AND d.environment=? AND r.event_id IS NULL", (environment,))):
        try:
            v = store.query(sql, args)[0][0]
        except Exception:
            v = None
        if v and (oldest is None or v < oldest):
            oldest = v
    if not oldest:
        return 0.0
    from ..models import parse_iso
    return max(0.0, (now - parse_iso(oldest)).total_seconds() / 86400.0)


def _retained(store: Store, sk: str, environment: str, settings: Settings, now: datetime) -> Tuple[List[EventView], List[board_mod.Pick]]:
    """When a league's source failed, the last valid observations for its upcoming games are kept, re-analysed from the stored
    history and marked `source_failed` (stale, no stake). Nothing is logged to the ledger from a retained observation."""
    views: List[EventView] = []
    picks: List[board_mod.Pick] = []
    for ev in store.events(sport=sk, since=now, environment=environment):
        history = store.snapshots(ev.id)
        if not history:
            continue
        try:
            from ..stats.profile import TeamProfile
            today = now.date()
            blank = (TeamProfile(ev.sport, ev.home, today, today, source="retained"), TeamProfile(ev.sport, ev.away, today, today, source="retained"))
            ev_view, _sigs, pk = analyse_event(ev, history, blank, settings, None, now, environment)
        except Exception as e:                                    # a retained game that cannot be analysed is simply not shown
            log.warning("retained analysis failed for %s: %s", ev.label(), e)
            continue
        ev_view.coverage["retained"] = {"status": "source_failed", "last_snapshot": history[-1].ts.isoformat()}
        for p in pk:
            if "source_failed" not in p.reason_codes:
                p.reason_codes.insert(0, "source_failed")
            p.eligibility, p.stake, p.kelly_pct = "stale", 0.0, 0.0
        views.append(ev_view)
        picks.extend(pk)
    return views, picks


def run_scan(settings: Settings, store: Store, sport_keys: Optional[List[str]] = None, mode: Optional[str] = None,
             provider: Optional[Provider] = None, now: Optional[datetime] = None, log_to_ledger: bool = True, settle: bool = True,
             enforce_reserve: bool = True) -> ScanResult:
    started = utcnow()
    now = now or started
    mode = mode or settings.mode()
    if mode not in ("demo", "live"):
        raise ValueError(f"unknown mode {mode!r}")
    if mode == "live" and not settings.live_possible and provider is None:
        raise LiveUnavailable("Live mode needs ODDS_API_KEY in .env. Choose demo mode explicitly to use synthetic data.")
    environment = mode
    sport_keys = [s for s in (sport_keys or settings.sports) if s in sports.SPECS]
    settings = apply_user_settings(settings, store)
    estimate = estimate_credits(settings, store, sport_keys, mode)
    if mode == "live" and enforce_reserve and not estimate["allowed"]:
        raise CreditsReserve(estimate)
    provider = provider or make_provider(mode, store, settings)
    ledger = Ledger(store, environment=environment, close_window_min=float(getattr(settings, "close_window_min", 180.0))) if log_to_ledger else None
    scan_id = store.open_scan(environment, sport_keys, started)
    events_out: List[EventView] = []
    all_signals: List[Signal] = []
    all_picks: List[board_mod.Pick] = []
    errors: List[str] = []
    health: Dict[str, Any] = {"provider": provider.name, "sports": {}, "credits": {"estimated": estimate["total"], "remaining_before": estimate["remaining"], "reserve": estimate["reserve"]}}
    # results first (so grading below can use them); after days offline, reach back as far as the provider allows (3 days)
    if mode == "live":
        pending_age = _pending_result_age_days(store, environment, now)
        days_from = 3 if pending_age > 1.5 else 2
        health["results_days_from"] = days_from
        for sk in sport_keys:
            try:
                for eid, hs, as_ in provider.results(sk, days_from=days_from):
                    if store.save_result(eid, hs, as_, True, source="odds_api") > 1:
                        settle_mod.regrade_event(store, settings, eid, "corrected score from the results feed")   # audited re-grade, old outcomes kept
            except Exception as e:
                errors.append(f"results {sk}: {e}")
    for sk in sport_keys:
        sh: Dict[str, Any] = {"events": 0, "analysed": 0, "errors": 0, "status": "ok"}
        health["sports"][sk] = sh
        try:
            events = provider.events(sk)
        except Exception as e:
            errors.append(f"events {sk}: {e}")
            sh["status"], sh["error"] = "provider_error", str(e)
            rv, rp = _retained(store, sk, environment, settings, now)
            sh["retained"] = len(rv)
            events_out += rv
            all_picks += rp
            continue
        sh["events"] = len(events)
        leagues = getattr(provider, "league_states", {}).get(sk) or {}
        if leagues:
            sh["leagues"] = leagues
            statuses = {v["status"] for v in leagues.values()}
            bad = statuses & {"unavailable", "rate_limited", "schema_error"}
            if bad and statuses - bad:
                sh["status"] = "partial"
            elif bad:
                sh["status"] = sorted(bad)[0]
            elif statuses == {"healthy_empty"}:
                sh["status"] = "healthy_empty"
            else:
                sh["status"] = "ok"
            if bad:
                errors.append(f"{sk}: " + "; ".join(f"{k} {v['status']}: {v.get('error', '')}" for k, v in leagues.items() if v["status"] in bad))
                if not events:                                     # every league failed: keep the last valid observations, marked stale
                    rv, rp = _retained(store, sk, environment, settings, now)
                    sh["retained"] = len(rv)
                    events_out += rv
                    all_picks += rp
        elif not events:
            sh["status"] = "no_events"
        for ev in events:
            try:
                if ev.commence <= now:                             # in play: live book prices beside a pregame reference are not one market
                    sh["started"] = int(sh.get("started", 0)) + 1   # nothing is captured, logged or decided for it
                    continue
                ev.environment = environment
                snap = provider.capture(ev)
                if snap is None:
                    continue
                history = store.snapshots(ev.id)
                if not history:
                    continue
                profiles = provider.profiles(ev)
                ev_view, sigs, picks = analyse_event(ev, history, profiles, settings, ledger, now, environment)
                _track_stats(store, ev, profiles, ev_view, mode)
                if ev_view.forecasts:
                    store.save_forecasts(scan_id, environment, ev.id, ev_view.forecasts, f"iridium {__version__}")
                events_out.append(ev_view)
                all_signals += sigs
                all_picks += picks
                sh["analysed"] = int(sh["analysed"]) + 1
            except Exception as e:  # never let one game kill the scan
                log.exception("event failed: %s", ev.label())
                errors.append(f"{ev.label()}: {e}")
                sh["errors"] = int(sh["errors"]) + 1
    from . import portfolio as portfolio_mod
    board = board_mod.assemble(all_picks, settings, portfolio_mod.open_exposure(store, environment))
    for p in board.picks:
        v = p.best_venue
        p.decision_id = store.save_decision(scan_id, environment, p.event.sport, p.event.id, p.selection, p.market, p.side, p.point, p.tier, p.eligibility, p.reason_codes,
                                            p.confluence, p.psr, p.fair_prob, p.fair_source, p.model_prob, p.ev, v.venue if v else None, v.decimal if v else None,
                                            v.source_ts.isoformat() if v and v.source_ts else None, v.captured_ts.isoformat() if v and v.captured_ts else None,
                                            p.kelly_pct, p.stake, p.policy_version, p.to_dict(), run_id=environment)
    from . import paper as paper_mod
    n_orders = paper_mod.place_from_board(store, environment, environment, scan_id, board.picks, board.policy_version, settings=settings)
    board.portfolio["paper_orders_opened"] = n_orders
    gc = gr = 0
    settlement: Dict[str, Any] = {}
    if ledger and settle:
        try:
            settlement = settle_mod.settle_all(store, settings, environment, now, note=f"scan {scan_id}")
            gc, gr = int(settlement["graded_close"]), int(settlement["graded_results"])
        except Exception as e:
            errors.append(f"grading: {e}")
    credits = None
    if mode == "live" and hasattr(provider, "odds"):
        credits = getattr(getattr(provider, "odds"), "remaining", None)
        health["credits"]["remaining_after"] = credits
        health["credits"]["used"] = (estimate["remaining"] - credits) if (credits is not None and estimate["remaining"] is not None) else None
    user = {"bankroll": settings.bankroll, "unit_size": getattr(settings, "unit_size", round(settings.bankroll * 0.01, 2)),
            "my_books": getattr(settings, "my_books", []), "kelly_fraction": settings.kelly_fraction}
    finished = utcnow()
    res = ScanResult(started, finished, mode, sport_keys, events_out, all_signals, board, gc, gr, errors, credits, user, scan_id, settlement, health)
    try:
        from . import guard
        from . import ticket as ticket_mod
        ticket_mod.save(store, json.loads(json.dumps(res.to_dict(), default=str)), settings, finished, res.ticket_stakes, guard.closed(store, settings, environment, finished))
    except Exception as e:                          # a ticket that cannot be written never costs the scan
        log.exception("tickets failed")
        errors.append(f"tickets: {e}")
    store.close_scan(scan_id, finished, len(events_out), len(all_signals), len(board.picks), errors, credits)
    # atomic publish: the whole snapshot lands in one write, tagged by scan id, only once it is complete
    store.meta_set(f"scan:{environment}:last_json", json.dumps(res.to_dict(), default=str))
    store.meta_set(f"scan:{environment}:last", finished.isoformat())
    store.meta_set("last_scan", finished.isoformat())
    store.meta_set("last_mode", mode)
    store.meta_set("last_scan_json", json.dumps(res.to_dict(), default=str))
    try:
        from .. import features as _features
        _features.note_scan(store)                  # install funnel: first successful scan (IRI-70)
    except Exception:
        pass
    weekly_ledger_export(store, settings, environment)
    weekly_mirror(store, settings, environment)
    return res


def weekly_mirror(store: Store, settings: Settings, environment: str) -> bool:
    """After a LIVE scan, send the week's Session Guard summary to the user's own phone channel, if they asked for it. Counts only."""
    from ..alerts.push import Notifier
    from . import guard
    try:
        notifier = Notifier(settings, store)
        return bool(notifier.channels()) and guard.push_weekly(store, environment, notifier.send)
    except Exception:
        log.exception("weekly mirror failed")
        return False


def weekly_ledger_export(store: Store, settings: Settings, environment: str) -> Optional[Dict[str, Any]]:
    """After a LIVE scan, write the tester's weekly Ledger export if they opted in and the last one is a week old.
    Off by default; never on demo or replay; a failure here never fails the scan."""
    if environment != "live":
        return None
    from . import ledger_export
    try:
        return ledger_export.maybe_export_weekly(store, settings)
    except Exception:
        log.exception("weekly ledger export failed")
        return None
