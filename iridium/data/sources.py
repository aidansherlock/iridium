"""
The source registry: every host Iridium may talk to, and whether the paid build may use it.

This is the source policy in code (docs/DATA_LICENSES.md is the same table for people). It records a TERMS REVIEW, not
legal clearance: each entry says when its terms were read, never that a source is "licensed" or "cleared".

  LICENSE_MODE=commercial   (the default, and what a release build runs) only sources with status "allowed" or
                            "user_outbound" make a request. Anything else makes no request at all.
  LICENSE_MODE=personal     the owner's own machine: every registered source may be used.

A host that is not in the registry is unverified and is never called, in either mode. The single enforcement point is
`check()`, called by data.http.Http before every request; the two callers that use urllib directly (the key check and the
optional AI writer) call it themselves.
"""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

ALLOWED, NOT_ALLOWED, NEEDS_PERMISSION, USER_OUTBOUND, UNVERIFIED = "allowed", "not_allowed", "needs_permission", "user_outbound", "unverified"
TERMS_READ = "2026-11-19"        # the date of the terms review this table records


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    hosts: Tuple[str, ...]
    takes: str                    # what Iridium takes from it
    status: str
    attribution: str = ""         # shown word for word on the Credits screen when not empty
    retention: str = ""
    terms_url: str = ""
    terms_read: str = TERMS_READ
    why: str = ""                 # one plain sentence for the interface when the source is gated


RETROSHEET_NOTICE = ("The information used here was obtained free of charge from and is copyrighted by Retrosheet. "
                     "Interested parties may contact Retrosheet at www.retrosheet.org.")

_S = [
    Source("odds_api", "The Odds API", ("api.the-odds-api.com",), "odds, scores and player props from every listed book and venue", ALLOWED,
           "", "display, storage, derived values and model training; never exposed as a raw feed, export or API", "https://the-odds-api.com/terms-and-conditions.html"),
    Source("cfbd", "CollegeFootballData", ("api.collegefootballdata.com", "apinext.collegefootballdata.com"), "college football games and player game statistics", ALLOWED,
           "College football data from CollegeFootballData.com.", "no bulk redistribution", "https://collegefootballdata.com/"),
    Source("cbbd", "CollegeBasketballData", ("api.collegebasketballdata.com",), "college basketball games and player game statistics", ALLOWED,
           "College basketball data from CollegeBasketballData.com.", "no bulk redistribution", "https://collegebasketballdata.com/"),
    Source("nflverse", "nflverse", ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com", "raw.githubusercontent.com"),
           "NFL schedules, player IDs, weekly player statistics and play-by-play", ALLOWED,
           "NFL data from nflverse, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). FTN Data via nflverse (CC BY-SA 4.0).",
           "credit and licence link kept with the data", "https://github.com/nflverse/nflverse-data"),
    Source("retrosheet", "Retrosheet", ("www.retrosheet.org", "retrosheet.org"), "MLB game logs from past seasons", ALLOWED, RETROSHEET_NOTICE,
           "the notice is shown wherever the data is", "https://www.retrosheet.org/notice.txt"),
    Source("chadwick", "Chadwick Bureau register", (), "baseball player ID crosswalk", ALLOWED,
           "Player identifiers from the Chadwick Bureau register, Open Data Commons Attribution License (ODC-BY 1.0).", "credit kept with the data",
           "https://github.com/chadwickbureau/register"),
    Source("lahman", "Lahman Baseball Database", (), "MLB season totals by team from past seasons", ALLOWED,
           "Season statistics from the Lahman Baseball Database, Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0).", "credit kept with the data",
           "https://sabr.org/lahman-database/"),
    Source("nws", "National Weather Service", ("api.weather.gov",), "hourly forecast at outdoor venues", ALLOWED,
           "Weather forecasts from the National Weather Service (public domain). No endorsement by the National Weather Service is implied.", "", "https://www.weather.gov/disclaimer"),
    Source("visual_crossing", "Visual Crossing", ("weather.visualcrossing.com",), "weather forecast (free tier); no adapter in this build", ALLOWED,
           "Weather Data Provided by Visual Crossing (https://www.visualcrossing.com/).", "forecasts refreshed within 6 hours", "https://www.visualcrossing.com/weather-services-terms/"),
    Source("espn", "ESPN", ("site.api.espn.com", "site.web.api.espn.com", "a.espncdn.com"), "team schedules, statistics, rosters, player game logs, crest images", NOT_ALLOWED,
           why="ESPN's terms do not allow this use in a paid product"),
    Source("mlb_statsapi", "MLB Stats API", ("statsapi.mlb.com",), "probable starters, game logs, team lines", NOT_ALLOWED, why="MLB's terms do not allow this use in a paid product"),
    Source("savant", "Baseball Savant", ("baseballsavant.mlb.com",), "pitch-level rows for the zone maps", NOT_ALLOWED, why="MLB's terms do not allow this use in a paid product"),
    Source("nhl_api", "NHL API", ("api-web.nhle.com",), "standings, schedules, club statistics, player game logs", NOT_ALLOWED, why="the NHL's terms do not allow this use in a paid product"),
    Source("nba_stats", "stats.nba.com", ("stats.nba.com",), "nothing (never used)", NOT_ALLOWED, why="the NBA's terms do not allow this use in a paid product"),
    Source("kalshi", "Kalshi (direct API)", ("api.elections.kalshi.com", "assets.kalshi.com"),
           "market list and order book for a bound contract; settlement-rule PDFs are cited at assets.kalshi.com and are not fetched in commercial mode", NEEDS_PERMISSION,
           why="Kalshi's API agreement limits it to a member's own trading; showing it to users needs Kalshi's written permission"),
    Source("polymarket", "Polymarket (Gamma and CLOB APIs)", ("gamma-api.polymarket.com", "clob.polymarket.com"), "market list and order book for a bound market", NEEDS_PERMISSION,
           why="showing Polymarket's API data to users needs Polymarket's written permission"),
    Source("polymarket_us", "Polymarket US (public market API)", ("gateway.polymarket.us",), "results, start times and pre-start prices of markets in your own imported history", NEEDS_PERMISSION,
           why="using Polymarket US's API data in a paid product needs Polymarket's written permission"),
    Source("alerts", "Your alert service (Discord, ntfy, Pushover, Telegram)", ("discord.com", "discordapp.com", "ntfy.sh", "api.pushover.net", "api.telegram.org"),
           "nothing: Iridium sends your own alert text to the service you configured", USER_OUTBOUND),
    Source("analyst", "Anthropic API (optional AI explanations, your own key)", ("api.anthropic.com",),
           "nothing: when you add your own key, a packet of derived numbers (never your stake or bankroll) is sent and a written explanation comes back", USER_OUTBOUND),
]
SOURCES: Dict[str, Source] = {s.key: s for s in _S}
# GitHub hosts carry more than one allowed source (nflverse, Chadwick register, Lahman CSV mirror); the host maps to the first.
_BY_HOST: Dict[str, Source] = {}
for _s in _S:
    for _h in _s.hosts:
        _BY_HOST.setdefault(_h, _s)
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Paid vendors that could replace the gated feeds. Listed for the owner; no adapter is built until one is bought.
CANDIDATE_VENDORS = ["STAT-API", "SportsDataIO", "TheRundown Pro", "football-data.org"]

