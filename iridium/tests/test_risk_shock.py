"""The three risk meters, pinned to numbers worked out by hand."""
import pytest

from iridium.core.risk_shock import evaluate_portfolio_shocks as meters

A = pytest.approx
CAPS = {"total": 150.0, "event": 50.0}


def leg(event="g1", market="h2h", direction=1, stake=40.0, odds=2.0, p=0.5):
    return {"event_id": event, "market": market, "direction": direction, "stake": stake, "odds_decimal": odds, "p_entry": p}


def test_no_positions_is_within_limits():
    r = meters([], 1000.0, CAPS)
    assert (r["net"]["pct"], r["shock"]["pct"], r["concentration"]["pct"], r["risk_state"]) == (0.0, 0.0, 0.0, "within_limits")


def test_one_bet_by_hand():
    r = meters([leg()], 1000.0, CAPS)
    assert r["net"]["pct"] == A(40 / 150) and r["concentration"]["pct"] == A(0.8)
    assert r["shock"]["pct"] == A(80 * (0.5 - 0.0227501) / 50, abs=1e-4)     # two sigma against: an $80 payout falls from 50% to 2.3%
    assert r["risk_state"] == "reducing_risk"


def test_both_sides_of_one_game_offset_but_two_games_do_not():
    r = meters([leg(), leg(direction=-1)], 1000.0, CAPS)
    assert r["shock"]["pct"] == A(0.0, abs=1e-9) and r["concentration"]["pct"] == A(1.6)
    two = meters([leg(stake=10.0), leg(event="g2", direction=-1, stake=10.0)], 1000.0, CAPS)
    assert two["shock"]["pct"] == A(20 * (0.5 - 0.0227501) / 50, abs=1e-4)   # the worse game, never netted against the other


def test_unknown_is_not_zero():
    prop = meters([leg(stake=5.0, direction=None)], 1000.0, CAPS)
    assert prop["shock"]["pct"] is None and prop["shock"]["unmodeled_count"] == 1 and prop["risk_state"] == "within_limits"
    mixed = meters([leg(stake=5.0), leg(stake=5.0, market="totals")], 1000.0, CAPS)
    assert mixed["shock"]["pct"] is None and mixed["risk_state"] == "unverified_correlation"
    assert meters([leg()], 1000.0, {})["net"]["pct"] is None
