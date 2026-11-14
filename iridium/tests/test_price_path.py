"""The Research chart's records: worked example numbers and the edge cases, through the same builder the app uses."""
import pytest

from iridium.config import Settings
from iridium.engine import pricepath as pp


def rows(case, book="example_book"):
    d = pp.example(case, Settings())
    return d, [q for q in d["quotes"] if q["book"] == book]


def ev100(q, p):
    return 100.0 * (q["ev_slope"] * p + q["ev_icpt"])


def test_fixed_51_forecast_matches_the_published_table():
    d, qs = rows("fixed51")
    assert [f["prob"] for f in d["forecasts"]] == [0.51]
    want = [(-110, 52.38, -1.38, -2.64), (100, 50.00, 1.00, 2.00), (105, 48.78, 2.22, 4.55)]
    assert [q["american"] for q in qs] == [w[0] for w in want]
    for q, (_am, be, edge, ev) in zip(qs, want):
        assert round(100 * q["break_even"], 2) == be
        assert round(100 * (0.51 - q["break_even"]), 2) == edge
        assert round(ev100(q, 0.51), 2) == ev
        assert ev100(q, 0.51) == pytest.approx(100 * (0.51 * q["decimal"] - 1), abs=1e-9)      # fee-free, no-push moneyline


def test_forecast_only_update_keeps_the_quote_and_ages_it():
    d, qs = rows("forecast_only")
    assert {q["american"] for q in qs} == {100} and [f["prob"] for f in d["forecasts"]] == [0.51, 0.535]
    assert len({q["first_seen"] for q in qs}) == 1                     # one price, first seen once
    assert [q["quote_status"] for q in qs] == ["fresh", "stale", "stale", "expired"]


def test_late_quote_enters_when_iridium_first_saw_it():
    _d, qs = rows("late_quote")
    late = qs[-1]
    assert late["american"] == 110 and late["source_ts"] < qs[1]["ts"] < late["ts"] == late["first_seen"]


def test_suspended_quote_has_no_ev_line():
    _d, qs = rows("suspended")
    assert [q["status"] for q in qs] == ["open", "suspended", "open", "open"]
    assert qs[1]["ev_slope"] is None and qs[0]["ev_slope"] is not None


def test_line_change_is_two_bets_and_an_integer_total_refunds_pushes():
    d, qs = rows("line_change")
    assert [q["point"] for q in qs] == [8.5, 8.5, 9.0, 9.0] and d["default_line"] == 9.0
    assert [f["point"] for f in d["forecasts"]] == [8.5, 9.0]
    assert qs[0]["push_probability"] == 0 and qs[2]["push_probability"] > 0
    assert ev100(qs[2], 0.47) == pytest.approx(100 * (0.47 * qs[2]["decimal"] - 1) * (1 - qs[2]["push_probability"]))
    assert {b["point"] for b in d["benchmark"]["points"]} == {8.5, 9.0}


def test_benchmark_without_a_forecast_and_an_undated_forecast():
    d, _ = rows("novig_only")
    assert d["forecasts"] == [] and len(d["benchmark"]["points"]) == 3 and all(0 < b["fair"] < 1 for b in d["benchmark"]["points"])
    d, qs = rows("single")
    assert len(d["captures"]) == 1 and d["forecasts"][0]["available_ts"] is None and len(qs) == 1
