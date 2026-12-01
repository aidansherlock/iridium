"""
The SportSpec: everything Iridium needs to know about a sport in one object.

Each sport module (mlb.py, nfl.py, ...) builds one SportSpec containing:
  * how the sport is named in each data source,
  * which markets exist (2-way vs 3-way, spreads, totals),
  * the key numbers that make a half-point matter (NFL 3 and 7, MLB 1.5 ...),
  * how quickly information goes stale (decay half-life),
  * what counts as a "big" Pinnacle move,
  * the full stat catalog ("every stat"), and
  * a baseline model that turns stats into a fair probability.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..core.prob import Triple, matrix_cover_triple, matrix_over_triple, normal_cover_triple, normal_over_triple

# ----------------------------------------------------------------------------
# Stat catalog
# ----------------------------------------------------------------------------


@dataclass(frozen=True)
class StatDef:
    key: str
    label: str
    entity: str            # team | pitcher | batter | qb | player | goalie | skater | context
    category: str          # offense | defense | pitching | results | form | advanced | situational | props | market
    higher_is_better: Optional[bool]   # None = neutral (pace, tempo, hand)
    unit: str = ""
    source: str = "espn"   # espn | mlb_statsapi | nhl_api | derived | external | odds
    description: str = ""


def stat(key, label, entity, category, hib, unit="", source="espn", desc="") -> StatDef:
    return StatDef(key, label, entity, category, hib, unit, source, desc)


# ----------------------------------------------------------------------------
# Model output
# ----------------------------------------------------------------------------


@dataclass
class ModelOutput:
    """A model's estimates for one game. Every line estimate is a full win/loss/push triple;
    `over_prob` / `home_cover_prob` are the WIN legs of those triples (never 1 - the other side)."""
    home_prob: float
    away_prob: float
    draw_prob: float = 0.0
    expected_total: Optional[float] = None
    expected_margin: Optional[float] = None    # home minus away
    over_prob: Optional[float] = None           # vs the market total if given
    home_cover_prob: Optional[float] = None     # vs the market spread if given
    notes: List[str] = field(default_factory=list)
    inputs_used: Dict[str, float] = field(default_factory=dict)
    confidence: float = 0.5                     # 0..1, how complete the inputs were
    over_triple: Optional[Triple] = None        # (over, under, push) at the market total
    cover_triple: Optional[Triple] = None       # (home covers, away covers, push) at the market spread
    missing_inputs: List[str] = field(default_factory=list)
    status: str = "experimental"                # experimental | validated (never set by code; needs a validation report)

    @property
    def under_prob(self) -> Optional[float]:
        return self.over_triple.loss if self.over_triple else None

    @property
    def away_cover_prob(self) -> Optional[float]:
        return self.cover_triple.loss if self.cover_triple else None

    def set_total(self, mu: float, sd: float, line: float) -> None:
        self.over_triple = normal_over_triple(mu, sd, line)
        self.over_prob = self.over_triple.win

    def set_spread(self, mu_margin: float, sd: float, spread_home: float) -> None:
        self.cover_triple = normal_cover_triple(mu_margin, sd, spread_home)
        self.home_cover_prob = self.cover_triple.win

    def side_prob(self, market: str, side: str, home: str, away: str) -> Optional[float]:
        """The WIN probability for one exact side (push excluded)."""
        if market == "h2h":
            return self.home_prob if side == home else (self.away_prob if side == away else (self.draw_prob if side == "Draw" else None))
        if market == "spreads" and self.cover_triple:
            return self.cover_triple.win if side == home else (self.cover_triple.loss if side == away else None)
        if market == "totals" and self.over_triple:
            s = side.lower()
            return self.over_triple.win if s == "over" else (self.over_triple.loss if s == "under" else None)
        return None

    def side_triple(self, market: str, side: str, home: str, away: str) -> Optional[Triple]:
        if market == "spreads" and self.cover_triple:
            t = self.cover_triple
            return t if side == home else (Triple(t.loss, t.win, t.push) if side == away else None)
        if market == "totals" and self.over_triple:
            t = self.over_triple
            return t if side.lower() == "over" else (Triple(t.loss, t.win, t.push) if side.lower() == "under" else None)
        p = self.side_prob(market, side, home, away)
        return Triple(p, 1 - p, 0.0) if p is not None else None


# ----------------------------------------------------------------------------
# Shared math
# ----------------------------------------------------------------------------


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def margin_to_prob(expected_margin: float, sd: float) -> float:
    """P(home wins) when the final margin ~ Normal(expected_margin, sd)."""
    return normal_cdf(expected_margin / sd)


def cover_prob(expected_margin: float, spread_home: float, sd: float) -> float:
    """P(home covers a spread of `spread_home`, e.g. -3.5). Integer spreads carry push mass (excluded here)."""
    return normal_cover_triple(expected_margin, sd, spread_home).win


def over_prob(expected_total: float, line: float, sd: float) -> float:
    """P(total goes over). For an integer line the push mass is excluded, so Under = 1 - Over - Push."""
    return normal_over_triple(expected_total, sd, line).win


def poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * lam ** k / math.factorial(k)


def poisson_matrix(lam_home: float, lam_away: float, max_goals: int = 10, rho: float = 0.0) -> List[List[float]]:
    """Score-probability grid with optional Dixon-Coles low-score correction (rho)."""
    m = [[poisson_pmf(h, lam_home) * poisson_pmf(a, lam_away) for a in range(max_goals + 1)] for h in range(max_goals + 1)]
    if rho:
        def tau(h, a):
            if h == 0 and a == 0:
                return 1 - lam_home * lam_away * rho
            if h == 0 and a == 1:
                return 1 + lam_home * rho
            if h == 1 and a == 0:
                return 1 + lam_away * rho
            if h == 1 and a == 1:
                return 1 - rho
            return 1.0
        for h in range(2):
            for a in range(2):
                m[h][a] *= tau(h, a)
    total = sum(sum(r) for r in m)
    return [[x / total for x in r] for r in m]


def matrix_outcomes(m: List[List[float]]) -> Dict[str, float]:
    n = len(m)
    home = draw = away = 0.0
    for h in range(n):
        for a in range(n):
            if h > a:
                home += m[h][a]
            elif h == a:
                draw += m[h][a]
            else:
                away += m[h][a]
    return {"home": home, "draw": draw, "away": away}


def matrix_over(m: List[List[float]], line: float) -> float:
    n = len(m)
    return sum(m[h][a] for h in range(n) for a in range(n) if h + a > line)


def pythagorean(rs: float, ra: float, exponent: float = 1.83) -> float:
    if rs <= 0 and ra <= 0:
        return 0.5
    return rs ** exponent / (rs ** exponent + ra ** exponent)


def log5(p_a: float, p_b: float) -> float:
    """Bill James' log5: P(A beats B) from each side's win rate."""
    denom = p_a + p_b - 2 * p_a * p_b
    return 0.5 if denom == 0 else (p_a - p_a * p_b) / denom


def logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def inv_logit(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


# ----------------------------------------------------------------------------
# SportSpec
# ----------------------------------------------------------------------------

ModelFn = Callable[[Dict[str, float], Dict[str, float], Dict[str, Any]], ModelOutput]


@dataclass
class SportSpec:
    key: str                              # mlb, nfl, ...
    name: str
    odds_api_keys: List[str]              # the-odds-api sport keys (soccer has several)
    espn_paths: List[str]                 # e.g. baseball/mlb, soccer/eng.1
    markets: List[str]                    # h2h, spreads, totals
    three_way: bool                       # soccer h2h includes Draw
    key_numbers_spread: List[float]
    key_numbers_total: List[float]
    half_life_days: float                 # recency decay
    season_penalty: float                 # weight multiplier for prior-season games
    season_start_md: tuple                # (month, day) approx season start for freshness
    big_move_h2h: float                   # Pinnacle move in prob points considered big
    big_move_spread: float                # in points
    big_move_total: float                 # in points
    margin_sd: float                      # SD of final margin for spread<->prob
    total_sd: float                       # SD of final total
    home_adv: float                       # points (or goals) of home advantage
    stats: List[StatDef]
    model: ModelFn
    tags: List[str] = field(default_factory=list)

    def stat_keys(self) -> List[str]:
        return [s.key for s in self.stats]

    def stats_by_category(self) -> Dict[str, List[StatDef]]:
        out: Dict[str, List[StatDef]] = {}
        for s in self.stats:
            out.setdefault(s.category, []).append(s)
        return out

    def is_key_number(self, market: str, point: Optional[float]) -> bool:
        if point is None:
            return False
        nums = self.key_numbers_spread if market == "spreads" else self.key_numbers_total
        return any(abs(abs(point) - k) < 1e-9 for k in nums)

    def crosses_key_number(self, market: str, p_from: Optional[float], p_to: Optional[float]) -> Optional[float]:
        """Return the key number crossed when a line moves from p_from to p_to, else None."""
        if p_from is None or p_to is None or p_from == p_to:
            return None
        nums = self.key_numbers_spread if market == "spreads" else self.key_numbers_total
        lo, hi = sorted((abs(p_from), abs(p_to)))
        for k in nums:
            if lo <= k <= hi and (lo < k or hi > k):
                return k
        return None
