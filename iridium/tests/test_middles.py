"""Overlapping totals (iridium/core/arbitrage.evaluate_middle, iridium/engine/middles.py) pinned to answers worked out by hand."""
import pytest

from iridium.core.arbitrage import evaluate_middle
from iridium.engine import middles

A = pytest.approx
D = 1 + 100 / 105          # -105 as a decimal price: 1.952381


def test_over_48_5_and_under_51_5_at_minus_105_by_hand():
    # equal prices, so half the outlay on each leg. Outside the window one leg pays 0.5 x 1.952381 = 0.976190: a cost of 0.023810.
    # Inside it both pay: 1.952381 - 1 = 0.952381. Break-even chance of landing inside: 0.023810 / (0.952381 + 0.023810) = 0.024390.
    m = evaluate_middle(D, 48.5, D, 51.5)
    assert m["stake_over"] == A(0.5) and m["stake_under"] == A(0.5) and m["outside_net"] == A(-0.023810, abs=1e-6)
    assert m["middle_net"] == A(0.952381, abs=1e-6) and m["breakeven_zone_prob"] == A(0.024390, abs=1e-6)
    assert m["window"] == [49.0, 50.0, 51.0] and m["push_low_net"] is None and m["push_high_net"] is None
    assert m["zone_prob_fair"] is None and m["middle_ev"] is None                      # no reference for the window: unknown, not zero
    assert "partial fill" in m["note"]


def test_unequal_prices_split_the_outlay_so_either_outside_result_pays_the_same():
    # 2.00 and 1.80: stakes 1.8 / 3.8 and 2.0 / 3.8; either leg alone returns 3.6 / 3.8 = 0.947368
    m = evaluate_middle(2.00, 44.5, 1.80, 46.5)
    assert m["stake_over"] == A(1.8 / 3.8) and m["stake_under"] == A(2.0 / 3.8)
    assert m["stake_over"] * 2.00 == A(0.947368, abs=1e-6) and m["stake_under"] * 1.80 == A(0.947368, abs=1e-6)
    assert m["outside_net"] == A(-0.052632, abs=1e-6) and m["breakeven_zone_prob"] == A(0.052632 / 0.947368, abs=1e-6)


def test_a_known_chance_of_landing_inside_gives_the_expected_value():
    # 5% inside: 0.05 x 0.952381 - 0.95 x 0.023810 = 0.025
    assert evaluate_middle(D, 48.5, D, 51.5, zone_prob_fair=0.05)["middle_ev"] == A(0.025, abs=1e-6)


def test_prices_that_pay_outside_the_window_too_have_no_break_even_and_are_not_called_safe():
    m = evaluate_middle(2.10, 44.5, 2.10, 46.5)
    assert m["outside_net"] == A(0.05) and m["breakeven_zone_prob"] == 0.0 and "partial fill" in m["note"]


def test_a_whole_number_line_needs_a_known_push_rule():
    assert evaluate_middle(D, 48.0, D, 51.5) is None                                   # the rule for a total of exactly 48 was not given
    assert evaluate_middle(D, 48.0, D, 51.5, tie_rule_a="loss") is None
    m = evaluate_middle(D, 48.0, D, 51.5, tie_rule_a="push")
    assert m["push_low_net"] == A(0.5 + 0.976190 - 1, abs=1e-6) and m["window"] == [49.0, 50.0, 51.0]   # the over is refunded, the under pays


def test_what_cannot_be_compared_is_refused():
    assert evaluate_middle(D, 48.5, D, 51.5, period_a="full_game", period_b="regulation_60m") is None
    assert evaluate_middle(D, 51.5, D, 48.5) is None and evaluate_middle(D, 48.5, D, 48.5) is None
    assert evaluate_middle(1.0, 48.5, D, 51.5) is None
    assert evaluate_middle(D, 223.5, D, 224.0, tie_rule_b="push") is None              # 224 refunds the under: no total pays both
    assert evaluate_middle(D, 223.5, D, 224.5)["window"] == [224.0]


def quote(book, point, american=-105, status="fresh", contract=None):
    return {"book": book, "name": book.title(), "decimal": 1 + 100 / abs(american), "american": american, "point": point, "status": status, "contract_id": contract}


def test_the_scanner_pairs_fresh_sportsbook_totals_from_different_books():
    over = {"quotes": [quote("fanduel", 48.5)], "better_numbers": [quote("staleco", 47.5, status="stale"), quote("kalshi", 47.5, contract="KX1")]}
    under = {"quotes": [quote("draftkings", 51.5), quote("fanduel", 52.5)], "better_numbers": []}
    found = middles.for_markets({"totals": {"sides": {"Over": over, "Under": under}}})
    assert [(m["over"]["book"], m["over"]["point"], m["under"]["book"], m["under"]["point"]) for m in found] == [("fanduel", 48.5, "draftkings", 51.5)]
    assert found[0]["breakeven_zone_prob"] == A(0.024390, abs=1e-6)
    assert middles.for_markets({"totals": {"sides": {"Over": over, "Under": {"quotes": [quote("draftkings", 48.5)]}}}}) == []     # no window
    assert middles.for_markets({}) == []


def test_a_window_that_needs_more_than_eight_percent_is_left_out():
    over, under = {"quotes": [quote("a", 48.5, -125)]}, {"quotes": [quote("b", 49.5, -125)]}     # 0.9 each way: needs 11.1%
    assert middles.for_markets({"totals": {"sides": {"Over": over, "Under": under}}}) == []
