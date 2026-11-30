"""Every money function pinned to an answer worked out by hand, not by calling the function again.
Audit finding 4 (docs/audit/PHASE0-2026-11-30.md). If one of these fails, the app is pricing wrongly."""
import math

import pytest

from iridium.core import clv, devig, ev, kelly, odds

A = pytest.approx


# ---- odds conversions ----------------------------------------------------------------------------------------------
def test_american_and_decimal():
    assert odds.american_to_decimal(-110) == A(1 + 100 / 110)          # risk 110 to win 100
    assert odds.american_to_decimal(150) == A(2.5)
    assert odds.american_to_decimal(-200) == A(1.5)
    assert odds.american_to_decimal(100) == A(2.0)
    assert odds.decimal_to_american(2.5) == 150
    assert odds.decimal_to_american(1.5) == -200
    assert odds.decimal_to_american(2.0) == 100


def test_implied_probability():
    assert odds.decimal_to_implied(1.25) == A(0.8)
    assert odds.decimal_to_implied(2.0) == A(0.5)
    assert odds.implied_to_decimal(0.25) == A(4.0)
    assert odds.american_to_implied(-110) == A(110 / 210)              # 52.38%
    assert odds.contract_price_to_decimal(0.40) == A(2.5)              # a 40c share pays $1
    assert odds.cents_to_prob(40) == A(0.40)
    assert ev.breakeven_prob(2.0) == A(0.5)


# ---- removing the bookmaker's margin -------------------------------------------------------------------------------
def test_multiplicative_devig():
    assert devig.multiplicative([0.6, 0.5]) == A([6 / 11, 5 / 11])     # each price divided by the 1.10 total
    assert devig.multiplicative([1 / 1.80, 1 / 2.10]) == A([0.538462, 0.461538], abs=1e-6)
    assert devig.multiplicative([110 / 210, 110 / 210]) == A([0.5, 0.5])   # -110 both sides is a coin flip


def test_additive_devig():
    assert devig.additive([0.6, 0.5]) == A([0.55, 0.45])               # the 0.10 margin taken off evenly
    assert devig.additive([1 / 1.80, 1 / 2.10]) == A([0.539683, 0.460317], abs=1e-6)


def test_power_devig_uses_one_exponent_and_sums_to_one():
    q = [0.6, 0.5]
    p = devig.power(q)
    assert sum(p) == A(1.0, abs=1e-9)
    assert math.log(p[0]) / math.log(q[0]) == A(math.log(p[1]) / math.log(q[1]), rel=1e-6)   # p = q ** k, same k
    assert p[0] > 6 / 11                                               # leans to the favourite more than multiplicative


def test_shin_devig():
    assert devig.shin([0.6, 0.5]) == A([0.55, 0.45], abs=1e-6)         # with two outcomes Shin equals additive
    three = devig.shin([0.5, 0.3, 0.3])
    assert sum(three) == A(1.0, abs=1e-9)
    assert three[1] == A(three[2])                                     # equal prices, equal chances
    assert three[0] > 0.5 / 1.1                                        # the favourite gets more than multiplicative gives


def test_devig_default_and_margin():
    assert devig.overround([0.6, 0.5]) == A(0.10)
    assert devig.devig([0.6, 0.5], "multiplicative") == A([6 / 11, 5 / 11])
    assert devig.devig_decimal([1.80, 2.10], "additive") == A([0.539683, 0.460317], abs=1e-6)
    with pytest.raises(ValueError):
        devig.multiplicative([0.6, 0.0])


# ---- venue fees ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("price, contracts, fee", [
    (0.50, 1, 0.02),       # 0.07 x 0.50 x 0.50 = 1.75c, rounded UP to the cent
    (0.50, 100, 1.75),     # 0.07 x 100 x 0.25
    (0.30, 37, 0.55),      # 0.07 x 37 x 0.21 = 0.5439, up to 0.55
    (0.25, 100, 1.32),     # 0.07 x 100 x 0.1875 = 1.3125, up to 1.32
    (0.10, 100, 0.63),     # 0.07 x 100 x 0.09 = 0.63 exactly: no extra cent
    (0.01, 1, 0.01),       # a fraction of a cent still costs a cent
    (0.99, 10, 0.01),      # 0.07 x 10 x 0.0099 = 0.00693
])
def test_kalshi_fee_table(price, contracts, fee):
    assert ev.kalshi_fee(price, contracts) == A(fee, abs=1e-9)


