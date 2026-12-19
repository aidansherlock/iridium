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


# ---- Kalshi maker fee, the limit plan and the cancel trigger (worked by hand) ---------------------------------------
def test_kalshi_maker_fee():
    assert ev.kalshi_maker_fee(0.50, 100.0, multiplier=0.0) == 0.00    # most series charge a resting order nothing
    assert ev.kalshi_maker_fee(0.50, 100.0) == 0.00                    # and that is the default
    assert ev.kalshi_maker_fee(0.50, 100.0, multiplier=1.0) == A(0.44, abs=1e-9)   # 0.0175 x 100 x 0.25 = 0.4375, up to 0.44
    assert ev.kalshi_maker_fee(0.58, 100.0, multiplier=1.0) == A(0.43, abs=1e-9)   # 0.0175 x 100 x 0.2436 = 0.4263, up to 0.43
    assert ev.kalshi_maker_fee(0.50, 100.0, multiplier=0.5) == A(0.22, abs=1e-9)   # 0.21875, up to 0.22
    for price, contracts in ((0.0, 1.0), (1.0, 1.0), (0.5, 0.0), (0.5, -3.0)):
        with pytest.raises(ValueError):
            ev.kalshi_maker_fee(price, contracts, multiplier=1.0)


def test_taker_at_59c_loses_what_a_resting_bid_keeps():
    assert ev.kalshi_fee(0.59, 100.0) == A(1.70, abs=1e-9)             # 0.07 x 100 x 0.59 x 0.41 = 1.6933, up to 1.70
    assert ev.contract_ev(0.60, 0.59, 1.70 / 100.0).ev_per_unit == A(-0.011532, abs=1e-6)   # (0.60 - 0.607) / 0.607


@pytest.mark.parametrize("fee, role", [
    (None, "unknown"),     # no fee recorded: unknown, never zero
    (-0.10, "unknown"),
    (0.0, "maker_zero"),
    (1.75, "taker"),       # 100 at 50c: the taker fee exactly
    (0.88, "taker"),       # the half-multiplier taker fee
    (1.40, "taker"),       # near nothing published, but at least three quarters of the taker fee
    (0.44, "maker_fee"),   # the maker fee at multiplier 1
    (0.22, "maker_fee"),   # and at multiplier one half
    (1.00, "unknown"),     # between the schedules: not guessed
])
def test_classify_fill_fee_at_100_contracts(fee, role):
    assert ev.classify_kalshi_fill_fee(0.50, 100.0, fee) == role


def test_classify_fill_fee_never_guesses():
    assert ev.classify_kalshi_fill_fee(0.50, 1.0, 0.02) == "taker"     # one contract: 2c is the taker fee, 1c would be the maker fee
    assert ev.classify_kalshi_fill_fee(0.50, 1.0, 0.01) == "unknown"   # 1c is both the maker fee and the half-rate taker fee
    assert ev.classify_kalshi_fill_fee(0.0, 100.0, 1.75) == "unknown"
    assert ev.classify_kalshi_fill_fee(1.2, 100.0, 1.75) == "unknown"
    assert ev.classify_kalshi_fill_fee(0.50, 0.0, 1.75) == "unknown"


def test_maker_limit_plan_zero_fee_series():
    p = ev.maker_limit_plan(0.60, contracts=100.0, min_ev=0.015, maker_mult=0.0)
    assert p.target_maker_bid_cents == 59                              # 60c is 0% EV; 59c is 0.60 / 0.59 - 1 = +1.69%
    assert p.maker_fee_total == 0.00 and p.maker_all_in_cost == A(0.5900)
    assert p.maker_ev == A(0.016949, abs=1e-6)
    assert p.taker_fee_at_same_price == A(1.70, abs=1e-9) and p.fee_saved_total == A(1.70, abs=1e-9)
    assert p.taker_ev_at_same_price == A(-0.011532, abs=1e-6)
    assert p.taker_max_ask_cents == 57                                 # 58c + 1.71 fee = 0.5971 is +0.49%; 57c + 1.72 = 0.5872 is +2.18%
    assert p.cancel_trigger_prob == A(0.5900) and p.cancel_trigger_american == -144   # 1 / 0.59 = 1.6949 -> -100 / 0.6949
    assert (p.p_fair_decided, p.contracts, p.min_ev, p.p_tie, p.p_push, p.tie_rule) == (0.60, 100.0, 0.015, 0.0, 0.0, None)


def test_maker_limit_plan_fee_tier_series():
    p = ev.maker_limit_plan(0.60, contracts=100.0, min_ev=0.015, maker_mult=1.0)
    assert p.target_maker_bid_cents == 58                              # 59c + 0.43 fee = 0.5943 is only +0.96%
    assert p.maker_fee_total == A(0.43, abs=1e-9) and p.maker_all_in_cost == A(0.5843)
    assert p.maker_ev == A(0.026870, abs=1e-6)                         # 0.60 / 0.5843 - 1
    assert p.fee_saved_total == A(1.71 - 0.43, abs=1e-9)               # the taker fee at 58c is 1.7052, up to 1.71
    assert p.cancel_trigger_prob == A(0.5843) and p.cancel_trigger_american == -141


def test_maker_limit_plan_with_no_cent_that_clears_the_bar():
    p = ev.maker_limit_plan(0.011, contracts=100.0, min_ev=0.15)        # 1c would be +10%: under the bar asked for
    assert p.target_maker_bid_cents is None and p.maker_ev is None and p.cancel_trigger_prob is None and p.fee_saved_total is None
    for bad in (0.0, 1.0):
        with pytest.raises(ValueError):
            ev.maker_limit_plan(bad)
    with pytest.raises(ValueError):
        ev.maker_limit_plan(0.6, contracts=0.0)


