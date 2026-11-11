"""
Kelly staking.

The Kelly criterion says: if you have a genuine edge, the stake that grows
your bankroll fastest in the long run is

    f* = (b * p - q) / b

where b = decimal odds - 1 (the net profit per 1 unit if you win),
      p = your true win probability,
      q = 1 - p.

Full Kelly is a wild ride (huge swings). Nearly every professional bets a
FRACTION of it: a quarter (0.25) is the default in Iridium, exactly as you
asked for. Quarter Kelly keeps ~75% of the growth with a fraction of the
volatility.

For a prediction-market contract priced at c dollars (payout $1):
      b = (1 - c) / c
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class StakePlan:
    full_kelly: float          # fraction of bankroll (can be negative = no bet)
    fraction: float            # the Kelly multiplier used (0.25 = quarter)
    recommended: float         # fraction of bankroll to stake after multiplier + cap
    stake: float               # in currency, given bankroll
    capped: bool               # True if the max-stake cap kicked in

    def as_pct(self) -> str:
        return f"{100.0 * self.recommended:.2f}%"


def kelly_fraction(p: float, decimal_odds: float) -> float:
    """Full Kelly fraction. Negative means the bet has no edge: do not bet."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0,1)")
    b = float(decimal_odds) - 1.0
    if b <= 0:
        raise ValueError("decimal odds must exceed 1.0")
    return (b * p - (1.0 - p)) / b


def kelly_fraction_contract(p: float, contract_price: float) -> float:
    """Full Kelly for a YES contract at `contract_price` dollars paying $1."""
    if not 0.0 < contract_price < 1.0:
        raise ValueError("contract price must be in (0,1)")
    return kelly_fraction(p, 1.0 / contract_price)


def plan(
    p: float,
    decimal_odds: float,
    bankroll: float,
    fraction: float = 0.25,
    max_pct: float = 0.03,
) -> StakePlan:
    """
    Turn an edge into a stake.

    fraction : Kelly multiplier (0.25 = quarter Kelly).
    max_pct  : hard cap on any single stake as a share of bankroll (3% default).
               The cap is your seatbelt against a model that is confidently wrong.
    """
    full = kelly_fraction(p, decimal_odds)
    if full <= 0:
        return StakePlan(full, fraction, 0.0, 0.0, False)
    rec = full * fraction
    capped = rec > max_pct
    rec = min(rec, max_pct)
    return StakePlan(full, fraction, rec, round(bankroll * rec, 2), capped)


def plan_contract(p: float, contract_price: float, bankroll: float, fraction: float = 0.25, max_pct: float = 0.03) -> StakePlan:
    return plan(p, 1.0 / contract_price, bankroll, fraction, max_pct)
