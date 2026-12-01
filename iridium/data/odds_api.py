"""
The Odds API adapter (the-odds-api.com).

One call per league returns every bookmaker's prices for every upcoming
game, including:
  * Pinnacle            (region `eu`)        : the reference book
  * US soft books       (region `us`)        : DraftKings, FanDuel, BetMGM, Caesars, ...
  * Kalshi & Polymarket (region `us_ex`)     : prediction markets
  * Novig / ProphetX    (region `us_ex`)     : exchanges, useful for fair-price checks

Credit cost = (#regions) x (#markets) per league per call, plus 2 per league
for scores. With the default 3 regions x 3 markets that is 11 credits per
league per scan, 33 for the default NFL/NBA/NHL scope: the free plan
(500/month) covers about 15 of those, a 20,000-credit plan about 20 a day
(docs/DATA_SOURCES.md, "Credit budgeting"). Iridium
tracks `x-requests-remaining` and shows it on the dashboard.

Historical snapshots (`/historical/...`) cost 10x and are optional; Iridium
builds its own history simply by scanning regularly.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .. import sports
from ..markets import book_class
from ..models import Event, Quote, Snapshot, parse_iso, utcnow
from .http import Http, HttpError
from .store import Store

log = logging.getLogger("iridium.oddsapi")
BASE = "https://api.the-odds-api.com/v4"
OUT_OF_CREDITS = "The Odds API has no credits left on this key. Scans resume when the plan's credits renew, or on a larger plan."


class OddsAPI:
    def __init__(self, api_key: str, regions: str = "us,eu,us_ex", markets: str = "h2h,spreads,totals", store: Optional[Store] = None, http: Optional[Http] = None):
        self.key = api_key
        self.regions = regions
        self.markets = markets
        self.http = http or Http(store)
        self.remaining: Optional[int] = None
        self.used: Optional[int] = None
        self.last_cost: Optional[int] = None      # x-requests-last: what the most recent call cost (None when the header is absent)
        self.store = store

    def _track(self) -> None:
        h = self.http.last_headers
        try:
            if "x-requests-remaining" in h:
                self.remaining = int(float(h["x-requests-remaining"]))
            if "x-requests-used" in h:
                self.used = int(float(h["x-requests-used"]))
            self.last_cost = int(float(h["x-requests-last"])) if h.get("x-requests-last") not in (None, "") else None
            if self.store and self.remaining is not None:
                self.store.meta_set("odds_api_remaining", str(self.remaining))
            if self.store and getattr(self, "used", None) is not None:
                self.store.meta_set("odds_api_used", str(self.used))        # for the cost picture (iridium/newuser/cost.py)
        except ValueError:
            pass

    def _get(self, url: str, params: Dict[str, Any]) -> Any:
        """One request, with the credit count read whether it succeeds or is refused. A refusal for lack of credits is
        said as a sentence and the count reads 0; any other refusal is passed on unchanged."""
        try:
            return self.http.get_json(url, params)
        except HttpError as e:
            if "OUT_OF_USAGE_CREDITS" not in (e.text or ""):
                raise
            self.remaining = 0
            e.args = (OUT_OF_CREDITS,)
            raise
        finally:
            self._track()

    def sports(self, all_: bool = False) -> List[Dict[str, Any]]:
        data = self._get(f"{BASE}/sports", {"apiKey": self.key, "all": "true" if all_ else "false"})
        return data

    def odds(self, league_key: str, commence_from: Optional[datetime] = None, commence_to: Optional[datetime] = None,
             bookmakers: Optional[str] = None) -> List[Snapshot]:
        params: Dict[str, Any] = {"apiKey": self.key, "regions": self.regions, "markets": self.markets, "oddsFormat": "decimal", "dateFormat": "iso"}
        if bookmakers:
            params["bookmakers"] = bookmakers
            params.pop("regions", None)
        if commence_from:
            params["commenceTimeFrom"] = commence_from.strftime("%Y-%m-%dT%H:%M:%SZ")
        if commence_to:
            params["commenceTimeTo"] = commence_to.strftime("%Y-%m-%dT%H:%M:%SZ")
        data = self._get(f"{BASE}/sports/{league_key}/odds", params)
        return parse_odds(data or [], league_key)

    def event_odds(self, league_key: str, event_id: str, markets: Optional[str] = None, bookmakers: Optional[str] = None) -> Optional[Snapshot]:
        params = {"apiKey": self.key, "regions": self.regions, "markets": markets or self.markets, "oddsFormat": "decimal", "dateFormat": "iso"}
        if bookmakers:                       # up to 10 bookmakers cost the same as one region
            params["bookmakers"] = bookmakers
            params.pop("regions", None)
        data = self._get(f"{BASE}/sports/{league_key}/events/{event_id}/odds", params)
        snaps = parse_odds([data] if isinstance(data, dict) else data, league_key)
        return snaps[0] if snaps else None

    def event_props(self, league_key: str, event_id: str, markets: str, regions: str = "us") -> Dict[str, Any]:
        """Raw per-event odds JSON for player-prop markets (parsed by stats.props). Cost = #markets x #regions credits."""
        params = {"apiKey": self.key, "regions": regions, "markets": markets, "oddsFormat": "decimal", "dateFormat": "iso"}
        data = self._get(f"{BASE}/sports/{league_key}/events/{event_id}/odds", params)
        return data if isinstance(data, dict) else {}

    def event_markets(self, league_key: str, event_id: str, regions: str = "us") -> Dict[str, Any]:
        """Which market keys each book offers for one game (1 credit). Used to avoid asking for keys nobody offers."""
        data = self.http.get_json(f"{BASE}/sports/{league_key}/events/{event_id}/markets", {"apiKey": self.key, "regions": regions, "dateFormat": "iso"})
        self._track()
        return data if isinstance(data, dict) else {}

    def historical(self, league_key: str, at: datetime) -> List[Snapshot]:
        params = {"apiKey": self.key, "regions": self.regions, "markets": self.markets, "oddsFormat": "decimal", "dateFormat": "iso", "date": at.strftime("%Y-%m-%dT%H:%M:%SZ")}
        data = self._get(f"{BASE}/historical/sports/{league_key}/odds", params)
        payload = data.get("data", data) if isinstance(data, dict) else data
        ts = parse_iso(data["timestamp"]) if isinstance(data, dict) and data.get("timestamp") else at
        snaps = parse_odds(payload, league_key)
        for s in snaps:
            s.ts = ts
            for q in s.quotes:
                q.captured_ts = ts
        return snaps

    def scores(self, league_key: str, days_from: int = 2) -> List[Tuple[str, float, float]]:
        data = self._get(f"{BASE}/sports/{league_key}/scores", {"apiKey": self.key, "daysFrom": days_from, "dateFormat": "iso"})
        out: List[Tuple[str, float, float]] = []
        for g in data or []:
            if not g.get("completed"):
                continue
            hs = as_ = None
            for sc in g.get("scores") or []:
                if sc.get("name") == g.get("home_team"):
                    hs = float(sc.get("score"))
                elif sc.get("name") == g.get("away_team"):
                    as_ = float(sc.get("score"))
            if hs is not None and as_ is not None:
                out.append((g["id"], hs, as_))
        return out


