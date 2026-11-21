"""
CollegeBasketballData (api.collegebasketballdata.com): college basketball games and player game statistics. Commercial
use is permitted by its terms (terms read 2026-11-19); no bulk redistribution. Needs a free API key in CBBD_API_KEY.

  GET /teams                          school names
  GET /games?season=&team=            games with homePoints / awayPoints
  GET /games/players?season=&team=    per game: players [{athleteId, name, points, minutes, ...}]

Like data/cfbd.py, the field names are from the documentation (read 2026-11-20) and were NOT checked against a live
response in this build, so each one is read defensively. The team resolution and profile fields are CollegeData's.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from .cfbd import CollegeData, num

FIELDS = {"points": "PTS", "assists": "AST", "steals": "STL", "blocks": "BLK", "turnovers": "TO", "minutes": "MIN", "rebounds": "REB", "threePointFieldGoals": "3PM"}


class CollegeBasketballData(CollegeData):
    source, sport, name, key_env = "cbbd", "ncaamb", "CollegeBasketballData", "CBBD_API_KEY"
    base = "https://api.collegebasketballdata.com"

    def season(self, when: datetime) -> int:
        return when.year + 1 if when.month >= 9 else when.year          # a season is named by the year it ends in

    def season_params(self, season: int) -> Dict[str, Any]:
        return {"season": season}

    def player_logs(self, prof: TeamProfile, school: str, season: int, by_id: Dict[Any, Dict[str, Any]]) -> None:
        for game in self._get("/games/players", {"season": season, "team": school}, f"players:{school}:{season}", 12 * 3600) or []:
            g = by_id.get(game.get("gameId", game.get("id")))
            if g is None or str(game.get("team") or school) != school:
                continue
            is_home = g["home"] == prof.team
            for a in game.get("players") or []:
                name = str(a.get("name") or "")
                stats = {k: v for f, k in FIELDS.items() if (v := num(a.get(f))) is not None}
                if not name or not stats or not stats.get("MIN"):
                    continue                                              # a player with no minutes did not play: no row, never a zero
                if all(k in stats for k in ("PTS", "REB", "AST")):
                    stats.update({"PRA": stats["PTS"] + stats["REB"] + stats["AST"], "PR": stats["PTS"] + stats["REB"], "PA": stats["PTS"] + stats["AST"], "RA": stats["REB"] + stats["AST"]})
                prof.add_player_game(name, PlayerGame(g["date"], g["away"] if is_home else g["home"], is_home, stats, {"game_id": g["id"]}),
                                     PlayerInfo(name, "", "player", None, {"cbbd_id": a.get("athleteId"), "source": "cbbd"}))
