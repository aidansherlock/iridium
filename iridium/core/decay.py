"""
Recency decay and the Freshness Index.

The problem you spotted yourself: a head-to-head record that is mostly from
LAST season tells you very little about THIS season. Rosters turn over,
pitchers change, coaches change. Iridium never treats an old game like a
recent one.

Every observation gets a weight:

    weight = 0.5 ** (days_ago / half_life)  *  (season_penalty if prior season)

So with a 30-day half-life, a game 30 days ago counts half as much as one
today, 60 days ago a quarter, and a game from last season is additionally cut
(default: to 35% of what its age alone would give it).

The Freshness Index (0..1) is the average weight of the sample. It tells you,
at a glance, whether a "trend" is built on current information:

    >= 0.60  FRESH   (mostly recent, this season)
    0.30-0.6 MIXED
    <  0.30  STALE   (mostly old: treat as background, not a signal)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, List, Optional, Sequence, Tuple, Union

DateLike = Union[date, datetime]


def _to_date(d: DateLike) -> date:
    return d.date() if isinstance(d, datetime) else d


def weight(days_ago: float, half_life_days: float, prior_season: bool = False, season_penalty: float = 0.35) -> float:
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    w = 0.5 ** (max(0.0, days_ago) / half_life_days)
    if prior_season:
        w *= season_penalty
    return w


def weights_for(dates: Sequence[DateLike], asof: DateLike, half_life_days: float, season_start: Optional[DateLike] = None, season_penalty: float = 0.35) -> List[float]:
    a = _to_date(asof)
    ss = _to_date(season_start) if season_start else None
    out = []
    for d in dates:
        dd = _to_date(d)
        days = (a - dd).days
        prior = bool(ss and dd < ss)
        out.append(weight(days, half_life_days, prior, season_penalty))
    return out


def weighted_mean(values: Sequence[float], weights: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    tw = sum(weights)
    if tw <= 0:
        return None
    return sum(v * w for v, w in zip(values, weights)) / tw


@dataclass
class Freshness:
    index: float          # 0..1 average weight
    n: int
    n_current_season: int
    label: str            # FRESH / MIXED / STALE

    def describe(self) -> str:
        return f"{self.label} (freshness {self.index:.2f}; {self.n_current_season}/{self.n} games from this season)"


def freshness(dates: Sequence[DateLike], asof: DateLike, half_life_days: float, season_start: Optional[DateLike] = None, season_penalty: float = 0.35) -> Freshness:
    if not dates:
        return Freshness(0.0, 0, 0, "STALE")
    w = weights_for(dates, asof, half_life_days, season_start, season_penalty)
    idx = sum(w) / len(w)
    ss = _to_date(season_start) if season_start else None
    n_cur = sum(1 for d in dates if not ss or _to_date(d) >= ss)
    label = "FRESH" if idx >= 0.60 else ("MIXED" if idx >= 0.30 else "STALE")
    return Freshness(idx, len(dates), n_cur, label)


def effective_sample_size(weights: Sequence[float]) -> float:
    """Kish's effective n: how many 'full-weight' games the sample is really worth."""
    s = sum(weights)
    s2 = sum(w * w for w in weights)
    return (s * s / s2) if s2 > 0 else 0.0
