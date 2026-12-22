"""
Shared pieces for the adapters whose terms allow a paid product (nflverse, CollegeFootballData, CollegeBasketballData,
Retrosheet, Lahman, National Weather Service): a file cache that keeps the original fetch time, and one function that
turns a list of finished games into the same TeamProfile fields the Stats tab and the models already read.
"""
from __future__ import annotations

import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..stats.matchup import PastGame
from ..stats.profile import TeamProfile
from ..stats.trends import Observation
from .sources import SourceGated

SERIES_KEYS = {"mlb": ("runs_per_game", "runs_allowed_per_game", "run_diff_game"), "nfl": ("ppg", "pa_pg", "point_diff"), "ncaaf": ("ppg", "pa_pg", "point_diff"),
               "nba": ("ppg", "papg", "margin"), "wnba": ("ppg", "papg", "margin"), "ncaamb": ("ppg", "papg", "margin")}
PACE = {"nba": 99.0, "wnba": 96.0, "ncaamb": 68.0}


def cache_dir() -> Path:
    from ..config import DATA_DIR
    return DATA_DIR / "sources"


MAGIC = {".gz": b"\x1f\x8b", ".zip": b"PK"}


def _is_what_it_says(path: Path, body: bytes) -> bool:
    """A .gz must start like gzip and a .zip like a zip. An error page or a JSON answer saved under that name would be
    served from the cache until it expired, with the source silently empty."""
    return body.startswith(MAGIC.get(path.suffix.lower(), b""))


def cached_file(http: Any, url: str, path: Path, max_age_s: float) -> Optional[bytes]:
    """The file's bytes: from disk while it is younger than `max_age_s`, else fetched and saved (the file's own mtime
    is the fetch time). A failed fetch falls back to the older copy when there is one; None when there is nothing.
    A body that is not the kind of file its name says is a failed fetch, and such a file on disk is never served."""
    path = Path(path)
    try:
        if path.exists() and (time.time() - path.stat().st_mtime) <= max_age_s:
            body = path.read_bytes()
            if _is_what_it_says(path, body):
                return body
    except OSError:
        pass
    try:
        status, _h, body = http.request(url, accept="*/*")
        if status >= 400 or not body:
            raise RuntimeError(f"HTTP {status}")
        if not _is_what_it_says(path, body):
            raise RuntimeError("not the file type its name says")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        return body
    except SourceGated:
        raise
    except Exception:
        try:
            body = path.read_bytes() if path.exists() else None
            return body if body and _is_what_it_says(path, body) else None
        except OSError:
            return None


def fill_team_form(prof: TeamProfile, sport: str, games: List[Dict[str, Any]], commence: datetime, source: str, history_only: bool = False) -> int:
    """Finished games ({date, home, away, home_score, away_score, [spread_home, total_line, home_starter, away_starter]},
    full team names) -> per-game series, the played-games log, season aggregates and rest context.
    history_only=True (a source that has past seasons but not this one): the log and series are filled for records and
    head-to-head, but no current-season aggregate or rest figure is written, because none is known."""
    keyf, keya, keyd = SERIES_KEYS.get(sport, ("gf_pg", "ga_pg", "goal_diff_game"))
    pf: List[Observation] = []
    pa: List[Observation] = []
    pd: List[Observation] = []
    last_dates: List[date] = []
    seen = set()
    for g in sorted(games, key=lambda x: (x["date"], x["home"], x["away"], x.get("game_number") or 0)):
        key = (g["date"], g["home"], g["away"], g.get("game_number") or 0)
        if key in seen or prof.team not in (g["home"], g["away"]):
            continue
        seen.add(key)
        is_home = g["home"] == prof.team
        mine, theirs = (g["home_score"], g["away_score"]) if is_home else (g["away_score"], g["home_score"])
        opp = g["away"] if is_home else g["home"]
        d = g["date"]
        pf.append(Observation(d, mine, None, opp, is_home))
        pa.append(Observation(d, theirs, None, opp, is_home))
        pd.append(Observation(d, mine - theirs, None, opp, is_home))
        prof.games.append(PastGame(d, g["home"], g["away"], g["home_score"], g["away_score"], g.get("home_starter"), g.get("away_starter"), g.get("spread_home"), g.get("total_line")))
        if d < commence.date():
            last_dates.append(d)
    if not pf:
        return 0
    prof.series[keyf], prof.series[keya], prof.series[keyd] = pf, pa, pd
    prof.source = source
    if history_only:
        return len(pf)
    _rest_context(prof, sport, commence, last_dates)
    base = [o for o in pf if o.when >= prof.season_start]
    n = len(base)
    if n < 3:                                                # last season's averages are another team's: no season figure until three games exist
        prof.notes.append("Fewer than 3 games this season: season averages are not formed, and last season's are not used in their place.")
        return len(pf)
    prof.stats[keyf] = sum(o.value for o in base) / n
    prof.stats[keya] = sum(o.value for o in [x for x in pa if x.when >= prof.season_start][-n:]) / n
    prof.stats[keyd] = prof.stats[keyf] - prof.stats[keya]
    prof.stats["games"] = float(n)
    season_pd = [x for x in pd if x.when >= prof.season_start]
    if season_pd:
        prof.stats["win_pct"] = sum(1 for o in season_pd if o.value > 0) / len(season_pd)
    if sport in PACE:
        prof.stats["net_rtg"] = prof.stats[keyd] * 100.0 / PACE[sport]
        prof.stats["ortg"] = prof.stats[keyf] * 100.0 / PACE[sport]
        prof.stats["drtg"] = prof.stats[keya] * 100.0 / PACE[sport]
    if sport in ("nfl", "ncaaf"):
        prof.stats["point_diff"] = prof.stats[keyd]
    return len(pf)


def _rest_context(prof: TeamProfile, sport: str, commence: datetime, last_dates: List[date]) -> None:
    if last_dates:
        rest = (commence.date() - max(last_dates)).days
        prof.context["rest_days"] = float(rest)
        prof.context["b2b"] = 1.0 if rest <= 1 else 0.0
        prof.context["three_in_four"] = 1.0 if len([d for d in last_dates if (commence.date() - d).days <= 3]) >= 2 else 0.0
        if sport in ("nfl", "ncaaf"):
            prof.context["short_week"] = 1.0 if rest <= 5 else 0.0
            prof.context["off_bye"] = 1.0 if rest >= 13 else 0.0
