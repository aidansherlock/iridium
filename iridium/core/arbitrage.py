"""
Arbitrage and middles, evaluated the way they settle.

An arbitrage exists when every outcome of a market can be bought at different venues and the net
payoff is positive in EVERY settlement state after fees, at a size the venues will actually fill.

    Home 2.10 at Book A (47.6%)   +   Away 2.05 at Book B (48.8%)   = 96.4%
    -> 3.6% locked in if stakes are split in proportion, and if a tie cannot happen or refunds both.

States are explicit: each outcome winning, plus a tie / push state when the market can end level.
A leg that LOSES on a tie (a YES share on a game that can tie) makes the set non-exhaustive: that is
a potential arbitrage for research, not a locked profit. Two 49-cent shares with fees on top are
not an arbitrage either: the all-in cost decides, never the displayed price.

A "middle" is the spread/total cousin: Over 44.5 at one book and Under 46.5 at another. If the game
lands on 45 or 46 both bets win; otherwise one wins and one loses (a small loss from the vig).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .odds import decimal_to_implied


@dataclass
class Leg:
    outcome: str
    book: str
    decimal_odds: float                  # payout per 1 unit of ALL-IN cost (fees included for venue contracts)
    point: Optional[float] = None
    size_cash: Optional[float] = None    # most cash this venue will take at this price (None = not published)
    tie_rule: str = "push"               # push | loss | win | half | na  (what this leg does if the game ends level)
    verified: bool = True                # a fresh, executable price (False = indicative or stale)


@dataclass
class ArbResult:
    is_arb: bool
    total_implied: float           # sum of implied probabilities (< 1 means arb before settlement states)
    profit_pct: float              # worst-state profit per 1 unit total stake (negative = a losing state exists)
    legs: List[Leg] = field(default_factory=list)
    stakes: Dict[str, float] = field(default_factory=dict)  # outcome -> stake per 1 unit
    state_profit: Dict[str, float] = field(default_factory=dict)
    max_total_stake: Optional[float] = None                 # limited by the smallest leg capacity (None = unlimited / unknown)
    status: str = "none"           # arb | potential | none
    notes: List[str] = field(default_factory=list)

    def describe(self) -> str:
        if self.status == "none":
            return f"No arb: prices add to {100*self.total_implied:.2f}% (need < 100%)."
        parts = ", ".join(f"{l.outcome} @ {l.decimal_odds:.3f} ({l.book}) stake {100*self.stakes[l.outcome]:.1f}%" for l in self.legs)
        head = "ARB" if self.status == "arb" else "POTENTIAL ARB"
        cap = f", up to {self.max_total_stake:.0f} total" if self.max_total_stake else ""
        return f"{head} {100*self.profit_pct:+.2f}% worst state: {parts}{cap}"


def find_arbitrage(best_legs: Sequence[Leg], min_profit: float = 0.0, tie_possible: bool = False) -> ArbResult:
    """best_legs: one leg per outcome. 2-way (ML, spread, total) or 3-way (soccer 1X2).
    tie_possible: the game can end level with the legs' outcomes undecided (NFL moneyline, integer lines)."""
    legs = list(best_legs)
    if len(legs) < 2:
        return ArbResult(False, 1.0, 0.0, legs, status="none")
    implied = [decimal_to_implied(l.decimal_odds) if l.decimal_odds > 0 else 1.0 for l in legs]
    total = sum(implied)
    if total >= 1.0 - 1e-12:
        return ArbResult(False, total, 1.0 / total - 1.0 if total > 0 else -1.0, legs, status="none")
    stakes = {l.outcome: imp / total for l, imp in zip(legs, implied)}
    profit: Dict[str, float] = {}
    for w in legs:                                            # state: `w` wins
        profit[w.outcome] = stakes[w.outcome] * w.decimal_odds - 1.0
    notes: List[str] = []
    if tie_possible:
        pay = 0.0
        for l in legs:
            s = stakes[l.outcome]
            pay += {"push": s, "na": s, "win": s * l.decimal_odds, "half": 0.5 * s * l.decimal_odds, "loss": 0.0}.get(l.tie_rule, 0.0)
        profit["tie"] = pay - 1.0
        if any(l.tie_rule in ("loss", "half") for l in legs):
            notes.append("a leg loses (or halves) on a tie: the legs do not cover every settlement state")
    decided_worst = min(v for k, v in profit.items() if k != "tie")
    losing_state = any(v < -1e-12 for v in profit.values())          # a tie that refunds (0) is neutral; a tie that loses is not
    worst = min(profit.values())
    caps = [l.size_cash / stakes[l.outcome] for l in legs if l.size_cash is not None and stakes[l.outcome] > 0]
    max_total = min(caps) if caps else None
    verified = all(l.verified for l in legs)
    if not verified:
        notes.append("one or more legs are indicative or stale, not executable offers")
    status = "arb" if (decided_worst >= min_profit and not losing_state and verified) else ("potential" if decided_worst >= min_profit else "none")
    return ArbResult(status == "arb", total, worst if losing_state else decided_worst, legs, stakes, profit, max_total, status, notes)


