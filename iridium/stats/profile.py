"""
TeamProfile: everything Iridium knows about one team going into one game.

Built by the data adapters (live) or the demo generator; consumed by the
trend, matchup, model and situational signal engines: and, since the stat
tracker arrived, by the Stats tab (team windows, player game logs, pitcher
patterns). Profiles are cached in the store after every scan so the Stats
tab can open any team from the last scan without re-fetching.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from .matchup import PastGame, StarterLog
from .trends import Observation


@dataclass
class PlayerGame:
    """One player's line from one game: {"H": 2, "TB": 5, ...}."""
    when: date
    opponent: str
    home: Optional[bool]
    stats: Dict[str, float] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)      # day_night, result, starter_faced, minutes ...


@dataclass
class PlayerInfo:
    name: str
    position: str = ""            # SP / 1B / G / QB / C / LW ...
    role: str = "player"          # batter | pitcher | skater | goalie | player (basketball) | passer | rusher | receiver | keeper
    order: Optional[int] = None   # batting order / depth-chart slot / minutes rank
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TeamProfile:
    sport: str
    team: str
    asof: date
    season_start: date
    stats: Dict[str, float] = field(default_factory=dict)              # season-to-date aggregates by stat key
    series: Dict[str, List[Observation]] = field(default_factory=dict)  # game-by-game series by stat key
    games: List[PastGame] = field(default_factory=list)                 # this team's played games (both seasons; H2H is filtered from these)
    starter: Optional[str] = None                                       # today's starting pitcher / goalie / QB
    starter_logs: List[StarterLog] = field(default_factory=list)
    context: Dict[str, float] = field(default_factory=dict)             # rest_days, b2b, travel_tz_change ... for THIS game
    players: Dict[str, Dict[str, float]] = field(default_factory=dict)  # player -> season averages (props)
    player_logs: Dict[str, List[PlayerGame]] = field(default_factory=dict)
    player_info: Dict[str, PlayerInfo] = field(default_factory=dict)
    source: str = "demo"
    notes: List[str] = field(default_factory=list)                      # data-coverage notes shown in the Stats tab
    logo_url: Optional[str] = None                                      # team crest (provider CDN) when known
    logo_url_dark: Optional[str] = None                                 # the provider's dark-background edition, when it has one
    event_id: Optional[str] = None                                      # the game this profile was built for

    def stat(self, key: str, default: Optional[float] = None) -> Optional[float]:
        v = self.stats.get(key)
        return default if v is None else v

    def model_inputs(self) -> Dict[str, float]:
        d = dict(self.stats)
        d.update(self.context)
        return d

    def add_player_game(self, player: str, g: PlayerGame, info: Optional[PlayerInfo] = None) -> None:
        self.player_logs.setdefault(player, []).append(g)
        if info and player not in self.player_info:
            self.player_info[player] = info

    # ------------------------------------------------------------------ (de)serialisation for the store cache
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sport": self.sport, "team": self.team, "asof": self.asof.isoformat(), "season_start": self.season_start.isoformat(),
            "stats": self.stats, "context": self.context, "players": self.players, "starter": self.starter, "source": self.source, "notes": self.notes,
            "logo_url": self.logo_url, "logo_url_dark": self.logo_url_dark, "event_id": self.event_id,
            "series": {k: [_obs_d(o) for o in v] for k, v in self.series.items()},
            "games": [_game_d(g) for g in self.games],
            "starter_logs": [_log_d(l) for l in self.starter_logs],
            "player_logs": {p: [{"when": _d(g.when), "opponent": g.opponent, "home": g.home, "stats": g.stats, "meta": g.meta} for g in logs] for p, logs in self.player_logs.items()},
            "player_info": {p: asdict(i) for p, i in self.player_info.items()},
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TeamProfile":
        p = cls(d["sport"], d["team"], date.fromisoformat(d["asof"]), date.fromisoformat(d["season_start"]), source=d.get("source", "demo"))
        p.stats = dict(d.get("stats") or {})
        p.context = dict(d.get("context") or {})
        p.players = dict(d.get("players") or {})
        p.starter = d.get("starter")
        p.notes = list(d.get("notes") or [])
        p.logo_url = d.get("logo_url")
        p.logo_url_dark = d.get("logo_url_dark")
        p.event_id = d.get("event_id")
        p.series = {k: [Observation(_pd(o["when"]), o["value"], o.get("line"), o.get("opponent"), o.get("home"), o.get("meta") or {}) for o in v] for k, v in (d.get("series") or {}).items()}
        p.games = [PastGame(_pd(g["when"]), g["home"], g["away"], g["home_score"], g["away_score"], g.get("home_starter"), g.get("away_starter"), g.get("spread_home"), g.get("total_line")) for g in d.get("games") or []]
        p.starter_logs = [StarterLog(_pd(l["when"]), l["opponent"], l["team"], l["innings"], l["earned_runs"], l.get("strikeouts", 0), l.get("walks", 0), l.get("hits", 0), l.get("team_won"), l.get("pitcher_decision"), l.get("home"), l.get("day_night"), l.get("pitches"), l.get("home_runs"), l.get("hbp")) for l in d.get("starter_logs") or []]
        p.player_logs = {pl: [PlayerGame(_pd(g["when"]), g["opponent"], g.get("home"), dict(g.get("stats") or {}), dict(g.get("meta") or {})) for g in logs] for pl, logs in (d.get("player_logs") or {}).items()}
        p.player_info = {pl: PlayerInfo(i["name"], i.get("position", ""), i.get("role", "player"), i.get("order"), i.get("meta") or {}) for pl, i in (d.get("player_info") or {}).items()}
        return p


def _d(x: Any) -> Any:
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


def _pd(s: Any) -> date:
    if isinstance(s, date):
        return s if not isinstance(s, datetime) else s.date()
    s = str(s)
    return datetime.fromisoformat(s.replace("Z", "+00:00")).date() if "T" in s else date.fromisoformat(s[:10])


def _obs_d(o: Observation) -> Dict[str, Any]:
    return {"when": _d(o.when), "value": o.value, "line": o.line, "opponent": o.opponent, "home": o.home, "meta": o.meta}


def _game_d(g: PastGame) -> Dict[str, Any]:
    return {"when": _d(g.when), "home": g.home, "away": g.away, "home_score": g.home_score, "away_score": g.away_score,
            "home_starter": g.home_starter, "away_starter": g.away_starter, "spread_home": g.spread_home, "total_line": g.total_line}


def _log_d(l: StarterLog) -> Dict[str, Any]:
    return {"when": _d(l.when), "opponent": l.opponent, "team": l.team, "innings": l.innings, "earned_runs": l.earned_runs, "strikeouts": l.strikeouts,
            "walks": l.walks, "hits": l.hits, "team_won": l.team_won, "pitcher_decision": l.pitcher_decision, "home": l.home, "day_night": l.day_night, "pitches": l.pitches,
            "home_runs": l.home_runs, "hbp": l.hbp}
