"""
MLB Stats API (statsapi.mlb.com): free, official, no key.

What it gives Iridium for a game:
  * probable starting pitchers (and their ids),
  * each starter's game log for this season AND last season -> StarterLog list
    (innings, earned runs, K, BB, hits, decision, team result, opponent),
    which powers the "pitcher vs this opponent" and "pitcher form" signals,
  * team hitting and pitching season lines (OPS, OBP, SLG, K%, BB%, ERA, WHIP,
    K/9, BB/9, HR/9, BABIP ...),
  * team game-by-game runs scored / allowed (also from ESPN as a fallback).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..models import Event, parse_iso
from ..stats.matchup import MIN_SEASON_STARTS, PastGame, StarterLog
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from ..stats.trends import Observation
from . import names as nm
from .http import Http
from .store import Store

log = logging.getLogger("iridium.mlb")
BASE = "https://statsapi.mlb.com/api/v1"


def _ip(s: Any) -> float:
    """'5.2' innings means 5 and 2/3."""
    try:
        v = float(s)
    except (TypeError, ValueError):
        return 0.0
    whole = int(v)
    frac = round((v - whole) * 10)
    return whole + frac / 3.0


def _f(x: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


FIP_CONSTANT = 3.15      # approximate league constant; the true value is season-specific (3.10-3.20)


class MLBStatsAPI:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None):
        self.http = http or Http(store)
        self.store = store
        self._teams: Optional[Dict[str, Dict[str, Any]]] = None

    def teams(self) -> Dict[str, Dict[str, Any]]:
        if self._teams is None:
            data = self.http.get_json(f"{BASE}/teams", {"sportId": 1}, cache_key="mlb:teams", max_age=7 * 86400)
            self._teams = {t["name"]: t for t in data.get("teams", [])}
        return self._teams

    def team_id(self, name: str) -> Optional[int]:
        m = nm.match(name, self.teams().keys(), self.store, "mlb")
        return int(self.teams()[m]["id"]) if m else None

    def probables(self, on: date, near: Optional[datetime] = None) -> Dict[int, Dict[str, Any]]:
        """team_id -> {'pitcher_id', 'pitcher_name', 'game_pk', 'home'}. On a doubleheader day the game kept is the one that starts
        nearest `near` (the game being priced); without it, the day's first."""
        data = self.http.get_json(f"{BASE}/schedule", {"sportId": 1, "date": on.isoformat(), "hydrate": "probablePitcher,team"}, cache_key=f"mlb:probables:{on}", max_age=1800)
        out: Dict[int, Dict[str, Any]] = {}
        for d in data.get("dates", []):
            for g in d.get("games", []):
                for side in ("home", "away"):
                    t = g.get("teams", {}).get(side, {})
                    tid = t.get("team", {}).get("id")
                    pp = t.get("probablePitcher") or {}
                    if not tid:
                        continue
                    try:
                        start = parse_iso(g["gameDate"])
                    except (KeyError, ValueError, TypeError):
                        start = None
                    prev = out.get(int(tid))
                    if prev is None or (near is not None and start is not None and (prev["start"] is None or abs(start - near) < abs(prev["start"] - near))):
                        out[int(tid)] = {"pitcher_id": pp.get("id"), "pitcher_name": pp.get("fullName"), "game_pk": g.get("gamePk"), "home": side == "home", "start": start}
        return out

    def pitcher_gamelog(self, pid: int, season: int) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{BASE}/people/{pid}/stats", {"stats": "gameLog", "group": "pitching", "season": season}, cache_key=f"mlb:plog:{pid}:{season}", max_age=6 * 3600)
        for s in data.get("stats", []):
            return s.get("splits", [])
        return []

    def team_stats(self, tid: int, season: int, group: str) -> Dict[str, Any]:
        data = self.http.get_json(f"{BASE}/teams/{tid}/stats", {"stats": "season", "group": group, "season": season}, cache_key=f"mlb:tstats:{tid}:{season}:{group}", max_age=6 * 3600)
        for s in data.get("stats", []):
            for sp in s.get("splits", []):
                return sp.get("stat", {})
        return {}

    def team_games(self, tid: int, start: date, end: date) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{BASE}/schedule", {"sportId": 1, "teamId": tid, "startDate": start.isoformat(), "endDate": end.isoformat(), "gameType": "R,F,D,L,W"},
                                  cache_key=f"mlb:games:{tid}:{start}:{end}", max_age=6 * 3600)
        out = []
        for d in data.get("dates", []):
            for g in d.get("games", []):
                if g.get("status", {}).get("abstractGameState") != "Final":
                    continue
                h, a = g["teams"]["home"], g["teams"]["away"]
                if h.get("score") is None or a.get("score") is None:
                    continue
                out.append({"date": parse_iso(g["gameDate"]).date(), "home": h["team"]["name"], "away": a["team"]["name"], "hs": float(h["score"]), "as": float(a["score"]), "home_id": h["team"]["id"], "away_id": a["team"]["id"]})
        return out

    # ------------------------------------------------------------------ enrich
    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        hid, aid = self.team_id(event.home), self.team_id(event.away)
        if not hid or not aid:
            log.info("MLB: could not resolve %s", event.label())
            return
        game_day = event.commence.date()
        season = game_day.year
        try:
            probs = self.probables(game_day, event.commence)
        except Exception as e:
            log.warning("MLB probables failed: %s", e)
            probs = {}
        for prof, tid, opp in ((home, hid, away), (away, aid, home)):
            self._team(prof, tid, season, opp.team)
            p = probs.get(tid) or {}
            if p.get("game_pk"):
                event.provider_ids["mlb_game_pk"] = p.get("game_pk")
            if p.get("pitcher_id"):
                prof.starter = p.get("pitcher_name")
                prof.starter_logs = self._starter_logs(int(p["pitcher_id"]), season, prof.team)
                self._starter_stats(prof)
                self._pitcher_player_log(prof, int(p["pitcher_id"]))
            try:
                self._batter_logs(prof, tid, season)
            except Exception as e:
                log.warning("MLB batter logs failed %s: %s", prof.team, e)
                prof.notes.append("Batter game logs could not be loaded this scan.")
        home.stats.setdefault("park_factor_runs", 1.0)

    def _team(self, prof: TeamProfile, tid: int, season: int, opp_name: str) -> None:
        try:
            h = self.team_stats(tid, season, "hitting")
            p = self.team_stats(tid, season, "pitching")
        except Exception as e:
            log.warning("MLB team stats failed %s: %s", tid, e)
            h, p = {}, {}
        gp = _f(h.get("gamesPlayed"), 0) or 0
        if h:
            for k_src, k in (("avg", "avg"), ("obp", "obp"), ("slg", "slg"), ("ops", "ops"), ("babip", "babip")):
                v = _f(h.get(k_src))
                if v is not None:
                    prof.stats[k] = v
            pa = _f(h.get("plateAppearances"), 0) or 0
            if pa:
                prof.stats["k_pct"] = (_f(h.get("strikeOuts"), 0) or 0) / pa
                prof.stats["bb_pct"] = (_f(h.get("baseOnBalls"), 0) or 0) / pa
            if gp:
                prof.stats["runs_per_game"] = (_f(h.get("runs"), 0) or 0) / gp
                prof.stats["hr_per_game"] = (_f(h.get("homeRuns"), 0) or 0) / gp
                prof.stats["hits_per_game"] = (_f(h.get("hits"), 0) or 0) / gp
                prof.stats["sb_per_game"] = (_f(h.get("stolenBases"), 0) or 0) / gp
        if p:
            for k_src, k in (("era", "era"), ("whip", "whip"), ("strikeoutsPer9Inn", "k9"), ("walksPer9Inn", "bb9"), ("homeRunsPer9", "hr9"), ("babip", "babip_against")):
                v = _f(p.get(k_src))
                if v is not None:
                    prof.stats[k] = v
            gpp = _f(p.get("gamesPlayed"), 0) or gp
            if gpp:
                prof.stats["runs_allowed_per_game"] = (_f(p.get("runs"), 0) or 0) / gpp
            ip = _ip(p.get("inningsPitched"))
            if ip:
                hr, bb, k = (_f(p.get("homeRuns"), 0) or 0), (_f(p.get("baseOnBalls"), 0) or 0), (_f(p.get("strikeOuts"), 0) or 0)
                hbp = _f(p.get("hitByPitch"), 0) or 0
                prof.stats["fip"] = (13 * hr + 3 * (bb + hbp) - 2 * k) / ip + FIP_CONSTANT
            chances = _f(p.get("saveOpportunities"), 0)
            if chances:
                prof.stats["save_pct"] = (_f(p.get("saves"), 0) or 0) / chances
        if "runs_per_game" in prof.stats and "runs_allowed_per_game" in prof.stats and gp:
            rs, ra = prof.stats["runs_per_game"] * gp, prof.stats["runs_allowed_per_game"] * gp
            prof.stats["run_diff"] = rs - ra
            prof.stats["pythag_win_pct"] = (rs ** 1.83) / (rs ** 1.83 + ra ** 1.83) if (rs + ra) else 0.5
        # game-by-game runs (this season + last) for trends and H2H
        try:
            end = prof.asof
            games = self.team_games(tid, date(end.year, 3, 1), end) + self.team_games(tid, date(end.year - 1, 3, 1), date(end.year - 1, 11, 15))
        except Exception as e:
            log.warning("MLB team games failed %s: %s", tid, e)
            games = []
        rf, ra_, seen = [], [], set()
        for g in sorted(games, key=lambda x: x["date"]):
            key = (g["date"], g["home"], g["away"])
            if key in seen:
                continue
            seen.add(key)
            is_home = g["home_id"] == tid
            mine, theirs = (g["hs"], g["as"]) if is_home else (g["as"], g["hs"])
            opp = g["away"] if is_home else g["home"]
            rf.append(Observation(g["date"], mine, None, opp, is_home))
            ra_.append(Observation(g["date"], theirs, None, opp, is_home))
            prof.games.append(PastGame(g["date"], g["home"], g["away"], g["hs"], g["as"]))   # full log; H2H is filtered later
        if rf:
            prof.series["runs_per_game"] = rf
            prof.series["runs_allowed_per_game"] = ra_
            cur = [o for o in rf if o.when >= prof.season_start]
            if len(cur) >= 5:
                prof.stats.setdefault("runs_per_game", sum(o.value for o in cur) / len(cur))
                cura = [o for o in ra_ if o.when >= prof.season_start]
                prof.stats.setdefault("runs_allowed_per_game", sum(o.value for o in cura) / len(cura))
            last = [o.when for o in rf if o.when < prof.asof]
            if last:
                prof.context["rest_days"] = float((prof.asof - max(last)).days)
        prof.source = "mlb_statsapi"

    def _starter_logs(self, pid: int, season: int, team: str) -> List[StarterLog]:
        logs: List[StarterLog] = []
        for yr in (season, season - 1):
            try:
                splits = self.pitcher_gamelog(pid, yr)
            except Exception as e:
                log.warning("MLB pitcher log failed %s/%s: %s", pid, yr, e)
                continue
            for sp in splits:
                st = sp.get("stat", {})
                if not (_f(st.get("gamesStarted"), 0) or 0):
                    continue
                if any(_f(st.get(k)) is None for k in ("inningsPitched", "earnedRuns", "strikeOuts", "baseOnBalls", "hits")):
                    continue                                 # a line the feed left out is unknown, not a clean outing: the start is skipped
                try:
                    when = parse_iso(sp["date"]).date() if "T" in sp["date"] else date.fromisoformat(sp["date"])
                except (KeyError, ValueError):
                    continue
                dec = "W" if (_f(st.get("wins"), 0) or 0) else ("L" if (_f(st.get("losses"), 0) or 0) else "ND")
                team_won = sp.get("isWin")
                dn = str((sp.get("game") or {}).get("dayNight") or "").lower()
                logs.append(StarterLog(when, sp.get("opponent", {}).get("name", "?"), team, _ip(st.get("inningsPitched")), _f(st.get("earnedRuns"), 0) or 0,
                                       _f(st.get("strikeOuts"), 0) or 0, _f(st.get("baseOnBalls"), 0) or 0, _f(st.get("hits"), 0) or 0,
                                       bool(team_won) if team_won is not None else None, dec, sp.get("isHome"),
                                       ("D" if dn.startswith("d") else ("N" if dn.startswith("n") else None)), _f(st.get("numberOfPitches")),
                                       _f(st.get("homeRuns")), _f(st.get("hitByPitch"))))
        logs.sort(key=lambda l: l.when)
        return logs

    def _pitcher_player_log(self, prof: TeamProfile, pid: Optional[int] = None) -> None:
        """Expose the starter's game log as player-prop stats (K, outs, hits/walks/ER allowed, pitch count)."""
        if not prof.starter:
            return
        for l in prof.starter_logs:
            stats = {"K": l.strikeouts, "OUTS": round(l.innings * 3), "HA": l.hits, "ER": l.earned_runs, "BBA": l.walks}
            if l.pitches is not None:
                stats["PC"] = l.pitches                      # a missing pitch count stays missing; it is never a zero
            prof.add_player_game(prof.starter, PlayerGame(l.when, l.opponent, l.home, stats,
                                                          {"decision": l.pitcher_decision, "day_night": l.day_night}), PlayerInfo(prof.starter, "SP", "pitcher", 0, {"mlbam_id": pid} if pid else {}))

    def team_hitters(self, tid: int, season: int) -> List[Dict[str, Any]]:
        """Every hitter on the team with season totals (used to pick the regular lineup: top 9 by plate appearances)."""
        data = self.http.get_json(f"{BASE}/stats", {"stats": "season", "group": "hitting", "season": season, "teamId": tid, "sportId": 1, "playerPool": "ALL"},
                                  cache_key=f"mlb:hitters:{tid}:{season}", max_age=12 * 3600)
        out = []
        for s in data.get("stats", []):
            for sp in s.get("splits", []):
                pl, st = sp.get("player") or {}, sp.get("stat") or {}
                if pl.get("id"):
                    out.append({"id": int(pl["id"]), "name": pl.get("fullName", "?"), "position": (sp.get("position") or {}).get("abbreviation", ""), "pa": _f(st.get("plateAppearances"), 0) or 0})
        out.sort(key=lambda x: -x["pa"])
        return out

    def batter_gamelog(self, pid: int, season: int) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{BASE}/people/{pid}/stats", {"stats": "gameLog", "group": "hitting", "season": season}, cache_key=f"mlb:blog:{pid}:{season}", max_age=12 * 3600)
        for s in data.get("stats", []):
            return s.get("splits", [])
        return []

    def _batter_logs(self, prof: TeamProfile, tid: int, season: int, top: int = 9) -> None:
        hitters = [h for h in self.team_hitters(tid, season) if h["position"] not in ("P", "SP", "RP")][:top]
        if not hitters:
            prof.notes.append("No hitters returned for this team (off-season or roster call failed).")
            return
        for order, h in enumerate(hitters, start=1):
            info = PlayerInfo(h["name"], h["position"], "batter", order, {"mlbam_id": h["id"]})
            for yr in (season, season - 1):
                try:
                    splits = self.batter_gamelog(h["id"], yr)
                except Exception as e:
                    log.debug("batter log failed %s/%s: %s", h["id"], yr, e)
                    continue
                for sp in splits:
                    st = sp.get("stat") or {}
                    try:
                        when = parse_iso(sp["date"]).date() if "T" in sp["date"] else date.fromisoformat(sp["date"])
                    except (KeyError, ValueError):
                        continue
                    hits = _f(st.get("hits"), 0) or 0
                    hr = _f(st.get("homeRuns"), 0) or 0
                    d2, d3 = (_f(st.get("doubles"), 0) or 0), (_f(st.get("triples"), 0) or 0)
                    r, rbi = (_f(st.get("runs"), 0) or 0), (_f(st.get("rbi"), 0) or 0)
                    tb = _f(st.get("totalBases"))
                    if tb is None:
                        tb = (hits - hr - d2 - d3) + 2 * d2 + 3 * d3 + 4 * hr
                    stats = {"H": hits, "TB": tb, "HR": hr, "RBI": rbi, "R": r, "HRR": hits + r + rbi, "1B": hits - hr - d2 - d3, "2B": d2,
                             "BB": _f(st.get("baseOnBalls"), 0) or 0, "SO": _f(st.get("strikeOuts"), 0) or 0, "SB": _f(st.get("stolenBases"), 0) or 0, "PA": _f(st.get("plateAppearances"), 0) or 0}
                    if stats["PA"] == 0 and hits == 0 and stats["BB"] == 0:
                        continue      # did not play
                    dn = str((sp.get("game") or {}).get("dayNight") or "").lower()
                    prof.add_player_game(h["name"], PlayerGame(when, (sp.get("opponent") or {}).get("name", "?"), sp.get("isHome"), stats,
                                                               {"day_night": ("D" if dn.startswith("d") else ("N" if dn.startswith("n") else None))}), info)
        for name, logs in prof.player_logs.items():
            logs.sort(key=lambda g: g.when)

    def _starter_stats(self, prof: TeamProfile) -> None:
        cur = [l for l in prof.starter_logs if l.when >= prof.season_start]
        ip = sum(l.innings for l in cur)
        if ip <= 0 or len(cur) < MIN_SEASON_STARTS:          # one or two starts are not a season line for the model
            return
        er = sum(l.earned_runs for l in cur)
        k, bb, h = sum(l.strikeouts for l in cur), sum(l.walks for l in cur), sum(l.hits for l in cur)
        prof.stats["sp_era"] = 9 * er / ip
        prof.stats["sp_whip"] = (bb + h) / ip
        prof.stats["sp_k9"] = 9 * k / ip
        prof.stats["sp_bb9"] = 9 * bb / ip
        prof.stats["sp_ip_per_start"] = ip / len(cur)
        # FIP = (13*HR + 3*(BB+HBP) - 2*K) / IP + constant. The constant is league-year specific (about 3.10-3.20);
        # Iridium uses FIP_CONSTANT and labels it. Without HR/HBP in the log only a K/BB PROXY exists, labelled as such.
        hr_known = all(l.home_runs is not None for l in cur)
        if hr_known:
            hr = sum(l.home_runs or 0 for l in cur)
            hbp = sum(l.hbp or 0 for l in cur)
            prof.stats["sp_fip"] = (13 * hr + 3 * (bb + hbp) - 2 * k) / ip + FIP_CONSTANT
            prof.stats["sp_fip_kind"] = 1.0        # 1 = true FIP formula
        else:
            prof.stats["sp_kbb_proxy"] = max(1.5, FIP_CONSTANT + (3 * bb - 2 * k) / ip + 1.0)
            prof.stats["sp_fip_kind"] = 0.0        # 0 = proxy only
            prof.notes.append("Starter FIP unavailable (no HR/HBP per start); a K/BB proxy is shown and labelled.")
        starts = [l for l in cur if l.team_won is not None]
        if starts:
            prof.stats["sp_team_win_pct_in_starts"] = sum(1 for l in starts if l.team_won) / len(starts)
        dec = [l for l in cur if l.pitcher_decision in ("W", "L")]
        if dec:
            prof.stats["sp_win_pct"] = sum(1 for l in dec if l.pitcher_decision == "W") / len(dec)
