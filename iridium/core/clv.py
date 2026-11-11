"""
Closing Line Value (CLV).

The closing line is the last price Pinnacle posts before the game starts. It
is the most accurate forecast that exists, because by then all the sharp money
has spoken. If you consistently bet at better prices than the close, you are
beating the market: and you will make money over time even if you have run
cold lately. It is the single best early indicator that a betting process
works, which is why Iridium grades every signal by CLV, not just by wins.

    CLV (probability points) = fair_close_prob - implied_prob_of_your_price
    CLV (%)                  = your_decimal / fair_close_decimal - 1
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from .odds import decimal_to_implied


@dataclass
class CLVRecord:
    bet_decimal: float
    close_fair_prob: float          # devigged Pinnacle closing probability for our side

    @property
    def bet_implied(self) -> float:
        return decimal_to_implied(self.bet_decimal)

    @property
    def clv_points(self) -> float:
        return self.close_fair_prob - self.bet_implied

    @property
    def clv_pct(self) -> float:
        return self.bet_decimal * self.close_fair_prob - 1.0

    @property
    def beat_close(self) -> bool:
        return self.clv_points > 0


@dataclass
class CLVSummary:
    n: int
    avg_points: float
    avg_pct: float
    beat_rate: float

    def describe(self) -> str:
        if self.n == 0:
            return "No graded bets yet."
        return (f"{self.n} bets · avg CLV {100*self.avg_points:+.2f} pts ({100*self.avg_pct:+.2f}%) · "
                f"beat the close {100*self.beat_rate:.0f}% of the time")


def summarize(records: Iterable[CLVRecord]) -> CLVSummary:
    recs: List[CLVRecord] = list(records)
    if not recs:
        return CLVSummary(0, 0.0, 0.0, 0.0)
    n = len(recs)
    return CLVSummary(
        n,
        sum(r.clv_points for r in recs) / n,
        sum(r.clv_pct for r in recs) / n,
        sum(1 for r in recs if r.beat_close) / n,
    )
