"""
Providers: where events, odds and team profiles come from.

  DemoProvider  : synthetic world (no keys). Seeds the store with histories. Every event is tagged environment='demo'.
  LiveProvider  : The Odds API (Pinnacle + books + Kalshi/Polymarket through its us_ex region) plus the stats
                  sources the licence mode allows (iridium/data/sources.py). LICENSE_MODE=commercial: nflverse,
                  CollegeFootballData, CollegeBasketballData, Retrosheet, Lahman, National Weather Service.
                  LICENSE_MODE=personal adds ESPN, MLB Stats API, NHL API and the venues' own APIs.
                  A gated source makes no request and the profile says what is missing and why; anything that
                  cannot be fetched is left out and the model notes it. Nothing is substituted.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .. import sports
from ..config import Settings
from ..models import Event, Quote, Snapshot, utcnow
from ..stats.profile import TeamProfile
from .sample import DemoWorld
from .store import Store

log = logging.getLogger("iridium.providers")


class Provider:
    name = "base"

    def events(self, sport: str) -> List[Event]:
        raise NotImplementedError

    def capture(self, event: Event) -> Optional[Snapshot]:
        """Fetch the current prices for an event and save them to the store. Returns the new snapshot."""
        raise NotImplementedError

    def profiles(self, event: Event) -> Tuple[TeamProfile, TeamProfile]:
        raise NotImplementedError

    def results(self, sport: str, days_from: int = 2) -> List[Tuple[str, float, float]]:
        """(event_id, home_score, away_score) for completed events."""
        return []


class DemoProvider(Provider):
    name = "demo"

    def __init__(self, store: Store, settings: Settings, seed: int = 7, now: Optional[datetime] = None):
        self.store = store
        self.settings = settings
        self.world = DemoWorld(seed, now)
        self._events: Dict[str, List[Event]] = {}
        self._truth: Dict[str, Dict[str, float]] = {}
        self._profiles: Dict[str, Tuple[TeamProfile, TeamProfile]] = {}

    def events(self, sport: str) -> List[Event]:
        if sport not in self._events:
            self._events[sport] = self.world.upcoming_events([sport], per_sport=4)
        return self._events[sport]

    def capture(self, event: Event) -> Optional[Snapshot]:
        event.environment = "demo"
        if self.store.snapshot_count(event.id) == 0:
            snaps, truth = self.world.history(event)
            self._truth[event.id] = truth
            for s in snaps:
                self.store.save_snapshot(s)
            return snaps[-1]
        # subsequent scans: one more snapshot that drifts slightly from the last stored one
        last = self.store.latest_snapshot(event.id)
        if last is None:
            return None
        rng = self.world.rng
        now = utcnow()
        new = Snapshot(event, now, [])
        for q in last.quotes:
            jitter = 1.0 + rng.uniform(-0.004, 0.004) * (0.3 if q.book == "pinnacle" else 1.0)
            if q.depth:                                                  # a read order book is carried as it was read: its top price and its levels stay one book
                new.quotes.append(Quote(q.book, q.market, q.outcome, q.decimal, q.point, now, now, "open", q.verification, q.size, q.contract_id, q.tie_rule, q.fee_rate, q.depth))
                continue
            new.quotes.append(Quote(q.book, q.market, q.outcome, max(1.01, q.decimal * jitter), q.point, now, now))
        self.store.save_snapshot(new)
        return new

    def profiles(self, event: Event) -> Tuple[TeamProfile, TeamProfile]:
        if event.id not in self._profiles:
            t = self._truth.get(event.id, {"p_home": 0.5})
            s_home = (t["p_home"] - 0.5) * 3
            home = self.world.profile(event.sport, event.home, event.away, True, s_home)
            away = self.world.profile(event.sport, event.away, event.home, False, -s_home, mirror=home)
            home.event_id = away.event_id = event.id
            self._profiles[event.id] = (home, away)
        return self._profiles[event.id]

    def seed_history(self, sport_keys: List[str], per_sport: int = 6) -> int:
        """Past events with full histories + results, so the ledger/backtest have something to chew on."""
        n = 0
        for ev in self.world.past_events(sport_keys, per_sport):
            if self.store.snapshot_count(ev.id):
                continue
            snaps, truth = self.world.history(ev)
            # shift the history to sit before the (past) commence time
            shift = (ev.commence - timedelta(minutes=5)) - snaps[-1].ts
            for s in snaps:
                s.ts = s.ts + shift
                self.store.save_snapshot(s)
            # results follow a blend of the hidden truth and the CLOSING Pinnacle line: as in real life,
            # where the close is the best forecast that exists
            p_close = truth["p_home"]
            try:
                from ..markets import view as mview
                mv = mview.build(snaps[-1], "h2h", "power", sports.get(ev.sport).three_way)
                fair = mv.outcomes[ev.home].fair if mv and ev.home in mv.outcomes else None
                if fair is not None:
                    p_close = fair
            except Exception:
                pass
            hs, as_ = self.world.result(ev.sport, 0.5 * truth["p_home"] + 0.5 * p_close, truth.get("total"))
            self.store.save_result(ev.id, hs, as_, True)
            self._truth[ev.id] = truth
            n += 1
        return n


class LiveProvider(Provider):
    name = "live"

    def __init__(self, store: Store, settings: Settings):
        from . import espn as espn_mod
        from . import mlb_statsapi as mlb_mod
        from . import nhl_api as nhl_mod
        from . import odds_api as odds_mod
        self.store = store
        self.settings = settings
        from . import kalshi as kalshi_mod
        from . import polymarket as poly_mod
        from .http import Http

        def http(source: Optional[str] = None, **kw) -> Http:      # every client carries THIS provider's settings to the licence gate
            return Http(store, source=source, settings=settings, **kw)
        self.odds = odds_mod.OddsAPI(settings.odds_api_key, settings.odds_regions, settings.odds_markets, store=store, http=http())
        self.espn = espn_mod.ESPN(store=store, http=http())
        self.mlb = mlb_mod.MLBStatsAPI(store=store, http=http())
        self.nhl = nhl_mod.NHLAPI(store=store, http=http())
        self.kalshi = kalshi_mod.Kalshi(settings.kalshi_base_url, store=store, http=http("kalshi"))
        self.poly = poly_mod.Polymarket(settings.polymarket_base_url, store=store, fee_rate=settings.polymarket_fee_rate, http=http("polymarket"))
        # sources whose terms allow a paid product: they fill a profile no other source filled (sport -> adapters, in order)
        from . import cbbd, cfbd, lahman, nflverse, nws, retrosheet
        weather = nws.NWS(store=store, http=http())
        self.licensed = {
            "nfl": [("nflverse", nflverse.NFLVerse(store=store, http=http(timeout=60, retries=1))), ("nws", weather)],
            "ncaaf": [("cfbd", cfbd.CollegeData(getattr(settings, "cfbd_api_key", ""), store=store, http=http()))],
            "ncaamb": [("cbbd", cbbd.CollegeBasketballData(getattr(settings, "cbbd_api_key", ""), store=store, http=http()))],
            "mlb": [("retrosheet", retrosheet.Retrosheet(store=store, http=http(timeout=60, retries=1))), ("lahman", lahman.Lahman(getattr(settings, "lahman_dir", ""))), ("nws", weather)],
        }
        self._snap_cache: Dict[str, Snapshot] = {}
        self._kalshi_markets: Optional[list] = None
        self._poly_markets: Optional[list] = None
        self.league_states: Dict[str, Dict[str, Dict[str, Any]]] = {}   # sport -> league key -> {status, events, error}

    def _league_keys(self, sport: str) -> List[str]:
        """Odds API keys to scan for a sport. Wildcards (tennis_*) are resolved from the live sports list."""
        spec = sports.get(sport)
        if sport == "soccer":
            return [l for l in self.settings.soccer_leagues if l in spec.odds_api_keys] or spec.odds_api_keys[:1]
        keys: List[str] = []
        for k in spec.odds_api_keys:
            if not k.endswith("*"):
                keys.append(k)
                continue
            prefix = k[:-1]
            active = self.store.cache_get("odds:sports", 6 * 3600)
            if active is None:
                try:
                    active = self.odds.sports()          # free call
                    self.store.cache_put("odds:sports", active)
                except Exception as e:
                    log.warning("sports list failed: %s", e)
                    active = []
            keys.extend(sorted({x["key"] for x in active if str(x.get("key", "")).startswith(prefix) and x.get("active", True)}))
        return keys

    def events(self, sport: str) -> List[Event]:
        """Events for a sport. A fetch that fails is never a 'no games' answer: each league's state is recorded as
        healthy_empty | ok | partial | unavailable | rate_limited | schema_error and surfaced in the scan's data health."""
        from .http import HttpError
        leagues = self._league_keys(sport)
        out: List[Event] = []
        states: Dict[str, Dict[str, Any]] = {}
        self.league_states[sport] = states
        horizon = utcnow() + timedelta(hours=self.settings.scan_hours_ahead)
        for lk in leagues:
            try:
                snaps = self.odds.odds(lk, commence_to=horizon)
            except HttpError as e:
                log.warning("odds fetch failed for %s: %s", lk, e)
                states[lk] = {"status": "rate_limited" if e.status == 429 else "unavailable", "events": 0, "error": str(e)[:200]}
                continue
            except (ValueError, KeyError, TypeError) as e:
                states[lk] = {"status": "schema_error", "events": 0, "error": str(e)[:200]}
                continue
            except Exception as e:
                log.warning("odds fetch failed for %s: %s", lk, e)
                states[lk] = {"status": "unavailable", "events": 0, "error": str(e)[:200]}
                continue
            n_quoted = sum(1 for s in snaps if s.quotes)
            states[lk] = {"status": ("healthy_empty" if not snaps else ("ok" if n_quoted == len(snaps) else "partial")), "events": len(snaps), "quoted": n_quoted}
            for s in snaps:
                self._snap_cache[s.event.id] = s
                out.append(s.event)
        return out

    def capture(self, event: Event) -> Optional[Snapshot]:
        s = self._snap_cache.get(event.id)
        if s is None:
            return self.store.latest_snapshot(event.id)
        if not s.quotes:
            log.info("no markets offered yet for %s", event.label())
            self.store.upsert_event(s.event)
            return None
        self._add_prediction_markets(s)
        self.store.save_snapshot(s)
        return s

    def _add_prediction_markets(self, s: Snapshot) -> None:
        """Prediction markets: The Odds API's Kalshi / Polymarket prices are displayed prices (indicative). When the game
        binds to a venue contract, the order book is read and its executable asks REPLACE the indicative quotes."""
        from .sources import direct_venue_allowed
        if not direct_venue_allowed(self.settings):
            return          # the venues' own APIs are off in this licence mode; their prices still arrive through The Odds API (us_ex), indicative
        want = set(self.settings.venues)
        if "all" in want:
            want = {"kalshi", "polymarket"}
        siblings = sum(1 for x in self._snap_cache.values() if {x.event.home, x.event.away} == {s.event.home, s.event.away})
        for venue, adapter, attr in (("kalshi", self.kalshi, "_kalshi_markets"), ("polymarket", self.poly, "_poly_markets")):
            if venue not in want:
                continue
            try:
                if getattr(self, attr) is None:
                    setattr(self, attr, self.kalshi.open_sports_markets() if venue == "kalshi" else self.poly.active_markets())
                found = adapter.find_game(s.event.home, s.event.away, getattr(self, attr), commence=s.event.commence, sibling_events=siblings, event=s.event)
            except Exception as e:
                log.debug("%s lookup failed: %s", venue, e)
                found = []
            if any(q.verification == "book_read" for q in found):
                s.quotes = [q for q in s.quotes if q.book != venue] + [q for q in found if q.verification == "book_read"]
            elif found and venue not in s.books():
                s.quotes.extend(found)      # indicative only: shown, never staked

    def profiles(self, event: Event) -> Tuple[TeamProfile, TeamProfile]:
        today = utcnow().date()
        spec = sports.get(event.sport)
        season_start = date(today.year, *spec.season_start_md)
        if season_start > today:
            season_start = date(today.year - 1, *spec.season_start_md)
        home = TeamProfile(event.sport, event.home, today, season_start, source="live", event_id=event.id)
        away = TeamProfile(event.sport, event.away, today, season_start, source="live", event_id=event.id)
        from . import sources
        gated: List[str] = []
        for key, adapter, wanted in (("espn", self.espn, True), ("mlb_statsapi", self.mlb, event.sport == "mlb"), ("nhl_api", self.nhl, event.sport == "nhl")):
            if not wanted:
                continue
            if not sources.allowed(key, self.settings):
                gated.append(key)                 # no request at all; the reason goes on the profile below
                continue
            try:
                adapter.enrich(event, home, away)
            except Exception as e:
                log.warning("%s enrich failed for %s: %s", key, event.label(), e)
        for key, adapter in self.licensed.get(event.sport, []):
            if key != "nws" and any(p.source != "live" for p in (home, away)):
                continue                          # another source already filled these profiles: nothing is mixed in
            try:
                adapter.enrich(event, home, away)
            except Exception as e:
                log.warning("%s enrich failed for %s: %s", key, event.label(), e)
        for prof in (home, away):
            if prof.source == "live":             # nothing filled it
                prof.notes.append("No team or player statistics for this game: no data source that this build may use covers this league yet.")
            prof.notes.extend(sources.gate_reason(k) for k in gated)
        return home, away

    def results(self, sport: str, days_from: int = 2) -> List[Tuple[str, float, float]]:
        out: List[Tuple[str, float, float]] = []
        for lk in self._league_keys(sport):
            try:
                out.extend(self.odds.scores(lk, days_from=min(3, max(1, int(days_from)))))
            except Exception as e:
                log.warning("scores fetch failed for %s: %s", lk, e)
        return out
