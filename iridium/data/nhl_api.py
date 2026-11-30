"""
NHL API (api-web.nhle.com): free, official, no key.

Gives Iridium: standings (goals for/against, games, records), each club's
season schedule with scores, and club stats (goalies' save %: the likely
starter is the goalie with the most games; confirm on game day).
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, List, Optional

from ..models import Event, parse_iso
from ..stats.matchup import PastGame
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from ..stats.trends import Observation
from . import names as nm
from .http import Http
from .store import Store

log = logging.getLogger("iridium.nhl")
BASE = "https://api-web.nhle.com/v1"


class NHLAPI:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None):
        self.http = http or Http(store)
        self.store = store
        self._standings: Optional[Dict[str, Dict[str, Any]]] = None

    def standings(self) -> Dict[str, Dict[str, Any]]:
        if self._standings is None:
            data = self.http.get_json(f"{BASE}/standings/now", cache_key="nhl:standings", max_age=3 * 3600)
            out = {}
            for t in data.get("standings", []):
                name = (t.get("teamName") or {}).get("default") or (t.get("teamCommonName") or {}).get("default")
                if name:
                    out[name] = t
            self._standings = out
        return self._standings

    def find(self, name: str) -> Optional[Dict[str, Any]]:
        st = self.standings()
        m = nm.match(name, st.keys(), self.store, "nhl")
        return st.get(m) if m else None

    def schedule(self, abbr: str) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{BASE}/club-schedule-season/{abbr}/now", cache_key=f"nhl:sched:{abbr}", max_age=6 * 3600)
        out = []
        for g in data.get("games", []):
            if g.get("gameState") not in ("OFF", "FINAL"):
                continue
            h, a = g.get("homeTeam", {}), g.get("awayTeam", {})
            if h.get("score") is None or a.get("score") is None:
                continue
            out.append({"date": date.fromisoformat(g["gameDate"]), "home": (h.get("commonName") or h.get("placeName") or {}).get("default", h.get("abbrev")), "away": (a.get("commonName") or a.get("placeName") or {}).get("default", a.get("abbrev")),
                        "home_abbr": h.get("abbrev"), "away_abbr": a.get("abbrev"), "hs": float(h["score"]), "as": float(a["score"])})
        return out

    def club_stats(self, abbr: str) -> Dict[str, Any]:
        return self.http.get_json(f"{BASE}/club-stats/{abbr}/now", cache_key=f"nhl:clubstats:{abbr}", max_age=6 * 3600)

    def player_gamelog(self, pid: int, season: str, game_type: int = 2) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{BASE}/player/{pid}/game-log/{season}/{game_type}", cache_key=f"nhl:plog:{pid}:{season}:{game_type}", max_age=12 * 3600)
        return data.get("gameLog") or []

    def _player_logs(self, prof: TeamProfile, abbr: str, opp_abbr: Optional[str], opp_name: str) -> None:
        """Top-6 skaters by points plus the most-used goalie, this season and last."""
        cs = self.club_stats(abbr)
        skaters = sorted(cs.get("skaters") or [], key=lambda x: -(float(x.get("points") or 0)))[:6]
        goalies = sorted(cs.get("goalies") or [], key=lambda x: -(float(x.get("gamesPlayed") or 0)))[:1]
        season = str(cs.get("season") or "")
        if len(season) != 8:
            y = prof.season_start.year
            season = f"{y}{y + 1}"
        prev = f"{int(season[:4]) - 1}{int(season[4:]) - 1}"
        for order, sk in enumerate(skaters + goalies, start=1):
            pid = sk.get("playerId")
            if not pid:
                continue
            name = f"{(sk.get('firstName') or {}).get('default', '')} {(sk.get('lastName') or {}).get('default', '')}".strip() or str(pid)
            is_goalie = sk in goalies
            info = PlayerInfo(name, sk.get("positionCode", "G" if is_goalie else ""), "goalie" if is_goalie else "skater", 0 if is_goalie else order)
            for ssn in (season, prev):
                try:
                    rows = self.player_gamelog(int(pid), ssn)
                except Exception as e:
                    log.debug("NHL gamelog failed %s/%s: %s", pid, ssn, e)
                    continue
                for g in rows:
                    try:
                        when = date.fromisoformat(str(g.get("gameDate"))[:10])
                    except ValueError:
                        continue
                    opp_ab = g.get("opponentAbbrev")
                    cn = g.get("opponentCommonName")
                    opp = opp_name if (opp_abbr and opp_ab == opp_abbr) else ((cn.get("default") if isinstance(cn, dict) else None) or opp_ab or "?")
                    home = g.get("homeRoadFlag") == "H" if g.get("homeRoadFlag") else None
                    if is_goalie:
                        sa, ga = float(g.get("shotsAgainst") or 0), float(g.get("goalsAgainst") or 0)
                        stats = {"SAVES": sa - ga, "GA": ga, "SA": sa}
                    else:
                        toi = g.get("toi") or "0:00"
                        try:
                            mm, ss = toi.split(":")
                            toi_min = int(mm) + int(ss) / 60.0
                        except ValueError:
                            toi_min = 0.0
                        stats = {"PTS": float(g.get("points") or 0), "G": float(g.get("goals") or 0), "A": float(g.get("assists") or 0), "SOG": float(g.get("shots") or 0),
                                 "BLK": float(g.get("blockedShots") or 0), "PPP": float(g.get("powerPlayPoints") or 0), "TOI": round(toi_min, 1)}
                    prof.add_player_game(name, PlayerGame(when, opp or "?", home, stats, {}), info)
        for logs in prof.player_logs.values():
            logs.sort(key=lambda g: g.when)

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        ht, at = self.find(event.home), self.find(event.away)
        if not ht or not at:
            log.info("NHL: could not resolve %s", event.label())
            return
        for prof, t, opp in ((home, ht, at), (away, at, ht)):
            gp = float(t.get("gamesPlayed") or 0)
            if gp:
                prof.stats["gf_pg"] = float(t.get("goalFor", 0)) / gp
                prof.stats["ga_pg"] = float(t.get("goalAgainst", 0)) / gp
                prof.stats["goal_diff"] = float(t.get("goalDifferential", 0))
                prof.stats["win_pct"] = float(t.get("pointPctg", 0.5))
                prof.stats["reg_win_pct"] = float(t.get("regulationWins", 0)) / gp
            abbr = (t.get("teamAbbrev") or {}).get("default")
            opp_abbr = (opp.get("teamAbbrev") or {}).get("default")
            opp_name = (home if prof is away else away).team
            if not abbr:
                continue
            try:
                games = self.schedule(abbr)
            except Exception as e:
                log.warning("NHL schedule failed %s: %s", abbr, e)
                games = []
            gf, ga = [], []
            for g in games:
                is_home = g["home_abbr"] == abbr
                mine, theirs = (g["hs"], g["as"]) if is_home else (g["as"], g["hs"])
                gf.append(Observation(g["date"], mine, None, g["away"] if is_home else g["home"], is_home))
                ga.append(Observation(g["date"], theirs, None, g["away"] if is_home else g["home"], is_home))
                # full log, named by team names; the opponent for THIS game keeps its profile name so H2H matching works
                other = g["away"] if is_home else g["home"]
                if opp_abbr and (g["home_abbr"] == opp_abbr or g["away_abbr"] == opp_abbr):
                    other = opp_name
                prof.games.append(PastGame(g["date"], prof.team if is_home else other, other if is_home else prof.team, g["hs"], g["as"]))
            if gf:
                prof.series["gf_pg"], prof.series["ga_pg"] = gf, ga
                last = [o.when for o in gf if o.when < prof.asof]
                if last:
                    rest = (prof.asof - max(last)).days
                    prof.context["rest_days"] = float(rest)
                    prof.context["b2b"] = 1.0 if rest <= 1 else 0.0
            try:
                self._player_logs(prof, abbr, opp_abbr, opp_name)
            except Exception as e:
                log.warning("NHL player logs failed %s: %s", abbr, e)
                prof.notes.append("Player game logs could not be loaded this scan.")
            try:
                cs = self.club_stats(abbr)
                goalies = sorted(cs.get("goalies", []), key=lambda g: -(g.get("gamesPlayed") or 0))
                if goalies:
                    g0 = goalies[0]
                    prof.stats["g_sv_pct"] = float(g0.get("savePercentage") or g0.get("savePctg") or 0.905)
                    prof.stats["g_gaa"] = float(g0.get("goalsAgainstAverage") or 0)
                    prof.starter = ((g0.get("firstName") or {}).get("default", "") + " " + (g0.get("lastName") or {}).get("default", "")).strip() or None
                skaters = cs.get("skaters", [])
                if skaters:
                    gp_sum = max(1.0, max(float(s.get("gamesPlayed") or 1) for s in skaters))
                    prof.stats["shots_for_pg"] = sum(float(s.get("shots") or 0) for s in skaters) / gp_sum
            except Exception as e:
                log.debug("NHL club stats failed %s: %s", abbr, e)
            prof.source = "nhl_api"
