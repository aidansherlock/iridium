"""
Odds conversions.

Three ways to say the same thing:
  * American  (-150 / +130): how much you risk to win 100, or win from 100.
  * Decimal   (1.667 / 2.30): total return per 1 unit staked (stake included).
  * Implied probability (0.60 / 0.435): the chance the price *implies*, before
    the bookmaker's margin ("vig") is removed.

All internal math in Iridium uses DECIMAL odds and PROBABILITIES (0..1).
Prediction-market contracts (Kalshi / Polymarket) are quoted as a price in
dollars for a $1 payout, which is simply an implied probability.
"""
from __future__ import annotations


def american_to_decimal(american: float) -> float:
    """-150 -> 1.6667, +130 -> 2.30."""
    a = float(american)
    if a == 0:
        raise ValueError("American odds cannot be 0")
    if a > 0:
        return 1.0 + a / 100.0
    return 1.0 + 100.0 / abs(a)


def decimal_to_american(decimal: float) -> int:
    """1.6667 -> -150, 2.30 -> +130."""
    d = float(decimal)
    if d <= 1.0:
        raise ValueError("Decimal odds must be > 1.0")
    if d >= 2.0:
        return int(round((d - 1.0) * 100.0))
    return int(round(-100.0 / (d - 1.0)))


def decimal_to_implied(decimal: float) -> float:
    """Implied probability *including* the book's margin. 2.0 -> 0.50."""
    d = float(decimal)
    if d <= 1.0:
        raise ValueError("Decimal odds must be > 1.0")
    return 1.0 / d


def implied_to_decimal(prob: float) -> float:
    """0.50 -> 2.0. The 'fair' decimal price for a probability."""
    p = float(prob)
    if not 0.0 < p < 1.0:
        raise ValueError("Probability must be strictly between 0 and 1")
    return 1.0 / p


def implied_to_american(prob: float) -> int:
    """0.60 -> -150."""
    return decimal_to_american(implied_to_decimal(prob))


def american_to_implied(american: float) -> float:
    return decimal_to_implied(american_to_decimal(american))


def contract_price_to_decimal(price: float) -> float:
    """A Kalshi/Polymarket YES contract at $0.58 pays $1.00 -> decimal 1/0.58."""
    return implied_to_decimal(price)


def fmt_american(decimal: float) -> str:
    a = decimal_to_american(decimal)
    return f"+{a}" if a > 0 else str(a)


def fmt_pct(prob: float, digits: int = 1) -> str:
    return f"{100.0 * prob:.{digits}f}%"


def cents_to_prob(cents: float) -> float:
    """Kalshi legacy price fields are in cents (0..100)."""
    return float(cents) / 100.0
