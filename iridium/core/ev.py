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
from typing import Dict, Optional, Tuple

from .odds import decimal_to_implied, implied_to_american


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


# ---------------------------------------------------------------- resting (maker) orders on Kalshi
MAKER_RATE = 0.0175
# What a share pays in the tie / push state, by the rule the contract declares. "refund" pays back the all-in cost.
# The names of iridium/markets/contracts.py (push, loss, win, half) and the plain words (refund, split, 50-50) both read.
_REFUND = ("refund", "push")
_TIE_FIXED = {"loss": 0.0, "split": 0.5, "50-50": 0.5, "half": 0.5, "win": 1.0}


def kalshi_maker_fee(price: float, contracts: float = 1.0, rate: float = MAKER_RATE, multiplier: float = 0.0) -> float:
    """Kalshi fee for a RESTING order that is filled: round_up(M x 0.0175 x C x P x (1 - P)), once for the order, to the cent.
    Source: the same fee schedule as kalshi_fee (effective 2026-07-07). Most series charge a maker nothing, so the multiplier
    defaults to 0; a series with a maker fee passes its own (1 or 0.5)."""
    if not 0.0 < price < 1.0:
        raise ValueError("price must be in (0,1)")
    if contracts <= 0.0:
        raise ValueError("contracts must be positive")
    if multiplier <= 0.0:
        return 0.0
    raw = multiplier * rate * price * (1.0 - price) * contracts
    return math.ceil(raw * 100.0 - 1e-9) / 100.0


def classify_kalshi_fill_fee(price: float, contracts: float, actual_fee: Optional[float], taker_rate: float = 0.07,
                             maker_rate: float = MAKER_RATE, tolerance: float = 0.015) -> str:
    """Which side of the book a fill was on, read from the fee that was charged: "taker", "maker_fee", "maker_zero" or
    "unknown". The fee is compared with the published schedule at multipliers 1 and one half. A fee that fits neither side,
    or fits both equally (one contract at 50c: 1c is the maker fee and the half-rate taker fee), is "unknown", never a guess."""
    if actual_fee is None or contracts <= 0 or not 0.0 < price < 1.0 or actual_fee < 0:
        return "unknown"
    if actual_fee <= 1e-9:
        return "maker_zero"
    taker_m1 = kalshi_fee(price, contracts, rate=taker_rate, multiplier=1.0)
    takers = (taker_m1, kalshi_fee(price, contracts, rate=taker_rate, multiplier=0.5))
    makers = (kalshi_maker_fee(price, contracts, rate=maker_rate, multiplier=1.0), kalshi_maker_fee(price, contracts, rate=maker_rate, multiplier=0.5))
    tol = max(tolerance, 0.02 * contracts * 0.01)          # an order filled in parts is rounded per part: a little slack per contract
    d_taker = min(abs(actual_fee - f) for f in takers)
    d_maker = min(abs(actual_fee - f) for f in makers)
    if d_maker <= tol and d_taker <= tol and abs(d_maker - d_taker) <= 1e-9:
        return "unknown"
    if d_maker <= tol and d_maker < d_taker and actual_fee < 0.6 * taker_m1:
        return "maker_fee"
    if (d_taker <= tol and d_taker <= d_maker) or actual_fee >= 0.75 * taker_m1:
        return "taker"
    return "unknown"


@dataclass(frozen=True)
class MakerLimitPlan:
    p_fair_decided: float
    contracts: float
    min_ev: float
    taker_max_ask_cents: Optional[int]        # highest whole cent (1..99) with taker EV >= min_ev
    target_maker_bid_cents: Optional[int]     # highest whole cent (1..99) with maker EV >= min_ev
    maker_fee_total: Optional[float]          # total order fee at target_maker_bid_cents
    maker_all_in_cost: Optional[float]        # per-share all-in cost at target_maker_bid_cents
    maker_ev: Optional[float]                 # EV per $1 of all-in cost at target_maker_bid_cents
    taker_fee_at_same_price: Optional[float]  # what the taker fee would be at target_maker_bid_cents
    taker_ev_at_same_price: Optional[float]   # taker EV if crossing at target_maker_bid_cents
    fee_saved_total: Optional[float]          # taker_fee_at_same_price - maker_fee_total
    cancel_trigger_prob: Optional[float]      # P(win | decided) where EV at target_maker_bid_cents hits 0.0
    cancel_trigger_american: Optional[int]    # rounded American odds for cancel_trigger_prob
    tie_rule: Optional[str]
    p_tie: float
    p_push: float


