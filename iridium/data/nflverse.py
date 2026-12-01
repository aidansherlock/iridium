"""
nflverse (github.com/nflverse/nflverse-data release files, CC BY 4.0): the NFL source whose terms allow a paid product.

  schedules/games.csv.gz                  every game with final score, closing spread and total, rest days, roof
  stats_player/stats_player_week_Y.csv.gz one row per player per game: passing, rushing, receiving, defence, kicking
  players/players.csv.gz                  the player table with the league's own ID (gsis_id) and other providers' IDs
  pbp/play_by_play_Y.csv.gz               play by play (used for first and last touchdown scorers when grading)
  snap_counts/snap_counts_Y.csv.gz        snaps per player per game (who took part; a zero-snap row = dressed, did not play)

Files are saved under data/sources/nflverse and re-read from disk until they are older than their limit; the file's
own time is the fetch time. Column names were read from the real files on 2026-11-20. Credit: "NFL data from nflverse".
"""
from __future__ import annotations

import csv
import gzip
import io
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..models import Event
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from . import licensed
from .http import Http
from .store import Store

log = logging.getLogger("iridium.nflverse")
REL = "https://github.com/nflverse/nflverse-data/releases/download"
TEAMS = {"ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens", "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
         "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys", "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
         "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars", "KC": "Kansas City Chiefs", "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers",
         "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings", "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
         "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers", "SEA": "Seattle Seahawks", "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers",
         "TEN": "Tennessee Titans", "WAS": "Washington Commanders"}
ABBR = {v: k for k, v in TEAMS.items()}
# weekly-stats column -> our stat key (stats.windows.STAT_CHIPS)
STAT_COLS = {"passing_yards": "PASS_YDS", "passing_tds": "PASS_TD", "completions": "CMP", "attempts": "ATT", "passing_interceptions": "INT", "rushing_yards": "RUSH_YDS",
             "carries": "RUSH_ATT", "rushing_tds": "RUSH_TD", "receptions": "REC", "receiving_yards": "REC_YDS", "targets": "TGT", "receiving_tds": "REC_TD"}
TD_COLS = ("rushing_tds", "receiving_tds", "special_teams_tds", "def_tds", "fumble_recovery_tds")      # touchdowns a player SCORED (a passing TD is the receiver's)
ROLE = {"QB": "passer", "RB": "rusher", "WR": "receiver", "TE": "receiver"}
GRADE_COLS = ("fg_made", "pat_made", "def_sacks", "def_tackles_solo", "def_tackle_assists", "def_interceptions")      # kicking and defensive props (engine/propgrade.py)
KEEP = ("player_id", "player_display_name", "position", "position_group", "season", "week", "season_type", "game_id", "team", "opponent_team") + tuple(STAT_COLS) + TD_COLS + GRADE_COLS


def season_of(when: datetime) -> int:
    return when.year if when.month >= 3 else when.year - 1


def _f(v: Any) -> float:
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


