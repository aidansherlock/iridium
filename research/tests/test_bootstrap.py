"""The CLV bootstrap interval, pinned to answers worked out without scipy.stats.bootstrap."""
import itertools
from datetime import datetime, timezone

import numpy as np
import pytest

import clv_bootstrap
import common
from clv_bootstrap import cluster_bootstrap_mean


def test_degenerate_sample_has_an_exact_interval():
    # Every value is 0.25, so every resample of any games has mean 0.25: the interval is exactly [0.25, 0.25].
    b = cluster_bootstrap_mean([0.25] * 6, ["g1", "g1", "g2", "g3", "g3", "g4"])
    assert (b["n"], b["n_clusters"]) == (6, 4)
    assert b["mean"] == 0.25 and b["lo"] == 0.25 and b["hi"] == 0.25


def test_two_games_interval_by_enumeration():
    # Two games with one value each: 0 and 1. A resample draws two games with replacement, so there are 2^2 = 4
    # equally likely resamples: (0,0) mean 0, (0,1) mean 0.5, (1,0) mean 0.5, (1,1) mean 1.
    # The bootstrap distribution is therefore 0 with chance 1/4, 0.5 with chance 1/2, 1 with chance 1/4.
    # Its 2.5% point is 0 (a quarter of the mass sits at 0) and its 97.5% point is 1: the 95% interval is [0, 1].
    means = sorted(sum(c) / 2 for c in itertools.product([0.0, 1.0], repeat=2))
    assert means == [0.0, 0.5, 0.5, 1.0]
    b = cluster_bootstrap_mean([0.0, 1.0], ["a", "b"])
    assert b["mean"] == 0.5 and b["lo"] == 0.0 and b["hi"] == 1.0
    assert b["interval"] == "ok"


