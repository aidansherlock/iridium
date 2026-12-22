"""
CollegeFootballData (api.collegefootballdata.com): college football games and player game statistics. Commercial use is
permitted by its terms (terms read 2026-11-19); no bulk redistribution. Needs a free API key in CFBD_API_KEY.

  GET /teams                         school names (to map "Ohio State Buckeyes" to the school "Ohio State")
  GET /games?year=&team=             games with homePoints / awayPoints
  GET /games/players?year=&team=     per game: teams > categories > types > athletes {id, name, stat}

Endpoint paths and field names are from the provider's documentation (read 2026-11-20). They were NOT checked against
a live response in this build (no key was available), so every field is read defensively and a missing one is skipped.
`CollegeData` is shared with data/cbbd.py: same key header, same team resolution, same profile fields.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from ..models import Event, parse_iso
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from . import licensed
from . import names as nm
from .http import Http
from .store import Store

log = logging.getLogger("iridium.collegedata")
FOOTBALL_TYPES = {("passing", "YDS"): "PASS_YDS", ("passing", "TD"): "PASS_TD", ("passing", "INT"): "INT", ("rushing", "YDS"): "RUSH_YDS", ("rushing", "CAR"): "RUSH_ATT",
                  ("rushing", "TD"): "RUSH_TD", ("receiving", "REC"): "REC", ("receiving", "YDS"): "REC_YDS", ("receiving", "TD"): "REC_TD"}


def num(v: Any) -> Optional[float]:
    """A number from a value, or from the usual sub-object ({"total": 7}, {"made": 2})."""
    if isinstance(v, dict):
        v = v.get("total", v.get("made", v.get("value")))
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


class CollegeData:
    source, sport, name, key_env = "cfbd", "ncaaf", "CollegeFootballData", "CFBD_API_KEY"
    base = "https://api.collegefootballdata.com"

    def __init__(self, api_key: str = "", store: Optional[Store] = None, http: Optional[Http] = None):
        self.key = api_key
        self.http = http or Http(store)
        self._schools: Optional[List[str]] = None

    def _get(self, path: str, params: Dict[str, Any], cache_key: str, max_age: float) -> Any:
        return self.http.get_json(self.base + path, params, cache_key=f"{self.source}:{cache_key}", max_age=max_age, headers={"Authorization": f"Bearer {self.key}"})

    def season(self, when: datetime) -> int:
        return when.year if when.month >= 7 else when.year - 1

    def season_params(self, season: int) -> Dict[str, Any]:
        return {"year": season}

    def school(self, team: str) -> Optional[str]:
        """The provider's school name for one of our team names: the longest school whose words open the team name
        ("Ohio State Buckeyes" -> "Ohio State", never "Ohio"). No guess when nothing opens it."""
        if self._schools is None:
            data = self._get("/teams", {}, "teams", 7 * 86400) or []
            self._schools = sorted({str(t.get("school") or t.get("team") or t.get("name") or "") for t in data if isinstance(t, dict)} - {""})
        words = nm.normalize(team).split()
        best = None
        for s in self._schools:
            sw = nm.normalize(s).split()
            if sw and words[:len(sw)] == sw and (best is None or len(sw) > len(nm.normalize(best).split())):
                best = s
        if best is not None:
            n = len(nm.normalize(best).split())
            nxt = words[n] if len(words) > n else ""
            # "Michigan St Spartans" opens with "Michigan", but its next word is short for the next word of "Michigan State": two
            # schools fit, so none is chosen
            if nxt and any(sw[:n] == words[:n] and len(sw) > n and sw[n] != nxt and (sw[n].startswith(nxt) or nxt.startswith(sw[n])) for sw in (nm.normalize(s).split() for s in self._schools)):
                return None
        return best

    def games(self, school: str, season: int) -> List[Dict[str, Any]]:
        out = []
        for g in self._get("/games", {**self.season_params(season), "team": school}, f"games:{school}:{season}", 6 * 3600) or []:
            hp, ap = num(g.get("homePoints")), num(g.get("awayPoints"))
            if hp is None or ap is None or not g.get("startDate"):
                continue
            try:
                d = parse_iso(str(g["startDate"])).date()
            except ValueError:
                continue
            out.append({"id": g.get("id"), "date": d, "home": str(g.get("homeTeam")), "away": str(g.get("awayTeam")), "home_score": hp, "away_score": ap})
        return out

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        if not self.key:
            for prof in (home, away):
                prof.notes.append(f"{self.name} is not connected: add a free API key as {self.key_env} to load records and player game logs for this league.")
            return
        season = self.season(event.commence)
        schools = {prof.team: self.school(prof.team) for prof in (home, away)}
        full = {s: t for t, s in schools.items() if s}                     # the two event teams keep our own names; other opponents keep the school name
        for prof in (home, away):
            school = schools[prof.team]
            if not school:
                prof.notes.append(f"{self.name} has no school matching {prof.team}.")
                continue
            games = [dict(g, home=full.get(g["home"], g["home"]), away=full.get(g["away"], g["away"])) for s in (season, season - 1) for g in self.games(school, s)]
            licensed.fill_team_form(prof, event.sport, games, event.commence, self.source)
            try:
                self.player_logs(prof, school, season, {g["id"]: g for g in games})
            except Exception as e:                                         # noqa: BLE001  a failed player call leaves the team data intact
                log.warning("%s player logs failed for %s: %s", self.source, school, e)
                prof.notes.append("Player game logs could not be loaded this scan.")

    def player_logs(self, prof: TeamProfile, school: str, season: int, by_id: Dict[Any, Dict[str, Any]]) -> None:
        for game in self._get("/games/players", {**self.season_params(season), "team": school}, f"players:{school}:{season}", 12 * 3600) or []:
            g = by_id.get(game.get("id"))
            if g is None:
                continue
            for side in game.get("teams") or []:
                if str(side.get("team") or side.get("school")) != school:
                    continue
                per: Dict[str, Dict[str, float]] = {}
                ids: Dict[str, Any] = {}
                for cat in side.get("categories") or []:
                    for typ in cat.get("types") or []:
                        for a in typ.get("athletes") or []:
                            name, stat = str(a.get("name") or ""), a.get("stat")
                            if not name or name.strip().lower() == "team":
                                continue
                            ids[name] = a.get("id")
                            if (cat.get("name"), typ.get("name")) == ("passing", "C/ATT") and isinstance(stat, str) and "/" in stat:
                                c, att = (num(x) for x in stat.split("/", 1))
                                if c is not None and att is not None:
                                    per.setdefault(name, {}).update({"CMP": c, "ATT": att})
                                continue
                            key, v = FOOTBALL_TYPES.get((cat.get("name"), typ.get("name"))), num(stat)
                            if key and v is not None:
                                per.setdefault(name, {})[key] = v
                for name, stats in per.items():
                    stats["RUSH_REC_YDS"] = stats.get("RUSH_YDS", 0.0) + stats.get("REC_YDS", 0.0)
                    stats["TD"] = stats.get("RUSH_TD", 0.0) + stats.get("REC_TD", 0.0)
                    role = "passer" if "PASS_YDS" in stats else ("rusher" if stats.get("RUSH_ATT", 0) >= stats.get("REC", 0) else "receiver")
                    is_home = g["home"] == prof.team
                    prof.add_player_game(name, PlayerGame(g["date"], g["away"] if is_home else g["home"], is_home, stats, {"game_id": game.get("id")}),
                                         PlayerInfo(name, "", role, None, {f"{self.source}_id": ids.get(name), "source": self.source}))