def _settles(tie_rule: Optional[str], p_void: float) -> bool:
    """Is the tie / push cash flow known? With no such state any rule will do; with one, the rule must be declared."""
    return p_void <= 0.0 or tie_rule in _REFUND or tie_rule in _TIE_FIXED


def _tie_pay(tie_rule: Optional[str], cost: float) -> float:
    return _TIE_FIXED.get(tie_rule or "", cost)            # refund and push pay back the cost


def _zero_ev_prob(cost: float, tie_rule: Optional[str], p_void: float) -> Optional[float]:
    """P(win | decided) at which a share bought for `cost` all-in is worth exactly its cost. None when no probability does it."""
    if p_void >= 1.0:
        return None
    p = cost if (p_void <= 0.0 or tie_rule in _REFUND) else (cost - p_void * _TIE_FIXED[tie_rule or ""]) / (1.0 - p_void)
    return p if 0.0 < p < 1.0 else None


def cancel_trigger_for_bid(resting_bid_cents: int, contracts: float = 100.0, tie_rule: Optional[str] = None, p_tie: float = 0.0,
                           p_push: float = 0.0, maker_rate: float = MAKER_RATE, maker_mult: float = 0.0) -> Optional[float]:
    """The reference probability, P(win | decided), at which a resting bid of `resting_bid_cents` is worth 0% after its fee.
    At or below it the bid should come down. None when the tie rule is not declared for a line that can tie or push
    (unknown is not zero), or when no probability between 0 and 1 makes the bid worth its cost."""
    c = int(resting_bid_cents)
    if not 1 <= c <= 99:
        raise ValueError("a resting bid is a whole number of cents from 1 to 99")
    p_void = min(1.0, p_tie + p_push)
    if not _settles(tie_rule, p_void):
        return None
    px = c / 100.0
    return _zero_ev_prob(px + kalshi_maker_fee(px, contracts, maker_rate, maker_mult) / contracts, tie_rule, p_void)


def maker_limit_plan(p_fair_decided: float, contracts: float = 100.0, min_ev: float = 0.015, maker_mult: float = 0.0,
                     maker_rate: float = MAKER_RATE, taker_rate: float = 0.07, taker_mult: float = 1.0,
                     tie_rule: Optional[str] = None, p_tie: float = 0.0, p_push: float = 0.0) -> MakerLimitPlan:
    """The highest whole-cent bid to rest (and the highest ask to cross) that still clears `min_ev` after the fee for an order
    of `contracts`, what resting saves against crossing at that price, and the reference probability at which the resting bid
    stops being worth its cost. Every figure is None when the contract's tie / push settlement is not declared."""
    if not 0.0 < p_fair_decided < 1.0:
        raise ValueError("p_fair_decided must be in (0,1)")
    if contracts <= 0.0:
        raise ValueError("contracts must be positive")
    p_void = min(1.0, p_tie + p_push)
    if not _settles(tie_rule, p_void):
        return MakerLimitPlan(p_fair_decided, contracts, min_ev, None, None, None, None, None, None, None, None, None, None, tie_rule, p_tie, p_push)
    p_win = p_fair_decided * (1.0 - p_void)

    def priced(cents: int, taker: bool) -> Tuple[float, float, float]:
        px = cents / 100.0
        fee = kalshi_fee(px, contracts, taker_rate, taker_mult) if taker else kalshi_maker_fee(px, contracts, maker_rate, maker_mult)
        cost = px + fee / contracts
        return fee, cost, contract_cashflow_ev(p_win, cost, p_void, _tie_pay(tie_rule, cost))

    taker_max = next((c for c in range(99, 0, -1) if priced(c, True)[2] >= min_ev), None)
    bid = next((c for c in range(99, 0, -1) if priced(c, False)[2] >= min_ev), None)
    if bid is None:
        return MakerLimitPlan(p_fair_decided, contracts, min_ev, taker_max, None, None, None, None, None, None, None, None, None, tie_rule, p_tie, p_push)
    fee, cost, ev = priced(bid, False)
    t_fee, _t_cost, t_ev = priced(bid, True)
    trigger = _zero_ev_prob(cost, tie_rule, p_void)
    return MakerLimitPlan(p_fair_decided, contracts, min_ev, taker_max, bid, fee, cost, ev, t_fee, t_ev, t_fee - fee, trigger,
                          (implied_to_american(trigger) if trigger is not None else None), tie_rule, p_tie, p_push)