NOTICES = [
    "Iridium is for information only. Nothing here is a guarantee of profit, and Iridium never places a bet.",
    "You must be 21 or older, or the legal betting age in your state.",
    "Gambling problem? Call or TEXT 1-800-GAMBLER.",
    "Odds and statistics are unofficial and may be delayed.",
    "Names of sportsbooks, leagues and teams are used for identification only. Iridium has no affiliation with them and is not endorsed by them.",
]


class SourceGated(RuntimeError):
    """A request was refused before it was sent: the source is gated in this licence mode, or the host is not registered."""

    def __init__(self, source: str, reason: str):
        super().__init__(f"{source}: {reason}")
        self.source, self.reason = source, reason


def license_mode(settings: Any = None) -> str:
    if settings is None:
        from ..config import settings as settings          # noqa: PLW0127  the process settings
    return "personal" if str(getattr(settings, "license_mode", "commercial")).lower() == "personal" else "commercial"


def direct_venue_allowed(settings: Any) -> bool:
    """May Iridium call Kalshi's and Polymarket's own APIs? Only on the owner's machine (personal mode)."""
    return getattr(settings, "license_mode", "commercial") == "personal"


def source_for_host(host: str) -> Optional[Source]:
    return _BY_HOST.get((host or "").lower())


def allowed(key: str, settings: Any = None) -> bool:
    s = SOURCES.get(key)
    if s is None:
        return False
    return s.status in (ALLOWED, USER_OUTBOUND) or license_mode(settings) == "personal"


def gate_reason(key: str) -> str:
    """One sentence for the coverage block: what is missing and why. Never offers a substitute."""
    s = SOURCES[key]
    return f"Not available in this build: {s.name} ({s.takes}). {s.why[:1].upper() + s.why[1:]} (terms read {s.terms_read})."


def check(url: str, source: Optional[str] = None, settings: Any = None) -> Source:
    """Raise SourceGated unless this request may be sent. `source` names the registry entry when the host is the user's
    own choice (an alert server, a venue base URL from .env); otherwise the host decides."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if source is None and host in LOCAL_HOSTS:
        return Source("local", "this computer", (host,), "", ALLOWED)
    s = SOURCES.get(source) if source else source_for_host(host)
    if s is None:
        raise SourceGated(host or "unknown host", "this host is not in the source registry, so no request is made")
    if not allowed(s.key, settings):
        raise SourceGated(s.name, s.why or "not allowed in this build")
    return s


def table(settings: Any = None) -> List[Dict[str, Any]]:
    """The registry as rows, for the Credits screen, /api/health and the docs test."""
    return [{"key": s.key, "name": s.name, "hosts": list(s.hosts), "takes": s.takes, "status": s.status, "active": allowed(s.key, settings),
             "attribution": s.attribution, "retention": s.retention, "terms_url": s.terms_url, "terms_read": s.terms_read, "why": s.why} for s in _S]


def credits() -> List[str]:
    """Every attribution line, word for word, in registry order."""
    return [s.attribution for s in _S if s.attribution]
