"""
The Trend Engine.

Give it any stat as a dated series (one number per game) and it returns a
TrendReport: recent windows, a decay-weighted average, the direction of
travel, how unusual the recent run is, streaks, hit rate against a line, a
regression-to-the-mean flag, and a Freshness Index so you know whether the
trend is built on this season or on ancient history.

The same engine runs on every stat in every sport: team runs per game,
a pitcher's strikeouts, a guard's points, a keeper's save percentage.

Key outputs (plain English)
---------------------------
weighted_mean : the "now" value: recent games count more than old ones.
slope         : per-game direction. Positive = improving.
z_recent      : how many standard deviations the last-N average sits from
                the long-run average. |z| >= 1.5 is unusual.
regression    : True when a hot/cold run is extreme AND the stat is one that
                is known to bounce back (shooting %, BABIP, PDO ...). A
                regression flag is a warning to fade the trend, not ride it.
hit_rate      : share of games over the given line (for props/totals).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from ..core import decay

DateLike = Union[date, datetime]

# Stats known to be noisy / luck-driven: extreme recent values tend to bounce back.
REGRESSION_PRONE = {
    "babip", "babip_against", "lob_pct", "sp_babip", "sp_lob_pct", "one_run_win_pct",
    "three_pct", "three_pct_l10", "opp_three_pct", "clutch_net_rtg", "sh_pct", "pdo",
    "shot_conversion", "luck", "ft_pct", "hr9", "sp_hr9",
}


@dataclass
class Observation:
    when: DateLike
    value: float
    line: Optional[float] = None       # the prop/total line that game, if any
    opponent: Optional[str] = None
    home: Optional[bool] = None
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TrendReport:
    key: str
    label: str
    n: int
    season_mean: Optional[float]
    weighted_mean: Optional[float]
    last3: Optional[float]
    last5: Optional[float]
    last10: Optional[float]
    last20: Optional[float]
    slope_per_game: Optional[float]
    z_recent: Optional[float]           # last5 vs season, in SDs of the game-level values
    sd: Optional[float]
    cv: Optional[float]                 # coefficient of variation (volatility)
    streak: int                         # +n above season mean n games running, -n below
    hit_rate: Optional[float]           # share over line (when lines given)
    hit_rate_l10: Optional[float]
    freshness: float
    freshness_label: str
    effective_n: float
    direction: str                      # RISING / FALLING / FLAT
    regression_flag: bool
    home_mean: Optional[float] = None
    away_mean: Optional[float] = None
    notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [f"{self.label}: now {self._f(self.weighted_mean)} (season {self._f(self.season_mean)}, L5 {self._f(self.last5)})"]
        parts.append(f"{self.direction.lower()}")
        if self.z_recent is not None and abs(self.z_recent) >= 1.0:
            parts.append(f"recent run is {abs(self.z_recent):.1f} SD {'above' if self.z_recent > 0 else 'below'} normal")
        if self.regression_flag:
            parts.append("REGRESSION LIKELY")
        parts.append(f"{self.freshness_label.lower()} data")
        return " · ".join(parts)

    @staticmethod
    def _f(x: Optional[float]) -> str:
        return "n/a" if x is None else (f"{x:.3f}" if abs(x) < 1 else f"{x:.2f}")

    def to_dict(self) -> Dict[str, Any]:
        return self.__dict__.copy()


def _mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def _sd(xs: Sequence[float]) -> Optional[float]:
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _slope(ys: Sequence[float]) -> Optional[float]:
    n = len(ys)
    if n < 3:
        return None
    xs = list(range(n))
    mx, my = (n - 1) / 2.0, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else None


def analyze(
    key: str,
    label: str,
    obs: Sequence[Observation],
    asof: DateLike,
    half_life_days: float,
    season_start: Optional[DateLike] = None,
    season_penalty: float = 0.35,
    higher_is_better: Optional[bool] = True,
) -> TrendReport:
    """Build a TrendReport from dated observations (any order)."""
    o = sorted(obs, key=lambda x: x.when if isinstance(x.when, datetime) else datetime.combine(x.when, datetime.min.time()))
    vals = [x.value for x in o]
    n = len(vals)
    if n == 0:
        return TrendReport(key, label, 0, None, None, None, None, None, None, None, None, None, None, 0, None, None, 0.0, "STALE", 0.0, "FLAT", False, notes=["no data"])
    dates = [x.when for x in o]
    w = decay.weights_for(dates, asof, half_life_days, season_start, season_penalty)
    fr = decay.freshness(dates, asof, half_life_days, season_start, season_penalty)
    season_mean = sum(vals) / n                          # n > 0 here
    wmean = decay.weighted_mean(vals, w)
    sd = _sd(vals)
    last = lambda k: _mean(vals[-k:]) if n >= 1 else None
    l3, l5, l10, l20 = last(3), last(5), last(10), last(20)
    slope = _slope(vals[-min(n, 15):])
    z = None
    if sd and sd > 0 and n >= 6 and l5 is not None:
        k = min(5, n)
        z = (l5 - season_mean) / (sd / math.sqrt(k))
    # streak relative to season mean
    streak = 0
    for v in reversed(vals):
        s = 1 if v > season_mean else (-1 if v < season_mean else 0)
        if s == 0:
            break
        if streak == 0:
            streak = s
        elif (s > 0) == (streak > 0):
            streak += s
        else:
            break
    lined = [(x.value, x.line) for x in o if x.line is not None]
    hit = _mean([1.0 if v > ln else 0.0 for v, ln in lined]) if lined else None
    hit10 = _mean([1.0 if v > ln else 0.0 for v, ln in lined[-10:]]) if lined else None
    home_vals = [x.value for x in o if x.home is True]
    away_vals = [x.value for x in o if x.home is False]
    direction = "FLAT"
    if slope is not None and sd:
        # a slope that moves ~ half an SD over 10 games is a real drift
        if slope * 10 > 0.5 * sd:
            direction = "RISING"
        elif slope * 10 < -0.5 * sd:
            direction = "FALLING"
    reg = False
    notes: List[str] = []
    if z is not None and abs(z) >= 1.5 and key in REGRESSION_PRONE:
        reg = True
        notes.append(f"{label} is a luck-driven stat and the recent run is extreme: expect it to come back toward {TrendReport._f(season_mean)}")
    if fr.label == "STALE":
        notes.append("Most of this sample is old (prior season or long ago); treat as background, not a live trend")
    cv = (sd / abs(season_mean)) if (sd is not None and season_mean) else None
    return TrendReport(
        key, label, n, season_mean, wmean, l3, l5, l10, l20, slope, z, sd, cv, streak, hit, hit10,
        fr.index, fr.label, decay.effective_sample_size(w), direction, reg,
        _mean(home_vals), _mean(away_vals), notes,
    )


def compare(home: TrendReport, away: TrendReport, higher_is_better: Optional[bool] = True) -> Dict[str, Any]:
    """Which side has the edge on this stat right now, and how big is it?"""
    if home.weighted_mean is None or away.weighted_mean is None:
        return {"edge": None, "favours": None}
    diff = home.weighted_mean - away.weighted_mean
    pooled_sd = None
    if home.sd and away.sd:
        pooled_sd = math.sqrt((home.sd ** 2 + away.sd ** 2) / 2.0)
    effect = (diff / pooled_sd) if pooled_sd else None
    favours = None
    if higher_is_better is not None and diff != 0:
        favours = ("home" if diff > 0 else "away") if higher_is_better else ("away" if diff > 0 else "home")
    return {"edge": diff, "effect_size": effect, "favours": favours, "freshness": min(home.freshness, away.freshness)}