def parse_odds(data: List[Dict[str, Any]], league_key: str) -> List[Snapshot]:
    """Turn The Odds API's JSON into Snapshots. Tolerant of missing fields."""
    sport = sports.sport_for_league(league_key) or league_key
    now = utcnow()
    out: List[Snapshot] = []
    for g in data or []:
        try:
            ev = Event(g["id"], sport, league_key, g["home_team"], g["away_team"], parse_iso(g["commence_time"]), "live", {"odds_api": g["id"]})
        except (KeyError, ValueError) as e:
            log.warning("skipping malformed event: %s", e)
            continue
        quotes: List[Quote] = []
        for bm in g.get("bookmakers") or []:
            book = bm.get("key")
            try:
                bts = parse_iso(bm["last_update"]) if bm.get("last_update") else None     # the bookmaker's own clock (None = not given)
            except ValueError:
                bts = None
            for m in bm.get("markets") or []:
                mk = m.get("key")
                if mk not in ("h2h", "spreads", "totals"):
                    continue
                try:
                    mts = parse_iso(m["last_update"]) if m.get("last_update") else bts
                except ValueError:
                    mts = bts
                for o in m.get("outcomes") or []:
                    try:
                        price = float(o["price"])
                        if price <= 1.0:
                            continue
                        # a prediction market's feed price is a displayed price, not an executable ask with size: indicative
                        quotes.append(Quote(book, mk, str(o["name"]), price, (float(o["point"]) if o.get("point") is not None else None), mts, now, "open",
                                            "indicative" if book_class(book) == "prediction" else "feed"))
                    except (KeyError, TypeError, ValueError):
                        continue
        if quotes:
            out.append(Snapshot(ev, now, quotes))
        else:
            out.append(Snapshot(ev, now, []))     # a valid "no markets" answer is different from a failed request
    return out