def inventory_lean_pts(current_exposure: float, exposure_cap: float, max_lean_pts: float = 0.03,
                       reduce_threshold: float = 0.70) -> Optional[Tuple[float, bool]]:
    """How far, in probability points, a resting bid leans down as money already at risk on the game fills its cap, and whether
    the game is in reducing mode (at or over `reduce_threshold` of the cap). The lean climbs to 60% of the maximum at the
    threshold, steepens past it, and never passes the maximum. None when the exposure or the cap is not a usable number."""
    if current_exposure < 0.0 or exposure_cap <= 0.0:
        return None
    util = min(1.5, current_exposure / exposure_cap)
    if util <= reduce_threshold:
        lean = max_lean_pts * (util / reduce_threshold) * 0.6
    else:
        lean = max_lean_pts * (0.6 + 0.4 * min(1.0, (util - reduce_threshold) / (1.0 - reduce_threshold)) * 1.5)
    return round(min(lean, max_lean_pts), 6), util >= reduce_threshold


def unwind_maker_ask_cents(p_fair_decided: float, inventory_lean: float = 0.0, reducing: bool = False, contracts: float = 100.0,
                           maker_mult: float = 0.0, maker_rate: float = MAKER_RATE, min_exit_edge_pts: float = 0.005) -> Optional[int]:
    """The lowest whole-cent resting ask (1..99) at which selling a held YES share nets at least fair value plus the exit edge,
    less the inventory lean, after the maker fee. The ask never goes under fair value, except in reducing mode, where it may
    give up half the lean. None when the inputs are not usable or no whole cent reaches the bound. A resting ask may not fill."""
    if not 0.0 < p_fair_decided < 1.0 or contracts <= 0.0 or inventory_lean < 0.0:
        return None
    floor = p_fair_decided - 0.5 * inventory_lean if reducing else p_fair_decided
    bound = max(p_fair_decided + min_exit_edge_pts - inventory_lean, floor)
    for c in range(1, 100):
        px = c / 100.0
        if px - kalshi_maker_fee(px, contracts, maker_rate, maker_mult) / contracts >= bound - 1e-9:
            return c
    return None


def sportsbook_after_tax_breakeven(decimal_odds: float, marginal_tax_rate: float, loss_deduction_cap: float = 0.90) -> Dict[str, float]:
    """Arithmetic only, general information and not tax or legal advice: the win probability at which a sportsbook bet breaks
    even after tax for a bettor who itemises, when winnings are taxed at `marginal_tax_rate` and only `loss_deduction_cap` of
    a loss is deductible (the 90% cap of 26 U.S.C. 165(d)). A win keeps (d - 1)(1 - t); a loss costs 1 - cap x t."""
    if decimal_odds <= 1.0:
        raise ValueError("decimal odds must exceed 1.0")
    if not 0.0 <= marginal_tax_rate < 1.0:
        raise ValueError("marginal_tax_rate must be in [0,1)")
    if not 0.0 <= loss_deduction_cap <= 1.0:
        raise ValueError("loss_deduction_cap must be in [0,1]")
    pre_tax_be = 1.0 / decimal_odds
    disallowed = 1.0 - loss_deduction_cap
    post_tax_be = (1.0 - loss_deduction_cap * marginal_tax_rate) / (decimal_odds * (1.0 - marginal_tax_rate) + disallowed * marginal_tax_rate)
    return {"pre_tax_be": pre_tax_be, "post_tax_be": post_tax_be, "required_pre_tax_ev": post_tax_be * decimal_odds - 1.0}
