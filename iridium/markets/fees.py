"""Published fee schedules of the two US prediction markets, as data: what was read, where, and on which day.

A schedule changes without notice, so every figure carries the day it was read and the screen shows it. An imported trade keeps
the fee its own file states; these schedules only price a trade that has not happened, or what a fill would have cost resting."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

SCHEDULES: Dict[str, Dict[str, Any]] = {
    "kalshi": {"name": "Kalshi", "read_on": "2026-12-15", "source": "https://kalshi.com/docs/kalshi-fee-schedule.pdf", "taker": 0.07,
               "maker_listed_series": 0.0175, "maker_other_series": 0.0, "combo_maker": 0.035},
    "polymarket_us": {"name": "Polymarket US", "read_on": "2026-12-15", "source": "https://docs.polymarket.us/fees",
                      # (30-day taker volume below, coefficient) for orders placed in the app or on the website
                      "taker_tiers": ((10_000.0, 0.11), (50_000.0, 0.10), (250_000.0, 0.09), (None, 0.0695)), "maker": 0.0,
                      "combo_maker": 0.03, "combo_curve": 0.06, "combo_extra": 0.60, "combo_extra_from": "2026-12-17T18:00:00+00:00"},
}


def polymarket_us_rate(volume_30d: Optional[float] = None) -> float:
    """The app taker coefficient for a 30-day taker volume. An unknown volume reads the first tier, the dearest one."""
    tiers = SCHEDULES["polymarket_us"]["taker_tiers"]
    return next(rate for below, rate in tiers if below is None or (volume_30d or 0.0) < below)


def polymarket_us_fee(price: float, contracts: float, rate: Optional[float] = None, combo: bool = False, maker: bool = False,
                      when: Optional[datetime] = None) -> float:
    """Fee in dollars for one fill. Straight taker: rate x C x p x (1 - p); a straight maker pays nothing.
    Combo taker: C x p x (rate x (1 - p) + 0.06 x (1 - p)^4), plus 0.60 x p^8 x C x p x (1 - p) from 17 December 2026, 1 PM ET."""
    if not 0.0 < price < 1.0 or contracts <= 0.0:
        raise ValueError("price must be in (0,1) and contracts positive")
    s, q = SCHEDULES["polymarket_us"], 1.0 - price
    if maker:
        return round((s["combo_maker"] if combo else s["maker"]) * contracts * price * q, 5)
    rate = polymarket_us_rate() if rate is None else rate
    fee = rate * contracts * price * q
    if combo:
        fee += s["combo_curve"] * contracts * price * q ** 4
        if (when or datetime.now(timezone.utc)) >= datetime.fromisoformat(s["combo_extra_from"]):
            fee += s["combo_extra"] * price ** 8 * contracts * price * q
    return round(fee, 5)
