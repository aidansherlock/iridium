"""
Probability structure for lines: every estimate is a full (win, loss, push) triple.

A total of 8 (an integer) has real push mass: the game can land exactly on 8.
Under is NOT 1 - Over; it is 1 - Over - Push. A half line has no push. The same
holds for spreads. Everything here returns triples that sum to one and are
monotonic in the line (a harder line can never be more likely than an easier one).

Two engines:
  * `normal_triple`   continuous margin / total ~ Normal(mu, sd), discretised to
                      integer outcomes so integer lines get their push mass
                      (P(total == L) = Phi((L+.5-mu)/sd) - Phi((L-.5-mu)/sd)).
  * `matrix_triple`   an explicit score grid (soccer Poisson), exact.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


@dataclass(frozen=True)
class Triple:
    win: float
    loss: float
    push: float

    def as_dict(self):
        return {"p_win": self.win, "p_loss": self.loss, "p_push": self.push}

    @property
    def win_given_decided(self) -> Optional[float]:
        d = self.win + self.loss
        return (self.win / d) if d > 0 else None


def _is_integer(x: float) -> bool:
    return abs(x - round(x)) < 1e-9


def normal_over_triple(mu: float, sd: float, line: float) -> Triple:
    """P(total > line), P(total < line), P(total == line) for a total ~ Normal(mu, sd) rounded to integers."""
    if sd <= 0:
        raise ValueError("sd must be positive")
    if _is_integer(line):
        hi = normal_cdf((line + 0.5 - mu) / sd)
        lo = normal_cdf((line - 0.5 - mu) / sd)
        push = max(0.0, hi - lo)
        over = 1.0 - hi
        under = lo
    else:
        # half line: the nearest integers straddle it, no push
        over = 1.0 - normal_cdf((math.floor(line) + 0.5 - mu) / sd)
        under = 1.0 - over
        push = 0.0
    return _norm(Triple(over, under, push))


def normal_cover_triple(mu_margin: float, sd: float, spread_for_side: float) -> Triple:
    """Cover / lose / push for a side laying `spread_for_side` (e.g. -3 or +1.5); margin from that side's view ~ Normal."""
    # side covers when margin + spread > 0, pushes when margin + spread == 0
    line = -spread_for_side          # cover <=> margin > line
    return normal_over_triple(mu_margin, sd, line)


def matrix_over_triple(m: List[List[float]], line: float) -> Triple:
    n = len(m)
    over = under = push = 0.0
    for h in range(n):
        for a in range(n):
            t = h + a
            if t > line + 1e-9:
                over += m[h][a]
            elif t < line - 1e-9:
                under += m[h][a]
            else:
                push += m[h][a]
    return _norm(Triple(over, under, push))


def matrix_cover_triple(m: List[List[float]], spread_home: float, home_side: bool = True) -> Triple:
    n = len(m)
    win = loss = push = 0.0
    for h in range(n):
        for a in range(n):
            adj = (h - a) + spread_home if home_side else (a - h) - spread_home
            if adj > 1e-9:
                win += m[h][a]
            elif adj < -1e-9:
                loss += m[h][a]
            else:
                push += m[h][a]
    return _norm(Triple(win, loss, push))


def _norm(t: Triple) -> Triple:
    s = t.win + t.loss + t.push
    if s <= 0:
        return Triple(0.0, 0.0, 1.0)
    return Triple(t.win / s, t.loss / s, t.push / s)


def fair_decimal_with_push(t: Triple) -> Optional[float]:
    """Break-even decimal price for a win/loss/push contract (pushes refund the stake)."""
    if t.win <= 0:
        return None
    return (t.win + t.loss) / t.win


def ev_per_unit(t: Triple, decimal_odds: float) -> float:
    """Expected profit per unit staked with explicit push mass."""
    return t.win * (decimal_odds - 1.0) - t.loss
