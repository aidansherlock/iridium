"""
Expected value (EV) and edge.

Sportsbook bet of 1 unit at decimal odds d with win probability p (pushes refunded):

    EV = p * (d - 1) - (1 - p)

Edge is the simpler 'probability points' version: p_true - p_implied, where
p_implied = 1/d. Both are reported because people think in both. +3% EV on a
-110 bet is a strong, professional-grade edge; most pros live in +1% to +4%.

Binary contracts (Kalshi / Polymarket)
--------------------------------------
A YES share pays $1. With an all-in cost c per share (price + fee at the size
you are buying):
    expected profit per share = p - c
    expected return on cost   = p / c - 1
These are plain cash flows: when c >= p the number is negative and stays
negative. Nothing here ever repairs a cost of $1 or more into attractive odds.
A tie or void state with its own payout (a 50-50 resolution, a refund) is a
third cash flow and is passed in explicitly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .odds import decimal_to_implied


@dataclass
class EVResult:
    p_true: float
    decimal_odds: float   # for contracts: payout per 1 unit of all-in cost (may be <= 1 when the trade is bad)
    p_implied: float      # for contracts: the all-in cost per $1 of payout
    edge: float           # probability points (p_true - p_implied)
    ev_per_unit: float    # expected profit per 1 unit staked / per 1 unit of all-in cost
    fair_decimal: float   # 1 / p_true

    @property
    def ev_pct(self) -> float:
        return 100.0 * self.ev_per_unit

    @property
    def edge_pct(self) -> float:
        return 100.0 * self.edge


def expected_value(p_true: float, decimal_odds: float) -> EVResult:
    if not 0.0 < p_true < 1.0:
        raise ValueError("p_true must be in (0,1)")
    d = float(decimal_odds)
    if d <= 1.0:
        raise ValueError("decimal odds must exceed 1.0")
    imp = decimal_to_implied(d)
    ev = p_true * (d - 1.0) - (1.0 - p_true)
    return EVResult(p_true, d, imp, p_true - imp, ev, 1.0 / p_true)


def expected_value_triple(p_win: float, p_loss: float, decimal_odds: float) -> float:
    """EV per unit with explicit push mass (whatever is not win or loss is refunded)."""
    return p_win * (float(decimal_odds) - 1.0) - p_loss


def kalshi_fee(price: float, contracts: float = 1.0, rate: float = 0.07, multiplier: float = 1.0) -> float:
    """Kalshi taker fee for an ORDER of `contracts` at `price`: round_up(M x rate x C x P x (1 - P)), once for the whole order.
    Source: Kalshi fee schedule effective 2026-07-07 (read 2026-10-31). Its worked table rounds UP to the cent (one contract at
    $0.50 is $0.02, a hundred are $1.75), so the cent is used here: it is the conservative (higher) figure. The sports series
    (KXNFLGAME, KXNBA, KXMLBGAME, KXNHL, ...) carry multiplier 1. Contracts may be fractional (the fixed-point book allows it)."""
    raw = multiplier * rate * price * (1.0 - price) * contracts
    return math.ceil(raw * 100.0 - 1e-9) / 100.0


def polymarket_fee(price: float, shares: float, rate: Optional[float]) -> Optional[float]:
    """Polymarket taker fee for `shares` at `price` under a fee RATE (fraction, e.g. 0.02): notional * rate * (1 - price),
    rounded to five decimals (USDC precision). None when the rate is unknown: an unknown fee is never treated as zero."""
    if rate is None:
        return None
    return round(shares * price * (1.0 - price) * rate, 5)


def contract_ev(p_true: float, price: float, fee_per_contract: float = 0.0) -> EVResult:
    """
    Cash-flow EV of buying one YES share at `price` (dollars, pays $1) with `fee_per_contract` on top.
    Per 1 unit of ALL-IN cost so it is comparable with sportsbook EV. A cost at or above the payout
    gives a negative number, as it should.
    """
    if not 0.0 < p_true < 1.0:
        raise ValueError("p_true must be in (0,1)")
    if price <= 0.0:
        raise ValueError("price must be positive")
    cost = price + max(0.0, fee_per_contract)
    ev_unit = (p_true - cost) / cost          # expected profit per $1 of cost = p/c - 1
    return EVResult(p_true, 1.0 / cost, cost, p_true - cost, ev_unit, 1.0 / p_true)


def contract_cashflow_ev(p_win: float, cost: float, p_tie: float = 0.0, tie_payout: float = 0.0, payout: float = 1.0) -> float:
    """Expected profit per 1 unit of all-in cost for a share paying `payout` on a win, `tie_payout` on a tie
    (0 = the share loses on a tie, 0.5 = a 50-50 resolution, `cost` = a refund) and nothing on a loss."""
    if cost <= 0:
        raise ValueError("cost must be positive")
    exp = p_win * payout + p_tie * tie_payout
    return (exp - cost) / cost


def breakeven_prob(decimal_odds: float) -> float:
    return decimal_to_implied(decimal_odds)
