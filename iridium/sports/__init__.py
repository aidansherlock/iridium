"""Sport registry: one SportSpec per sport, looked up by key or by odds-api league key."""
from __future__ import annotations

from typing import Dict, List, Optional

from . import basketball, football, mlb, nhl, soccer, tennis
from .base import ModelOutput, SportSpec, StatDef

SPECS: Dict[str, SportSpec] = {
    "mlb": mlb.SPEC,
    "nfl": football.SPEC_NFL,
    "ncaaf": football.SPEC_NCAAF,
    "soccer": soccer.SPEC,
    "wnba": basketball.SPEC_WNBA,
    "nba": basketball.SPEC_NBA,
    "nhl": nhl.SPEC,
    "ncaamb": basketball.SPEC_NCAAMB,
    "tennis": tennis.SPEC,
}

_LEAGUE_TO_SPORT: Dict[str, str] = {}
_LEAGUE_PREFIXES: Dict[str, str] = {}      # "tennis_" -> "tennis" (wildcard keys discovered live)
for _k, _s in SPECS.items():
    for _lk in _s.odds_api_keys:
        if _lk.endswith("*"):
            _LEAGUE_PREFIXES[_lk[:-1]] = _k
        else:
            _LEAGUE_TO_SPORT[_lk] = _k


def get(key: str) -> SportSpec:
    k = key.lower()
    if k in SPECS:
        return SPECS[k]
    sp = sport_for_league(k)
    if sp:
        return SPECS[sp]
    raise KeyError(f"Unknown sport '{key}'. Known: {', '.join(SPECS)}")


def sport_for_league(league_key: str) -> Optional[str]:
    if league_key in _LEAGUE_TO_SPORT:
        return _LEAGUE_TO_SPORT[league_key]
    for prefix, sport in _LEAGUE_PREFIXES.items():
        if league_key.startswith(prefix):
            return sport
    return None


def all_keys() -> List[str]:
    return list(SPECS.keys())


def total_stat_count() -> int:
    return sum(len(s.stats) for s in SPECS.values())


__all__ = ["SPECS", "get", "sport_for_league", "all_keys", "SportSpec", "StatDef", "ModelOutput", "total_stat_count"]