class NFLVerse:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None, cache_dir: Optional[Path] = None):
        self.http = http or Http(store, timeout=60, retries=1)
        self.dir = Path(cache_dir) if cache_dir else licensed.cache_dir() / "nflverse"
        self._mem: Dict[str, List[Dict[str, str]]] = {}

    def _rows(self, tag: str, name: str, max_age_s: float, keep: Optional[Iterable[str]] = None) -> List[Dict[str, str]]:
        if name in self._mem:
            return self._mem[name]
        raw = licensed.cached_file(self.http, f"{REL}/{tag}/{name}", self.dir / name, max_age_s)
        rows: List[Dict[str, str]] = []
        if raw:
            try:
                text = gzip.decompress(raw).decode("utf-8", "replace") if name.endswith(".gz") else raw.decode("utf-8", "replace")
                keep = set(keep) if keep else None
                for r in csv.DictReader(io.StringIO(text)):
                    rows.append({k: v for k, v in r.items() if keep is None or k in keep})
            except (OSError, csv.Error, EOFError) as e:
                log.warning("nflverse %s unreadable: %s", name, e)
        self._mem[name] = rows
        return rows

    def games(self) -> List[Dict[str, str]]:
        return self._rows("schedules", "games.csv.gz", 6 * 3600)

    def week_stats(self, season: int) -> List[Dict[str, str]]:
        return self._rows("stats_player", f"stats_player_week_{season}.csv.gz", 6 * 3600, KEEP)

    def players(self) -> List[Dict[str, str]]:
        return self._rows("players", "players.csv.gz", 7 * 86400, ("gsis_id", "display_name", "first_name", "last_name", "suffix", "birth_date", "position", "latest_team", "last_season",
                                                                  "espn_id", "pfr_id", "status"))

    def snap_counts(self, season: int) -> List[Dict[str, str]]:
        """Snaps per player per game. A row with zero snaps is a player who dressed and did not play; no row is no information."""
        return self._rows("snap_counts", f"snap_counts_{season}.csv.gz", 6 * 3600, ("game_id", "pfr_player_id", "player", "team", "offense_snaps", "defense_snaps", "st_snaps"))

    def pbp(self, season: int) -> List[Dict[str, str]]:
        return self._rows("pbp", f"play_by_play_{season}.csv.gz", 6 * 3600, ("game_id", "play_id", "qtr", "game_seconds_remaining", "touchdown", "td_player_id", "td_player_name", "td_team",
                                                                             "posteam", "desc", "play_type"))

    # ------------------------------------------------------------------ enrich
    def finished_games(self, seasons: Iterable[int]) -> List[Dict[str, Any]]:
        want = {str(s) for s in seasons}
        out = []
        for g in self.games():
            if g.get("season") not in want or g.get("home_score") in (None, "") or g.get("away_score") in (None, ""):
                continue
            home, away = TEAMS.get(g.get("home_team", "")), TEAMS.get(g.get("away_team", ""))
            if not home or not away:
                continue
            try:
                d = date.fromisoformat(g["gameday"])
            except (KeyError, ValueError):
                continue
            # nflverse spread_line is the home team's expected margin (positive = home favoured); a betting line is its negative
            out.append({"id": g["game_id"], "date": d, "home": home, "away": away, "home_score": _f(g["home_score"]), "away_score": _f(g["away_score"]),
                        "spread_home": (-_f(g["spread_line"]) if g.get("spread_line") not in (None, "") else None),
                        "total_line": (_f(g["total_line"]) if g.get("total_line") not in (None, "") else None)})
        return out

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        if ABBR.get(event.home) is None or ABBR.get(event.away) is None:
            log.info("nflverse: unknown team in %s", event.label())
            return
        season = season_of(event.commence)
        games = self.finished_games((season, season - 1))
        by_id = {g["id"]: g for g in games}
        stats = self.week_stats(season) + self.week_stats(season - 1)
        for prof in (home, away):
            n = licensed.fill_team_form(prof, event.sport, games, event.commence, "nflverse")
            if not n:
                prof.notes.append("No finished games for this team in the nflverse schedule yet.")
            self._player_logs(prof, ABBR[prof.team], season, stats, by_id)

    def _player_logs(self, prof: TeamProfile, abbr: str, season: int, stats: List[Dict[str, str]], by_id: Dict[str, Dict[str, Any]]) -> None:
        latest: Dict[str, Dict[str, str]] = {}                       # player id -> the row of his most recent game
        for r in stats:
            cur = latest.get(r["player_id"])
            if cur is None or (r["season"], int(r["week"] or 0)) > (cur["season"], int(cur["week"] or 0)):
                latest[r["player_id"]] = r
        roster = {pid for pid, r in latest.items() if r["team"] == abbr and r["season"] == str(season) and r.get("position_group") in ROLE}
        order: Dict[str, int] = {}
        for r in stats:
            if r["player_id"] not in roster:
                continue
            g = by_id.get(r["game_id"])
            if g is None:
                continue
            vals = {k: _f(r.get(c)) for c, k in STAT_COLS.items()}
            vals["TD"] = sum(_f(r.get(c)) for c in TD_COLS)
            vals["RUSH_REC_YDS"] = vals["RUSH_YDS"] + vals["REC_YDS"]
            team_full = TEAMS.get(r["team"], r["team"])
            name = r["player_display_name"]
            order[name] = order.get(name, 0) + 1
            prof.add_player_game(name, PlayerGame(g["date"], TEAMS.get(r["opponent_team"], r["opponent_team"]), g["home"] == team_full, vals,
                                                  {"game_id": r["game_id"], "week": r["week"], "season_type": r["season_type"]}),
                                 PlayerInfo(name, r.get("position") or "", ROLE.get(r.get("position_group") or "", "player"), None, {"gsis_id": r["player_id"], "source": "nflverse"}))
        if not roster:
            prof.notes.append("No player game logs for this team in the nflverse weekly file yet.")