def _quantile(sorted_values, q):
    """Linear interpolation between order statistics, by hand: position q * (B - 1)."""
    pos = q * (len(sorted_values) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def test_cluster_interval_matches_a_plain_python_bootstrap_with_the_same_seed():
    # Four games, seven selections:
    #   A: 0.02, -0.01   sum  0.01, count 2
    #   B: 0.03          sum  0.03, count 1
    #   C: -0.02, 0, 0.01 sum -0.01, count 3
    #   D: 0.04          sum  0.04, count 1
    # Mean over selections = (0.01 + 0.03 - 0.01 + 0.04) / 7 = 0.07 / 7 = 0.01.
    values = [0.02, -0.01, 0.03, -0.02, 0.0, 0.01, 0.04]
    games = ["A", "A", "B", "C", "C", "C", "D"]
    sums, counts = [0.01, 0.03, -0.01, 0.04], [2, 1, 3, 1]
    B, seed = 2000, 7
    # The same draw scipy makes (B rows of 4 game indices from the seeded generator), then everything in plain Python:
    # each resample's statistic is (sum of the drawn games' sums) / (sum of their counts).
    draws = np.random.default_rng(seed).integers(0, 4, (B, 4)).tolist()
    stats_ = sorted(sum(sums[i] for i in row) / sum(counts[i] for i in row) for row in draws)
    b = cluster_bootstrap_mean(values, games, n_resamples=B, seed=seed)
    assert b["mean"] == pytest.approx(0.01, abs=1e-15)
    assert b["lo"] == pytest.approx(_quantile(stats_, 0.025), abs=1e-12)
    assert b["hi"] == pytest.approx(_quantile(stats_, 0.975), abs=1e-12)
    assert b["lo"] < 0.01 < b["hi"]


def test_no_interval_is_invented():
    one = cluster_bootstrap_mean([0.01, 0.03], ["g", "g"])          # one game: a mean, no interval
    assert one["mean"] == 0.02 and one["lo"] is None and one["hi"] is None and "fewer than two games" in one["interval"]
    none = cluster_bootstrap_mean([], [])
    assert none == {"n": 0, "n_clusters": 0, "mean": None, "lo": None, "hi": None, "interval": "no graded rows"}


def test_series_is_cumulative_by_utc_day():
    t = lambda d, h: datetime(2026, 12, d, h, tzinfo=timezone.utc)
    rows = [{"t": t(1, 10), "clv": 0.02, "game": "a"}, {"t": t(1, 23), "clv": 0.00, "game": "b"}, {"t": t(3, 1), "clv": 0.04, "game": "c"}]
    pts = clv_bootstrap.series(rows, n_resamples=200, seed=1)
    # day 1: (0.02 + 0) / 2 = 0.01 over 2 games; day 3: (0.02 + 0 + 0.04) / 3 = 0.02 over 3 games. No point for day 2.
    assert [(p["t"], p["n"], p["n_games"]) for p in pts] == [("2026-12-01", 2, 2), ("2026-12-03", 3, 3)]
    assert pts[0]["mean"] == pytest.approx(0.01) and pts[1]["mean"] == pytest.approx(0.02)
    assert all(p["too_few"] for p in pts)                           # fewer than 30 rows: flagged, still shown
    assert all(p["lo"] <= p["mean"] <= p["hi"] for p in pts)


def test_orders_follow_the_preregistered_entry_rule_and_none_is_dropped(db):
    path, con = db
    start = "2026-12-20T20:00:00+00:00"
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e, s, start, "demo") for e, s in (("ev1", "nba"), ("ev2", "nba"), ("ev3", "nfl"), ("ev4", "nhl"))])
    # (order id, opened, event, sport, market, side, venue, close_status, clv, close_ts)
    orders = [
        (1, "2026-12-20T18:00:00+00:00", "ev1", "nba", "h2h", "A", "kalshi", "qualified", 0.02, "2026-12-20T19:30:00+00:00"),              # graded
        (2, "2026-12-20T18:00:00+00:00", "ev1", "nba", "spreads", "A", "kalshi", "qualified", -0.01, "2026-12-20T19:55:00+00:00"),         # graded, same game
        (3, "2026-12-20T18:00:00+00:00", "ev2", "nba", "h2h", "B", "kalshi", "qualified", 0.05, "2026-12-20T18:30:00+00:00"),              # close 90 minutes before the start
        (4, "2026-12-20T18:00:00+00:00", "ev2", "nba", "totals", "Over", "kalshi", "unqualified", None, None),                              # no qualified close
        (5, "2026-12-20T18:00:00+00:00", "ev3", "nfl", "player_points", "C", "kalshi", "qualified", 0.09, "2026-12-20T19:59:00+00:00"),    # not a test market
        (6, "2026-12-20T18:30:00+00:00", "ev1", "nba", "h2h", "A", "polymarket", "qualified", 0.08, "2026-12-20T19:59:00+00:00"),          # second order on order 1's key
        (7, "2026-12-20T20:30:00+00:00", "ev3", "nfl", "h2h", "D", "kalshi", "qualified", 0.07, "2026-12-20T19:59:00+00:00"),              # opened after the start
        (8, "2026-12-20T19:00:00+00:00", "ev3", "nfl", "h2h", "E", "kalshi", "qualified", 0.03, "2026-12-20T19:59:00+00:00"),              # graded
        (9, "2026-12-20T19:30:00+00:00", "ev3", "nfl", "totals", "Under", "kalshi", "qualified", 0.01, "2026-12-20T19:10:00+00:00"),       # close fetched before the open
        (10, "2026-12-20T19:00:00+00:00", "ev4", "nhl", "totals", "Over", "onexbet", "qualified", 0.06, "2026-12-20T19:50:00+00:00"),      # graded; regulation-time venue
    ]
    for oid, opened, ev, sport, market, side, venue, status, clv, close_ts in orders:
        con.execute("INSERT INTO decisions (id, created, environment, run_id, event_id, market, side, clv_points, close_status, close_ts) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (oid, opened, "demo", "demo", ev, market, side, clv, status, close_ts))
        con.execute("INSERT INTO paper_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (oid, opened, "demo", "demo", oid, sport, ev, market, side, venue, start))
    con.commit()
    o, _ = clv_bootstrap.orders(common.open_readonly(str(path)), "demo", 300, 1)
    assert o["orders_read"] == 10
    assert o["left_out_by_entry_rule"] == {"market outside h2h, spreads, totals": 1, "later order on a selection already counted (dedupe)": 1, "opened at or after the start": 1}
    assert o["selections"] == 7                                    # orders 1, 2, 3, 4, 8, 9, 10
    assert o["ungraded"] == {"close outside the 60 minute window": 1, "no qualified close": 1, "close fetched before the open": 1}
    assert o["graded"] == 4 and o["graded"] + sum(o["ungraded"].values()) == o["selections"]      # every selection is accounted for
    assert o["close_coverage"] == pytest.approx(4 / 7)
    # graded CLV: 0.02, -0.01 (game ev1), 0.03 (ev3), 0.06 (ev4): mean 0.10 / 4 = 0.025 over 3 games
    f = o["final"]
    assert (f["n"], f["n_games"], f["too_few"]) == (4, 3, True) and f["mean"] == pytest.approx(0.025)
    # addendum 2 (draft): the 1xBet NHL total settles on regulation time, so it is not comparable: 0.04 / 3 over 2 games
    a2 = o["addendum_2_draft"]
    assert a2["not_comparable"] == 1 and a2["graded"] == 3 and a2["final"]["mean"] == pytest.approx(0.04 / 3) and a2["final"]["n_games"] == 2


def test_signals_count_only_qualified_closes(db):
    path, con = db
    con.executemany("INSERT INTO signal_ledger (fired_at, environment, run_id, event_id, clv_points, close_status) VALUES (?,?,?,?,?,?)", [
        ("2026-12-01T10:00:00+00:00", "demo", "demo", "g1", 0.01, "qualified"),
        ("2026-12-01T11:00:00+00:00", "demo", "demo", "g2", 0.03, "qualified"),
        ("2026-12-01T12:00:00+00:00", "demo", "demo", "g3", None, "unqualified"),       # unknown, never 0
        ("2026-12-01T13:00:00+00:00", "demo", "demo", "g4", None, None),
        ("2026-12-01T14:00:00+00:00", "live", "live", "g5", 0.50, "qualified"),         # another environment: never read
    ])
    con.commit()
    s, _ = clv_bootstrap.signals(common.open_readonly(str(path)), "demo", 300, 1)
    assert s["rows_read"] == 4 and s["graded"] == 2 and s["ungraded"] == {"unqualified": 1, "no close yet": 1}
    assert s["final"]["mean"] == pytest.approx(0.02)                 # (0.01 + 0.03) / 2, not (0.01 + 0.03 + 0 + 0) / 4