@dataclass
class MiddleResult:
    is_middle: bool
    over_point: float
    under_point: float
    window: List[float]        # the outcomes that win both
    worst_case_loss: float     # loss per 1 unit if the middle misses
    description: str


def find_middle(over: Leg, under: Leg) -> MiddleResult:
    """Over at a LOWER number than the Under at another book => a middle window exists."""
    if over.point is None or under.point is None:
        return MiddleResult(False, 0, 0, [], 0.0, "no points")
    if over.point >= under.point:
        return MiddleResult(False, over.point, under.point, [], 0.0, "no window")
    lo = float(over.point)
    hi = float(under.point)
    start = math.floor(lo) + 1
    window = [float(x) for x in range(start, math.ceil(hi)) if lo < x < hi]
    p_over = decimal_to_implied(over.decimal_odds)
    p_under = decimal_to_implied(under.decimal_odds)
    worst = (p_over + p_under) - 1.0
    return MiddleResult(True, lo, hi, window, worst, f"Over {lo} ({over.book}) / Under {hi} ({under.book}): both win on {window}")


MIDDLE_NOTE = "Requires simultaneous fills on both venues; a partial fill leaves directional exposure. Stake limits and a moved line can undo it."
_PUSH_OK = ("push", "na")


def evaluate_middle(over_decimal: float, over_point: float, under_decimal: float, under_point: float, period_a: str = "full_game", period_b: str = "full_game",
                    tie_rule_a: Optional[str] = None, tie_rule_b: Optional[str] = None, zone_prob_fair: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """An Over at a lower total and an Under at a higher one, per 1 unit of total outlay, split so that either leg paying alone
    returns the same amount R = d1 x d2 / (d1 + d2). Outside the window the result is R - 1; inside it both legs pay, 2R - 1.
    The break-even chance of landing inside is (1 - R) / R, and 0 when R is 1 or more.

    None when the two legs cannot be compared: different periods, no whole total strictly between the lines (223.5 and 224 overlap
    only on a refund, which is not a window), a price of 1.0 or less, or a whole-number line whose leg does not refund on that exact total (a rule that is not given is not assumed)."""
    d1, d2, lo, hi = float(over_decimal), float(under_decimal), float(over_point), float(under_point)
    window = [float(x) for x in range(math.floor(lo) + 1, math.ceil(hi))]
    if period_a != period_b or not window or d1 <= 1.0 or d2 <= 1.0:
        return None
    lo_whole, hi_whole = lo == math.floor(lo), hi == math.floor(hi)
    if (lo_whole and tie_rule_a not in _PUSH_OK) or (hi_whole and tie_rule_b not in _PUSH_OK):
        return None
    s1, s2, r = d2 / (d1 + d2), d1 / (d1 + d2), d1 * d2 / (d1 + d2)
    outside, inside = r - 1.0, 2.0 * r - 1.0
    ev = None if zone_prob_fair is None else zone_prob_fair * inside + (1.0 - zone_prob_fair) * outside   # ponytail: the exact-line push states are not weighted; add them with a score distribution
    return {"stake_over": s1, "stake_under": s2, "outside_net": outside, "middle_net": inside, "breakeven_zone_prob": (0.0 if r >= 1.0 else (1.0 - r) / r),
            "window": window,
            "push_low_net": (s1 + r - 1.0 if lo_whole else None), "push_high_net": (s2 + r - 1.0 if hi_whole else None),      # one leg refunded, the other pays
            "zone_prob_fair": zone_prob_fair, "middle_ev": ev, "note": MIDDLE_NOTE}