def test_kalshi_fee_is_charged_once_per_order_not_per_contract():
    assert ev.kalshi_fee(0.50, 100) == A(1.75, abs=1e-9)               # not 100 x 0.02 = 2.00
    assert ev.kalshi_fee(0.50, 100, rate=0.035) == A(0.88, abs=1e-9)   # half rate: 0.875, up to 0.88


def test_polymarket_fee_and_unknown_rate():
    assert ev.polymarket_fee(0.40, 100, 0.02) == A(0.48)               # 100 x 0.40 x 0.60 x 0.02
    assert ev.polymarket_fee(0.40, 100, 0.0) == 0.0                    # a published zero is zero
    assert ev.polymarket_fee(0.40, 100, None) is None                  # unknown is never zero


# ---- expected value ------------------------------------------------------------------------------------------------
def test_expected_value_sportsbook():
    r = ev.expected_value(0.55, 2.0)
    assert r.ev_per_unit == A(0.10)                                    # 0.55 x 1 - 0.45
    assert r.edge == A(0.05) and r.p_implied == A(0.5) and r.fair_decimal == A(1 / 0.55)
    assert ev.expected_value(0.50, 1 + 100 / 110).ev_per_unit == A(-1 / 22)   # a coin flip at -110 loses 4.55%
    assert ev.expected_value_triple(0.5, 0.4, 2.0) == A(0.1)           # 10% of the time the stake comes back


def test_contract_ev_includes_the_fee():
    r = ev.contract_ev(0.60, 0.50, 0.02)                               # 52c all-in for a 60% chance of $1
    assert r.p_implied == A(0.52) and r.edge == A(0.08)
    assert r.ev_per_unit == A(0.60 / 0.52 - 1)                         # +15.38% per dollar of cost
    assert ev.contract_ev(0.50, 0.50, 0.02).ev_per_unit < 0            # a fair price is a losing trade after the fee
    assert ev.contract_cashflow_ev(0.40, 0.50, p_tie=0.2, tie_payout=0.5) == A(0.0)   # 0.40 + 0.2 x 0.5 = the 50c cost


# ---- stake sizing --------------------------------------------------------------------------------------------------
def test_kelly_fraction():
    assert kelly.kelly_fraction(0.55, 2.0) == A(0.10)                  # (1 x 0.55 - 0.45) / 1
    assert kelly.kelly_fraction(0.60, 2.5) == A(1 / 3)                 # (1.5 x 0.6 - 0.4) / 1.5
    assert kelly.kelly_fraction(0.50, 2.0) == A(0.0)
    assert kelly.kelly_fraction(0.40, 2.0) == A(-0.20)                 # negative: no bet
    assert kelly.kelly_fraction_contract(0.60, 0.50) == A(0.20)        # (p - c) / (1 - c)


def test_quarter_kelly_plan_and_cap():
    p = kelly.plan(0.55, 2.0, 1000.0)                                  # full 10%, quarter 2.5%, under the 3% cap
    assert (p.full_kelly, p.recommended, p.stake, p.capped) == (A(0.10), A(0.025), A(25.0), False)
    p = kelly.plan(0.60, 2.5, 1000.0)                                  # full 33.3%, quarter 8.3%, capped at 3%
    assert (p.recommended, p.stake, p.capped) == (A(0.03), A(30.0), True)
    p = kelly.plan(0.40, 2.0, 1000.0)                                  # no edge, no stake
    assert (p.recommended, p.stake) == (0.0, 0.0)


# ---- closing line value --------------------------------------------------------------------------------------------
def test_clv_points_percent_and_summary():
    good, bad = clv.CLVRecord(2.10, 0.50), clv.CLVRecord(1.80, 0.52)
    assert good.clv_points == A(0.5 - 1 / 2.10) and good.clv_pct == A(0.05) and good.beat_close
    assert bad.clv_points == A(0.52 - 1 / 1.80) and bad.clv_pct == A(-0.064) and not bad.beat_close
    s = clv.summarize([good, bad])
    assert (s.n, s.beat_rate) == (2, 0.5)
    assert s.avg_points == A(-0.005873, abs=1e-6) and s.avg_pct == A(-0.007)
    assert clv.summarize([]).n == 0
