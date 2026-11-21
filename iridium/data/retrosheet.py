"""
Retrosheet game logs (www.retrosheet.org/gamelogs/gl{YEAR}.zip): MLB results from PAST seasons, with the starters.

    The information used here was obtained free of charge from and is copyrighted by Retrosheet.
    Interested parties may contact Retrosheet at www.retrosheet.org.

Retrosheet publishes a season after it ends, so this is history, not this season: it fills the played-games log
(records, head-to-head, starters faced) and writes no current-season aggregate. The notice above travels with the
data: it is added to the profile's notes, which the Stats tab and the coverage block print.

Game-log fields used (glfields.txt, 1-based): 1 date yyyymmdd, 2 game number, 4 visiting team, 7 home team,
10 visiting score, 11 home score, 103 visiting starter name, 105 home starter name.
"""
from __future__ import annotations

import csv
import io
import logging
import zipfile
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models import Event
from ..stats.profile import TeamProfile
from . import licensed
from .http import Http
from .sources import RETROSHEET_NOTICE
from .store import Store

log = logging.getLogger("iridium.retrosheet")
URL = "https://www.retrosheet.org/gamelogs/gl{year}.zip"
TEAMS = {"ANA": "Los Angeles Angels", "ARI": "Arizona Diamondbacks", "ATL": "Atlanta Braves", "BAL": "Baltimore Orioles", "BOS": "Boston Red Sox", "CHA": "Chicago White Sox",
         "CHN": "Chicago Cubs", "CIN": "Cincinnati Reds", "CLE": "Cleveland Guardians", "COL": "Colorado Rockies", "DET": "Detroit Tigers", "HOU": "Houston Astros",
         "KCA": "Kansas City Royals", "LAN": "Los Angeles Dodgers", "MIA": "Miami Marlins", "MIL": "Milwaukee Brewers", "MIN": "Minnesota Twins", "NYA": "New York Yankees",
         "NYN": "New York Mets", "OAK": "Athletics", "ATH": "Athletics", "PHI": "Philadelphia Phillies", "PIT": "Pittsburgh Pirates", "SDN": "San Diego Padres",
         "SEA": "Seattle Mariners", "SFN": "San Francisco Giants", "SLN": "St. Louis Cardinals", "TBA": "Tampa Bay Rays", "TEX": "Texas Rangers", "TOR": "Toronto Blue Jays",
         "WAS": "Washington Nationals"}
SAME = {"Oakland Athletics": "Athletics", "St Louis Cardinals": "St. Louis Cardinals"}


class Retrosheet:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None, cache_dir: Optional[Path] = None):
        self.http = http or Http(store, timeout=60, retries=1)
        self.dir = Path(cache_dir) if cache_dir else licensed.cache_dir() / "retrosheet"

    def season(self, year: int) -> List[Dict[str, Any]]:
        raw = licensed.cached_file(self.http, URL.format(year=year), self.dir / f"gl{year}.zip", 30 * 86400)
        if not raw:
            return []
        out: List[Dict[str, Any]] = []
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                text = z.read(z.namelist()[0]).decode("latin-1")
        except (zipfile.BadZipFile, IndexError, KeyError) as e:
            log.warning("retrosheet gl%s unreadable: %s", year, e)
            return []
        for f in csv.reader(io.StringIO(text)):
            try:
                home, away = TEAMS.get(f[6]), TEAMS.get(f[3])
                if not home or not away:
                    continue
                out.append({"date": date(int(f[0][:4]), int(f[0][4:6]), int(f[0][6:8])), "game_number": f[1], "home": home, "away": away, "home_score": float(f[10]), "away_score": float(f[9]),
                            "home_starter": f[104] or None, "away_starter": f[102] or None})
            except (IndexError, ValueError):
                continue
        return out

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        rename = {SAME.get(p.team, p.team): p.team for p in (home, away)}       # the event's own spelling of its two teams
        games = [dict(g, home=rename.get(g["home"], g["home"]), away=rename.get(g["away"], g["away"]))
                 for year in (event.commence.year - 1, event.commence.year - 2) for g in self.season(year)]
        for prof in (home, away):
            n = licensed.fill_team_form(prof, "mlb", games, event.commence, "retrosheet", history_only=True)
            if n:
                prof.notes.append(f"Records here are from past seasons only ({event.commence.year - 2} and {event.commence.year - 1}); this season's games are not included.")
                prof.notes.append(RETROSHEET_NOTICE)
