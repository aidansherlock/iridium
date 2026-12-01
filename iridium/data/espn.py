"""
ESPN public endpoints (no key). Used for every sport as the universal
"schedule + results + team stats" source.

What it gives Iridium:
  * team list (ids, names) per league,
  * each team's season schedule with scores -> per-game series (points for /
    against), head-to-head games, rest days, back-to-backs, home/away,
  * team statistics (mapped onto the stat catalog where names line up).

ESPN's endpoints are unofficial; shapes change occasionally. Everything here
is defensive: whatever cannot be read is skipped and the profile stays partial.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .. import sports
from ..models import Event, parse_iso
from ..stats.matchup import PastGame
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from ..stats.trends import Observation
from . import names as nm
from .http import Http
from .store import Store

log = logging.getLogger("iridium.espn")
SITE = "https://site.api.espn.com/apis/site/v2/sports"
SITE_ALT = "https://site.web.api.espn.com/apis/site/v2/sports"
COMMON = "https://site.web.api.espn.com/apis/common/v3/sports"

# Which roster slots get a game log (each log is one request, cached 12h)
PLAYER_PLAN = {"basketball": 10, "football": {"QB": 1, "RB": 2, "WR": 3, "TE": 1}}
# ESPN game-log labels -> our stat keys (basketball is flat; football is per category)
BASKETBALL_LABELS = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "TO": "TO", "MIN": "MIN"}
FOOTBALL_LABELS = {("passing", "YDS"): "PASS_YDS", ("passing", "TD"): "PASS_TD", ("passing", "CMP"): "CMP", ("passing", "ATT"): "ATT", ("passing", "INT"): "INT",
                   ("rushing", "YDS"): "RUSH_YDS", ("rushing", "CAR"): "RUSH_ATT", ("rushing", "ATT"): "RUSH_ATT", ("rushing", "TD"): "RUSH_TD",
                   ("receiving", "REC"): "REC", ("receiving", "YDS"): "REC_YDS", ("receiving", "TGTS"): "TGT", ("receiving", "TD"): "REC_TD"}

# ESPN stat name candidates -> Iridium stat key, per sport family
STAT_MAP: Dict[str, Dict[str, List[str]]] = {
    "football": {
        "ypg": ["yardsPerGame", "totalYardsPerGame"], "pass_ypa": ["netYardsPerPassAttempt", "yardsPerPassAttempt"],
        "rush_ypc": ["yardsPerRushAttempt"], "third_down_pct": ["thirdDownConvPct"], "red_zone_td_pct": ["redzoneTouchdownPct", "redZoneTouchdownPct"],
        "giveaways_pg": ["totalGiveaways"], "takeaways_pg": ["totalTakeaways"], "turnover_diff": ["turnOverDifferential", "turnoverDifferential"],
        "penalty_yds_pg": ["totalPenaltyYards"], "plays_per_game": ["totalOffensivePlays"],
    },
    "basketball": {
        "three_pct": ["threePointFieldGoalPct", "threePointPct"], "ft_pct": ["freeThrowPct"], "efg_pct": ["effectiveFGPct", "effectiveFieldGoalPct"],
        "blocks_pg": ["avgBlocks"], "steals_pg": ["avgSteals"], "paint_pts_pg": ["pointsInPaint", "avgPointsInPaint"],
        "fastbreak_pts_pg": ["fastBreakPoints", "avgFastBreakPoints"], "ts_pct": ["trueShootingPct"],
    },
    "hockey": {"pp_pct": ["powerPlayPct"], "pk_pct": ["penaltyKillPct"], "shots_for_pg": ["avgShots", "shotsPerGame"], "faceoff_pct": ["faceoffPercent", "faceoffPct"], "sv_pct": ["savePct"]},
    "baseball": {"avg": ["avg", "battingAverage"], "obp": ["onBasePct", "OBP"], "slg": ["slugAvg", "slugging"], "ops": ["OPS", "ops"], "era": ["ERA", "era"], "whip": ["WHIP", "whip"]},
    "soccer": {"possession_pct": ["possessionPct"], "shots_pg": ["totalShots", "shots"], "sot_pg": ["shotsOnTarget"], "corners_pg": ["wonCorners", "corners"]},
}


def _family(path: str) -> str:
    return path.split("/")[0]


class ESPN:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None):
        self.http = http or Http(store)
        self.store = store
        self._teams: Dict[str, Dict[str, Dict[str, Any]]] = {}   # path -> {displayName: team}

    # ------------------------------------------------------------------ teams
    def teams(self, path: str) -> Dict[str, Dict[str, Any]]:
        if path in self._teams:
            return self._teams[path]
        out: Dict[str, Dict[str, Any]] = {}
        try:
            data = self.http.get_json(f"{SITE}/{path}/teams", {"limit": 1000}, cache_key=f"espn:teams:{path}", max_age=7 * 86400)
            for sp in data.get("sports", []):
                for lg in sp.get("leagues", []):
                    for t in lg.get("teams", []):
                        team = t.get("team", t)
                        out[team.get("displayName", "")] = team
        except Exception as e:
            log.warning("ESPN teams failed for %s: %s", path, e)
        self._teams[path] = out
        return out

    def find_team(self, path: str, name: str) -> Optional[Dict[str, Any]]:
        teams = self.teams(path)
        if not teams:
            return None
        m = nm.match(name, teams.keys(), self.store, "espn")
        return teams.get(m) if m else None

    # ------------------------------------------------------------------ schedule
    def schedule(self, path: str, team_id: str, season: Optional[int] = None) -> List[Dict[str, Any]]:
        params = {"season": season} if season else None
        key = f"espn:sched:{path}:{team_id}:{season or 'cur'}"
        try:
            data = self.http.get_json(f"{SITE}/{path}/teams/{team_id}/schedule", params, cache_key=key, max_age=6 * 3600)
        except Exception as e:
            log.warning("ESPN schedule failed %s/%s: %s", path, team_id, e)
            return []
        games: List[Dict[str, Any]] = []
        for ev in data.get("events", []):
            try:
                comp = ev["competitions"][0]
                completed = bool(comp.get("status", {}).get("type", {}).get("completed")) or bool(ev.get("status", {}).get("type", {}).get("completed"))
                home = away = None
                for c in comp.get("competitors", []):
                    side = {"name": c.get("team", {}).get("displayName"), "id": str(c.get("team", {}).get("id")), "score": None, "winner": c.get("winner")}
                    sc = c.get("score")
                    if isinstance(sc, dict):
                        val = sc.get("value")
                        side["score"] = float(val) if val is not None else None
                    elif sc is not None:
                        try:
                            side["score"] = float(sc)
                        except (TypeError, ValueError):
                            pass
                    if c.get("homeAway") == "home":
                        home = side
                    else:
                        away = side
                if not home or not away:
                    continue
                games.append({"id": str(ev.get("id")), "date": parse_iso(ev["date"]), "completed": completed, "home": home, "away": away, "neutral": bool(comp.get("neutralSite"))})
            except (KeyError, IndexError, ValueError):
                continue
        games.sort(key=lambda g: g["date"])
        return games

    # ------------------------------------------------------------------ statistics
    def statistics(self, path: str, team_id: str) -> Dict[str, float]:
        key = f"espn:stats:{path}:{team_id}"
        flat: Dict[str, float] = {}
        for base in (SITE, SITE_ALT):
            try:
                data = self.http.get_json(f"{base}/{path}/teams/{team_id}/statistics", None, cache_key=key, max_age=6 * 3600)
                _walk_stats(data, flat)
                if flat:
                    break
            except Exception as e:
                log.debug("ESPN statistics failed %s/%s at %s: %s", path, team_id, base, e)
        return flat

    # ------------------------------------------------------------------ enrich
    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        spec = sports.get(event.sport)
        # pick the ESPN path (soccer: try leagues until both teams are found)
        chosen_path = None
        ht = at = None
        for path in spec.espn_paths:
            ht, at = self.find_team(path, event.home), self.find_team(path, event.away)
            if ht and at:
                chosen_path = path
                break
        if not chosen_path or not ht or not at:
            log.info("ESPN: could not resolve teams for %s", event.label())
            return
        for prof, team, opp in ((home, ht, at), (away, at, ht)):
            self._enrich_team(chosen_path, spec.key, prof, team, opp, event.commence)

    def _enrich_team(self, path: str, sport: str, prof: TeamProfile, team: Dict[str, Any], opp: Dict[str, Any], commence: datetime) -> None:
        tid = str(team.get("id"))
        try:
            logos = team.get("logos") or []
            if logos and logos[0].get("href"):
                prof.logo_url = str(logos[0]["href"])
            for lo in logos:
                if "dark" in (lo.get("rel") or []) and lo.get("href"):
                    prof.logo_url_dark = str(lo["href"])
                    break
        except Exception:
            pass
        games = self.schedule(path, tid)
        # add last season for head-to-head depth
        try:
            season = commence.year if commence.month >= 7 or sport in ("mlb", "wnba", "soccer") else commence.year - 1
            games_prev = self.schedule(path, tid, season - 1)
        except Exception:
            games_prev = []
        allg = [g for g in games + games_prev if g["completed"] and g["home"]["score"] is not None and g["away"]["score"] is not None]
        seen = set()
        pf: List[Observation] = []
        pa: List[Observation] = []
        pd: List[Observation] = []
        past: List[PastGame] = []
        last_dates: List[date] = []
        opp_name = opp.get("displayName")
        for g in sorted(allg, key=lambda x: x["date"]):
            if g["id"] in seen:
                continue
            seen.add(g["id"])
            is_home = g["home"]["id"] == tid
            mine = g["home"] if is_home else g["away"]
            theirs = g["away"] if is_home else g["home"]
            d = g["date"].date()
            pf.append(Observation(d, mine["score"], None, theirs["name"], is_home))
            pa.append(Observation(d, theirs["score"], None, theirs["name"], is_home))
            pd.append(Observation(d, mine["score"] - theirs["score"], None, theirs["name"], is_home))
            # every completed game goes in the log (the matchup engine filters head-to-head from it; the Stat Tracker uses all of it)
            past.append(PastGame(d, g["home"]["name"], g["away"]["name"], g["home"]["score"], g["away"]["score"]))
            if d < commence.date():
                last_dates.append(d)
        keyf, keya, keyd = _series_keys(sport)
        cur = [o for o in pf if o.when >= prof.season_start]
        if pf:
            prof.series[keyf] = pf
            prof.series[keya] = pa
            prof.series[keyd] = pd
            base = cur if len(cur) >= 3 else pf
            n = len(base)
            prof.stats[keyf] = sum(o.value for o in base) / n
            prof.stats[keya] = sum(o.value for o in [x for x in pa if x.when >= (prof.season_start if len(cur) >= 3 else date(1900, 1, 1))][-n:]) / n
            prof.stats[keyd] = prof.stats[keyf] - prof.stats[keya]
            prof.stats["games"] = float(n)
            wins = sum(1 for o in [x for x in pd if x.when >= prof.season_start] if o.value > 0)
            gp = len([x for x in pd if x.when >= prof.season_start]) or 1
            prof.stats["win_pct"] = wins / gp
            if sport in ("nba", "wnba", "ncaamb"):
                pace = 99.0 if sport == "nba" else (96.0 if sport == "wnba" else 68.0)
                prof.stats["net_rtg"] = prof.stats[keyd] * 100.0 / pace
                prof.stats["ortg"] = prof.stats[keyf] * 100.0 / pace
                prof.stats["drtg"] = prof.stats[keya] * 100.0 / pace
            if sport in ("nfl", "ncaaf"):
                prof.stats["point_diff"] = prof.stats[keyd]
            if sport == "nhl":
                prof.stats["goal_diff"] = prof.stats[keyd]
        prof.games.extend(past)
        # context: rest / b2b
        if last_dates:
            last = max(last_dates)
            rest = (commence.date() - last).days
            prof.context["rest_days"] = float(rest)
            prof.context["b2b"] = 1.0 if rest <= 1 else 0.0
            recent = [d for d in last_dates if (commence.date() - d).days <= 3]
            prof.context["three_in_four"] = 1.0 if len(recent) >= 2 else 0.0
            if sport in ("nfl", "ncaaf"):
                prof.context["short_week"] = 1.0 if rest <= 5 else 0.0
                prof.context["off_bye"] = 1.0 if rest >= 13 else 0.0
            if sport == "soccer":
                prof.context["fixture_congestion"] = float(len([d for d in last_dates if (commence.date() - d).days <= 14]))
        # statistics mapping
        try:
            flat = self.statistics(path, tid)
        except Exception:
            flat = {}
        fam = _family(path)
        for ikey, cands in STAT_MAP.get(fam, {}).items():
            for c in cands:
                if c in flat:
                    v = flat[c]
                    if ikey.endswith("_pct") and v > 1.5:
                        v = v / 100.0
                    prof.stats[ikey] = v
                    break
        prof.source = "espn"
        # player game logs (basketball & football only; soccer's ESPN logs are too patchy to trust)
        if fam in ("basketball", "football"):
            try:
                self._player_logs(path, fam, prof, tid)
            except Exception as e:
                log.warning("ESPN player logs failed %s/%s: %s", path, tid, e)
                prof.notes.append("Player game logs could not be loaded this scan.")
        elif not prof.notes:
            prof.notes.append("Player game logs are not available for this league yet (team stats only).")

    # ------------------------------------------------------------------ players
    def roster(self, path: str, team_id: str) -> List[Dict[str, Any]]:
        data = self.http.get_json(f"{SITE}/{path}/teams/{team_id}/roster", None, cache_key=f"espn:roster:{path}:{team_id}", max_age=12 * 3600)
        out: List[Dict[str, Any]] = []
        groups = data.get("athletes") or []
        for g in groups:
            items = g.get("items") if isinstance(g, dict) and "items" in g else [g]
            for a in items or []:
                if not isinstance(a, dict) or not a.get("id"):
                    continue
                pos = a.get("position") or {}
                out.append({"id": str(a["id"]), "name": a.get("displayName") or a.get("fullName") or "?", "position": pos.get("abbreviation", "") if isinstance(pos, dict) else str(pos),
                            "injured": bool(a.get("injuries")), "starter": bool(a.get("starter"))})
        return out

    def depth_chart(self, path: str, team_id: str) -> Dict[str, List[Dict[str, Any]]]:
        """{'QB': [{id,name}], 'RB': [...]} ordered by rank: football only."""
        data = self.http.get_json(f"{SITE}/{path}/teams/{team_id}/depthcharts", None, cache_key=f"espn:depth:{path}:{team_id}", max_age=12 * 3600)
        out: Dict[str, List[Dict[str, Any]]] = {}
        for item in data.get("items") or []:
            for key, pos in (item.get("positions") or {}).items():
                abbr = ((pos.get("position") or {}).get("abbreviation") or key).upper()
                rows = []
                for a in pos.get("athletes") or []:
                    ath = a.get("athlete") or {}
                    if ath.get("id"):
                        rows.append({"id": str(ath["id"]), "name": ath.get("displayName") or "?", "rank": a.get("rank", 99)})
                rows.sort(key=lambda r: r["rank"])
                if rows:
                    out.setdefault(abbr, []).extend(rows)
        return out

    def gamelog(self, path: str, athlete_id: str) -> Dict[str, Any]:
        return self.http.get_json(f"{COMMON}/{path}/athletes/{athlete_id}/gamelog", None, cache_key=f"espn:gamelog:{path}:{athlete_id}", max_age=12 * 3600)

    def _player_logs(self, path: str, fam: str, prof: TeamProfile, tid: str) -> None:
        picks: List[Tuple[Dict[str, Any], str, int]] = []      # (athlete, role, order)
        if fam == "football":
            try:
                depth = self.depth_chart(path, tid)
            except Exception as e:
                log.debug("depth chart failed: %s", e)
                depth = {}
            plan = PLAYER_PLAN["football"]
            if depth:
                for pos, n in plan.items():
                    for i, a in enumerate(depth.get(pos, [])[:n]):
                        picks.append(({"id": a["id"], "name": a["name"], "position": pos}, {"QB": "passer", "RB": "rusher"}.get(pos, "receiver"), len(picks) + 1))
            else:
                for a in self.roster(path, tid):
                    pos = a["position"]
                    if pos in plan and sum(1 for p in picks if p[0]["position"] == pos) < plan[pos]:
                        picks.append((a, {"QB": "passer", "RB": "rusher"}.get(pos, "receiver"), len(picks) + 1))
        else:
            for i, a in enumerate(self.roster(path, tid)[: PLAYER_PLAN["basketball"]]):
                picks.append((a, "player", i + 1))
        for a, role, order in picks:
            try:
                data = self.gamelog(path, a["id"])
            except Exception as e:
                log.debug("gamelog failed %s: %s", a["id"], e)
                continue
            games = parse_gamelog(data, fam)
            if not games:
                continue
            info = PlayerInfo(a["name"], a.get("position", ""), role, order)
            for g in games:
                prof.add_player_game(a["name"], g, info)
        if fam == "basketball" and prof.player_logs:
            # keep the eight who play the most (ESPN's roster order is not by minutes)
            ranked = sorted(prof.player_logs.items(), key=lambda kv: -(sum(g.stats.get("MIN", 0) for g in kv[1][-10:]) / max(1, len(kv[1][-10:]))))
            keep = {name for name, _ in ranked[:8]}
            for i, (name, _) in enumerate(ranked[:8]):
                if name in prof.player_info:
                    prof.player_info[name].order = i + 1
            prof.player_logs = {k: v for k, v in prof.player_logs.items() if k in keep}
            prof.player_info = {k: v for k, v in prof.player_info.items() if k in keep}
        for logs in prof.player_logs.values():
            logs.sort(key=lambda g: g.when)


def parse_gamelog(data: Dict[str, Any], fam: str) -> List[PlayerGame]:
    """ESPN common/v3 athlete gamelog -> PlayerGame list. Tolerant: unknown labels are ignored, events without stats skipped."""
    events_meta = data.get("events") or {}
    # label layout: flat `labels` (basketball) or per-category (football)
    cats = data.get("categories") or []
    layout: List[Tuple[str, str]] = []
    if cats and any(c.get("labels") for c in cats):
        for c in cats:
            for lbl in c.get("labels") or []:
                layout.append((str(c.get("name", "")).lower(), str(lbl)))
    else:
        for lbl in data.get("labels") or []:
            layout.append(("", str(lbl)))
    out: List[PlayerGame] = []
    for st in data.get("seasonTypes") or []:
        for cat in st.get("categories") or []:
            for ev in cat.get("events") or []:
                eid = str(ev.get("eventId"))
                meta = events_meta.get(eid) or {}
                stats_raw = ev.get("stats") or []
                if not meta or not stats_raw:
                    continue
                try:
                    when = parse_iso(meta["gameDate"]).date() if meta.get("gameDate") else parse_iso(meta["date"]).date()
                except (KeyError, ValueError):
                    continue
                opp = (meta.get("opponent") or {}).get("displayName") or (meta.get("opponent") or {}).get("abbreviation") or "?"
                home = None
                if meta.get("homeAway") in ("home", "away"):
                    home = meta["homeAway"] == "home"
                elif meta.get("atVs") in ("@", "vs"):
                    home = meta["atVs"] == "vs"
                stats: Dict[str, float] = {}
                for (cname, lbl), raw in zip(layout, stats_raw):
                    val = _num(raw)
                    if fam == "basketball":
                        key = BASKETBALL_LABELS.get(lbl)
                        if lbl == "3PT" and isinstance(raw, str) and "-" in raw:
                            stats["3PM"] = _num(raw.split("-")[0]) or 0.0
                        if key is not None and val is not None:
                            stats[key] = val
                    else:
                        key = FOOTBALL_LABELS.get((cname, lbl))
                        if key is not None and val is not None:
                            stats[key] = val
                if not stats:
                    continue
                if fam == "basketball":
                    p, r, a = stats.get("PTS", 0.0), stats.get("REB", 0.0), stats.get("AST", 0.0)
                    stats.update({"PRA": p + r + a, "PR": p + r, "PA": p + a, "RA": r + a})
                else:
                    stats["RUSH_REC_YDS"] = stats.get("RUSH_YDS", 0.0) + stats.get("REC_YDS", 0.0)
                    stats["TD"] = stats.get("RUSH_TD", 0.0) + stats.get("REC_TD", 0.0)
                out.append(PlayerGame(when, opp, home, stats, {"result": meta.get("gameResult"), "score": meta.get("score")}))
    # ESPN lists newest first
    out.sort(key=lambda g: g.when)
    return out


def _num(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if not s or s == "--":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _series_keys(sport: str) -> Tuple[str, str, str]:
    if sport == "mlb":
        return "runs_per_game", "runs_allowed_per_game", "run_diff_game"
    if sport in ("nfl", "ncaaf"):
        return "ppg", "pa_pg", "point_diff"
    if sport in ("nba", "wnba", "ncaamb"):
        return "ppg", "papg", "margin"
    if sport == "nhl":
        return "gf_pg", "ga_pg", "goal_diff_game"
    return "gf_pg", "ga_pg", "goal_diff_game"


def _walk_stats(node: Any, out: Dict[str, float]) -> None:
    """Find every {name, value} stat anywhere in ESPN's nested statistics JSON."""
    if isinstance(node, dict):
        if "name" in node and "value" in node and isinstance(node.get("value"), (int, float)):
            name = node["name"]
            if name not in out:
                out[name] = float(node["value"])
            if node.get("perGameValue") is not None and isinstance(node.get("perGameValue"), (int, float)):
                out.setdefault(f"{name}PerGame", float(node["perGameValue"]))
        for v in node.values():
            _walk_stats(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk_stats(v, out)
