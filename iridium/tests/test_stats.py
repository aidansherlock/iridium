"""iridium/core/stats.py pinned to answers worked out by hand."""
import pytest

from iridium.core import stats

A = pytest.approx


def test_the_t_statistic_by_hand():
    # mean 0.02, sample sd 0.01, standard error 0.01 / sqrt(3) = 0.0057735, t = 3.4641
    r = stats.sample_t_stat([0.01, 0.02, 0.03])
    assert r["n"] == 3 and r["mean"] == A(0.02) and r["sd"] == A(0.01) and r["se"] == A(0.0057735, abs=1e-7) and r["t"] == A(3.4641, abs=1e-4)
    assert r["clears"] is True and stats.sample_t_stat([0.01, 0.02, 0.03], threshold=3.5)["clears"] is False


def test_too_few_values_or_no_variation_is_unknown_not_zero():
    assert stats.sample_t_stat([]) is None and stats.sample_t_stat([0.01]) is None
    r = stats.sample_t_stat([0.02, 0.02])
    assert r["n"] == 2 and r["t"] is None and r["clears"] is None


def test_expected_wins_are_the_prices_paid_added_up():
    # three usable rows: 0.25 won, 0.25 lost, 0.50 won. Brier (0.5625 + 0.0625 + 0.25) / 3 = 0.291667
    r = stats.expected_vs_actual_wins([(0.25, 1), (0.25, 0), (0.5, 1), (None, 1), (0.4, None), (1.0, 1)])
    assert r == {"n": 3, "actual_wins": 2, "expected_wins": A(1.0), "wins_above_expected": A(1.0), "brier": A(0.291667, abs=1e-6)}
    assert stats.expected_vs_actual_wins([])["brier"] is None and stats.expected_vs_actual_wins([])["expected_wins"] is None


def test_the_track_record_summary_carries_the_t_statistic_and_the_wins_the_prices_called_for():
    from iridium.engine import audit_ledger
    row = lambda clv, cost, result: {"clv_points": clv, "entry_cost": cost, "result": result, "reference_fair": None, "close_fair": None, "signal_at": "2026-12-01T00:00:00+00:00"}
    s = audit_ledger.summarize([row(0.01, 0.25, "WIN"), row(0.02, 0.25, "LOSS"), row(0.03, 0.5, "WIN"), row(None, 0.4, "PUSH"), row(None, 0.6, None)])
    assert s["clv_t"]["t"] == A(3.4641, abs=1e-4) and s["clv_t"]["n"] == 3
    assert s["price_wins"]["n"] == 3 and s["price_wins"]["actual_wins"] == 2 and s["price_wins"]["expected_wins"] == A(1.0)      # a push and an open call are not counted
    assert audit_ledger.summarize([row(0.01, 0.25, "WIN")])["clv_t"] is None
