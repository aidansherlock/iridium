"""
Line shopping: for one outcome, who has the best price, and how far is the
market from Pinnacle?

Vocabulary
----------
best price     : the highest decimal odds for the outcome across all books.
hold           : a book's margin on a market (sum of implied - 1).
market width   : the gap (in probability points) between the best and worst
                 price for the same outcome. Narrow = the market agrees.
soft-book lag  : a book still posting a price that Pinnacle has already moved
                 away from. That gap is the classic +EV opportunity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .odds import decimal_to_implied, fmt_american


@dataclass
class BookPrice:
    book: str
    decimal_odds: float
    point: Optional[float] = None
    is_sharp: bool = False

    @property
    def implied(self) -> float:
        return decimal_to_implied(self.decimal_odds)

    @property
    def american(self) -> str:
        return fmt_american(self.decimal_odds)


@dataclass
class LineShopResult:
    outcome: str
    prices: List[BookPrice]                    # sorted best -> worst
    best: BookPrice
    worst: BookPrice
    width_pts: float                           # implied prob gap best vs worst
    pinnacle: Optional[BookPrice] = None
    fair_prob: Optional[float] = None          # devigged Pinnacle probability
    edge_vs_fair_at_best: Optional[float] = None   # fair_prob - implied(best)
    lagging_books: List[str] = field(default_factory=list)  # books priced better than Pinnacle fair


def shop(outcome: str, prices: List[BookPrice], fair_prob: Optional[float] = None, pinnacle_key: str = "pinnacle") -> LineShopResult:
    if not prices:
        raise ValueError("no prices to shop")
    ordered = sorted(prices, key=lambda b: b.decimal_odds, reverse=True)
    best, worst = ordered[0], ordered[-1]
    width = worst.implied - best.implied
    pin = next((b for b in ordered if b.book == pinnacle_key), None)
    edge = None
    lag: List[str] = []
    if fair_prob is not None:
        edge = fair_prob - best.implied
        lag = [b.book for b in ordered if b.book != pinnacle_key and b.implied < fair_prob]
    return LineShopResult(outcome, ordered, best, worst, width, pin, fair_prob, edge, lag)


def book_hold(implied_probs: List[float]) -> float:
    return sum(implied_probs) - 1.0


def consensus_implied(prices: List[BookPrice], exclude: Optional[List[str]] = None) -> Optional[float]:
    """Average implied probability across (non-excluded) books for one outcome."""
    ex = set(exclude or [])
    vals = [p.implied for p in prices if p.book not in ex]
    if not vals:
        return None
    return sum(vals) / len(vals)


def summarize(results: Dict[str, LineShopResult]) -> str:
    lines = []
    for name, r in results.items():
        edge = f" edge {100*r.edge_vs_fair_at_best:+.2f}pts" if r.edge_vs_fair_at_best is not None else ""
        lines.append(f"{name}: best {r.best.american} @ {r.best.book}{edge}; width {100*r.width_pts:.1f}pts")
    return "\n".join(lines)
