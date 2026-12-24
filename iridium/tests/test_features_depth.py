"""Improvement round, item 5: the depth view. Size at each price near the ask, and where net EV after fees turns negative."""
import pytest

from iridium.config import Settings
from iridium.core import ev as ev_mod
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine.scan import run_scan
from iridium.features import depth
from iridium.markets.bridge import contract_fee

S = Settings(odds_api_key="")


def pick(fair=0.55, **kw):
    p = {"selection_key": "k", "fair_prob": fair, "market": "h2h", "point": None, "event": {"sport": "nba"}, "contract": {"tie_probability": 0.0}}
    p.update(kw)
    return p


def quote(venue="kalshi", asks=((0.50, 100), (0.52, 200), (0.54, 300), (0.56, 400), (0.60, 500)), **kw):
    v = {"venue": venue, "name": venue.title(), "raw_price": asks[0][0] if asks else 0.5, "depth": [list(a) for a in asks], "verification": "book_read",
         "captured_ts": "2026-11-19T12:00:00+00:00", "quote_status": "fresh", "tie_rule": "loss", "fee_rate": None}
    v.update(kw)
    return v


def test_each_level_is_priced_with_the_venues_own_fee_at_that_size():
    lad = depth.ladder(pick(), quote(), S)
    assert [r["price"] for r in lad["levels"]] == [0.50, 0.52, 0.54, 0.56, 0.60]
    assert [r["cum_size"] for r in lad["levels"]] == [100, 300, 600, 1000, 1500]
    for r in lad["levels"]:
        fee = contract_fee("kalshi", r["price"], S, r["size"])
        cost = r["price"] + fee / r["size"]
        assert r["cost"] == pytest.approx(cost, abs=1e-4)
        assert r["ev"] == pytest.approx(ev_mod.contract_cashflow_ev(0.55, cost, 0.0, 0.0), abs=1e-6)
        assert fee > 0                                            # the fee is in every figure; it is never left out


def test_the_turn_is_the_first_level_that_is_not_worth_buying_after_fees():
    lad = depth.ladder(pick(), quote(), S)
    evs = [r["ev"] for r in lad["levels"]]
    t = lad["turn"]
    assert t is not None and all(e > 0 for e in evs[:t]) and evs[t] <= 0
    assert lad["levels"][t]["price"] < 0.55 or lad["levels"][t]["price"] >= 0.54      # the fee moves the turn BELOW the fair price of 0.55
    assert lad["positive_size"] == lad["levels"][t - 1]["cum_size"] and lad["positive_debit"] == lad["levels"][t - 1]["debit_fill"]


def test_the_fee_alone_can_make_a_level_below_fair_negative():
    # 0.545 is under the fair 0.55, but Kalshi's fee at that price is more than half a cent a share
    lad = depth.ladder(pick(), quote(asks=((0.545, 100),)), S)
    assert lad["levels"][0]["price"] < 0.55 and lad["levels"][0]["ev"] < 0 and lad["turn"] == 0 and lad["positive_size"] == 0.0


def test_filling_down_the_book_is_worth_less_than_the_best_level():
    lad = depth.ladder(pick(), quote(), S)
    fills = [r["ev_fill"] for r in lad["levels"]]
    assert fills == sorted(fills, reverse=True) and fills[0] > fills[-1]
    assert lad["levels"][0]["ev_fill"] == pytest.approx(lad["levels"][0]["ev"], abs=1e-6)       # one level: the same order
    assert all(r["debit_fill"] > r["cum_size"] * lad["levels"][0]["price"] for r in lad["levels"])  # all-in: price plus fee


def test_an_unknown_fee_gives_no_ev_and_no_turn(monkeypatch):
    monkeypatch.setattr("iridium.markets.bridge.contract_fee", lambda *a, **k: None)
    lad = depth.ladder(pick(), quote(venue="polymarket"), S)
    assert lad["fee_known"] is False and lad["turn"] is None and "positive_size" not in lad
    assert all(r["ev"] is None and r["ev_fill"] is None for r in lad["levels"]) and [r["size"] for r in lad["levels"]] == [100, 200, 300, 400, 500]


def test_a_displayed_price_has_no_depth_and_says_why():
    lad = depth.ladder(pick(), quote(asks=(), depth=None, verification="feed"), S)
    assert lad["levels"] == [] and "displayed price" in lad["why_empty"] and lad["turn"] is None
    lad = depth.ladder(pick(), quote(asks=(), depth=[], verification="book_read"), S)
    assert "had no asks" in lad["why_empty"]


def test_levels_are_cheapest_first_capped_and_bad_rows_are_dropped():
    asks = [(0.60, 5), (0.50, 10), (0.55, 0), (1.2, 9), (0.0, 9)] + [(0.61 + i / 100, 10) for i in range(12)]
    lad = depth.ladder(pick(fair=0.9), quote(asks=asks), S)
    prices = [r["price"] for r in lad["levels"]]
    assert prices == sorted(prices) and prices[:2] == [0.50, 0.60] and len(prices) == depth.LEVELS
    assert lad["total_levels"] == 14 and lad["turn"] is None and lad["more_below"] is True


def test_a_tie_that_loses_or_a_push_lowers_every_level():
    plain = depth.ladder(pick(), quote(), S)
    tie = depth.ladder(pick(contract={"tie_probability": 0.1}), quote(), S)
    assert all(a["ev"] > b["ev"] for a, b in zip(plain["levels"], tie["levels"]))


def test_the_route_on_a_demo_board(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    run_scan(s, Store(s.db_path), ["nba", "nhl"], mode="demo", log_to_ledger=False, settle=False)
    c = create_app(s).client()
    picks = c.get("/api/board").json()["picks"]
    pm = next(p for p in picks if any(v.get("raw_price") is not None for v in p.get("all_venues") or []))
    r = c.get("/api/depth?selection_key=" + pm["selection_key"]).json()
    # the demo feed displays prices, and reads one book: the last Kalshi moneyline (data/sample.py). A displayed price never grows levels.
    assert r["venues"] and all(len(v["levels"]) == 5 if v["levels"] else "displayed price" in v["why_empty"] for v in r["venues"])
    assert all(v["name"] == "Kalshi" for v in r["venues"] if v["levels"])
    assert c.get("/api/depth?selection_key=nope").status_code == 404