@pytest.mark.parametrize("rule, ev_at_58, trigger", [
    ("loss", -0.017241, 0.610526),     # (0.57 - 0.58) / 0.58;            0.58 / 0.95
    ("split", 0.025862, 0.584211),     # (0.57 + 0.025 - 0.58) / 0.58;    (0.58 - 0.025) / 0.95
    ("50-50", 0.025862, 0.584211),
    ("refund", 0.032759, 0.580000),    # (0.57 + 0.05 x 0.58 - 0.58) / 0.58;  the cost itself
    ("push", 0.032759, 0.580000),
])
def test_tie_rule_moves_the_ev_and_the_cancel_trigger(rule, ev_at_58, trigger):
    """P(win | decided) 0.60, a 5% tie, a resting bid of 58c on a series with no maker fee (all-in cost 0.58)."""
    pay = {"loss": 0.0, "split": 0.5, "50-50": 0.5}.get(rule, 0.58)
    assert ev.contract_cashflow_ev(0.60 * 0.95, 0.58, 0.05, pay) == A(ev_at_58, abs=1e-6)
    assert ev.cancel_trigger_for_bid(58, 100.0, tie_rule=rule, p_tie=0.05) == A(trigger, abs=1e-6)


def test_unknown_tie_rule_gives_no_plan_and_no_trigger():
    p = ev.maker_limit_plan(0.60, contracts=100.0, p_tie=0.05, tie_rule=None)
    assert (p.taker_max_ask_cents, p.target_maker_bid_cents, p.maker_fee_total, p.maker_all_in_cost, p.maker_ev) == (None,) * 5
    assert (p.taker_fee_at_same_price, p.taker_ev_at_same_price, p.fee_saved_total, p.cancel_trigger_prob, p.cancel_trigger_american) == (None,) * 5
    assert p.p_tie == 0.05                                             # the inputs are kept; only the answers are withheld
    assert ev.maker_limit_plan(0.60, p_push=0.07, tie_rule="coin toss").target_maker_bid_cents is None   # a rule nobody declared
    assert ev.cancel_trigger_for_bid(58, 100.0, tie_rule=None, p_tie=0.05) is None
    assert ev.cancel_trigger_for_bid(58, 100.0, tie_rule=None) == A(0.58)   # no tie is possible: the rule does not matter
    assert ev.cancel_trigger_for_bid(99, 100.0, tie_rule="loss", p_tie=0.05) is None    # 0.99 / 0.95 is above 1: no such price
    with pytest.raises(ValueError):
        ev.cancel_trigger_for_bid(100, 100.0)


def test_maker_plan_carries_the_tie_into_the_bid():
    p = ev.maker_limit_plan(0.60, contracts=100.0, min_ev=0.015, p_tie=0.05, tie_rule="loss")
    assert p.target_maker_bid_cents == 56                              # 0.57 / 0.57 is 0%; 0.57 / 0.56 - 1 = +1.79%
    assert p.cancel_trigger_prob == A(0.56 / 0.95, abs=1e-9)


# ---- the 90% loss-deduction cap, as arithmetic only (general information, not tax advice) --------------------------
def test_sportsbook_after_tax_breakeven():
    r = ev.sportsbook_after_tax_breakeven(1.9090909091, 0.24, 0.90)    # -110 at a 24% marginal rate
    assert r["pre_tax_be"] == A(0.5238, abs=1e-4)                      # 110 / 210
    assert r["post_tax_be"] == A(0.5316, abs=1e-4)                     # 0.784 / (1.90909 x 0.76 + 0.024)
    assert r["required_pre_tax_ev"] == A(0.0148, abs=1e-4)
    r = ev.sportsbook_after_tax_breakeven(1.9090909091, 0.32, 0.90)
    assert r["post_tax_be"] == A(0.5353, abs=1e-4) and r["required_pre_tax_ev"] == A(0.0219, abs=1e-4)   # 0.712 / 1.330182
    assert ev.sportsbook_after_tax_breakeven(2.0, 0.0)["post_tax_be"] == A(0.5)    # no tax, no change
    for args in ((1.0, 0.24), (2.0, 1.0), (2.0, -0.1), (2.0, 0.24, 1.5)):
        with pytest.raises(ValueError):
            ev.sportsbook_after_tax_breakeven(*args)


# ---- inventory lean and the unwind ask (maker desk) ----------------------------------------------------------------
def test_inventory_lean_by_hand():
    assert ev.inventory_lean_pts(0.0, 50.0) == (0.0, False)
    assert ev.inventory_lean_pts(25.0, 50.0) == (A(0.03 * (0.5 / 0.7) * 0.6, abs=1e-6), False)     # half used: 1.29 points
    assert ev.inventory_lean_pts(40.0, 50.0) == (A(0.024), True)             # 80% used: 0.03 x (0.6 + 0.4 x (1/3) x 1.5)
    assert ev.inventory_lean_pts(50.0, 50.0) == (A(0.03), True)              # the formula gives 0.036; the lean never passes its maximum
    assert ev.inventory_lean_pts(-1.0, 50.0) is None and ev.inventory_lean_pts(10.0, 0.0) is None


def test_unwind_ask_by_hand():
    assert ev.unwind_maker_ask_cents(0.55) == 56                             # flat: fair 55c plus the 0.5 point exit edge, next whole cent
    assert ev.unwind_maker_ask_cents(0.55, 0.024, True) == 54                # reducing: floor is fair less half the lean, 53.8c
    assert ev.unwind_maker_ask_cents(0.55, 0.012, False) == 55               # not reducing: never under fair
    assert ev.unwind_maker_ask_cents(0.999) is None                          # no whole cent reaches it
    assert ev.unwind_maker_ask_cents(1.2) is None
