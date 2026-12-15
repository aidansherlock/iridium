"""The report card: what a trader's own fills say, with a count and a range on every figure. Expected values are worked out by hand."""
import math

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import reportcard as rc
from iridium.engine import tradehistory as th
from iridium.tests.test_trade_history import BTC, GAME, KALSHI, PARLAY, POLY, SPREAD

A = pytest.approx


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite")
    yield s
    s.close()


def loaded(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    th.save(store, th.parse(POLY, "p.csv"), "p.csv")
    for m, paid, legs in ((SPREAD, 1.0, None), (PARLAY, 0.0, 3), (BTC, 0.0, None)):
        th.put_market(store, "kalshi", m, payout_yes=paid, legs=legs, result_from="kalshi", settled_ts="2026-05-03T06:00:00Z")
    th.put_market(store, "kalshi", SPREAD, venue_bid=0.44, venue_ask=0.46, venue_close_ts="2026-05-02T02:09:00+00:00")
    return store


def bets(store):
    return {p["market_id"]: p for p in rc.positions(th.fills(store), th.markets(store))}


def fill(market="M", side="yes", action="buy", price=0.5, contracts=10, fee=0.0, ts="2026-06-01T18:00:00+00:00", **kw):
    return {"venue": "kalshi", "market_id": market, "event": "E", "market_type": "moneyline", "sport": "mlb", "side": side, "action": action, "price": price,
            "contracts": contracts, "fee": fee, "role": "taker", "ts": ts, "is_demo": 0, **kw}


# ---- positions ------------------------------------------------------------------------------------------------------
def test_buying_the_other_side_is_a_sale_of_the_side_held(store):
    p = bets(loaded(store))[SPREAD]                  # 100 Yes at 40c, then 60 No at 50c: 60 sold at 50c, 40 held to a Yes result
    assert (p["side"], p["contracts"], p["entry"], p["exit"], p["sold"], p["held"]) == ("yes", 100, A(0.40), A(0.50), 60, 40)
    assert p["pnl"] == A(27.27) and p["fees"] == A(2.73) and p["stake"] == A(41.68)
    assert p["live"] is False                        # bought at 22:00 UTC, the game began at 02:10


def test_each_bets_profit_is_what_the_hand_count_says(store):
    p = bets(loaded(store))
    assert {k: round(v["pnl"], 4) for k, v in p.items() if v["pnl"] is not None} == {SPREAD: 27.27, GAME: 34.26, PARLAY: -10.64, BTC: -50.0,
        "aec-mlb-aaa-bbb-2026-06-10": 33.175, "atc-fwc-xxx-yyy-2026-06-20-xxx": -6.21}
    assert p["caoc-b000000000000001"]["pnl"] is None and p["caoc-b000000000000001"]["status"] == "open or unknown"


def test_a_trade_through_zero_closes_one_bet_and_opens_another():
    ps = rc.positions([fill(contracts=10, price=0.40, fee=0.10), fill(side="no", contracts=15, price=0.45, fee=0.30, ts="2026-06-01T19:00:00+00:00")], {"M": {"payout_yes": 0.0}})
    yes, no = sorted(ps, key=lambda p: p["first_ts"])
    assert (yes["sold"], yes["exit"], yes["pnl"]) == (10, A(0.55), A(10 * 0.15 - 0.10 - 0.20))
    assert (no["held"], no["entry"], no["pnl"]) == (5, A(0.45), A(5 * 0.55 - 0.10))


def test_a_fill_with_no_fee_makes_the_profit_unknown_not_free():
    assert rc.positions([fill(fee=None)], {"M": {"payout_yes": 1.0}})[0]["pnl"] is None


# ---- cash -----------------------------------------------------------------------------------------------------------
def test_the_cash_line_gives_the_balance_the_trades_imply(store):
    c = rc.cash_check(loaded(store))
    assert c["implied_balance"] == A(200 - 4 - 50 + 5 + 0.89) and c["unknown_fees"] == 1 and c["unsettled"] == 0
    assert rc.cash_check(store, balance=151.89)["gap"] == A(0, abs=0.005) and rc.cash_check(store, balance=100)["gap"] == A(51.89)


def test_a_market_with_no_result_is_counted_in_the_cash_line_not_guessed(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    assert rc.cash_check(store)["unsettled"] == 3 and rc.cash_check(store)["implied_balance"] is None


# ---- closing price --------------------------------------------------------------------------------------------------
def test_a_pre_game_fill_is_graded_against_the_venues_own_last_price_before_the_start(store):
    g = rc.closing(loaded(store), Settings())["venue"]
    assert (g["fills"], g["bets"], g["before_fee"]["mean"], g["after_fee"]["mean"]) == (1, 1, A(0.05), A(0.05 - 0.0168))
    assert g["before_fee"]["lo"] is None and g["beat_by_fee"] == 1                     # one bet has no range


def test_live_fills_and_wide_quotes_are_not_graded(store):
    loaded(store)
    th.put_market(store, "kalshi", SPREAD, venue_bid=0.30, venue_ask=0.60)
    assert rc.closing(store, Settings())["venue"]["fills"] == 0
    assert rc.closing(store, Settings())["pinnacle"]["fills"] == 0 and "Pinnacle" in rc.closing(store, Settings())["pinnacle"]["name"]


def test_a_range_counts_markets_not_fills():
    r = rc.spread([0.01, 0.03, 0.05])
    assert r["mean"] == A(0.03) and r["hi"] - r["mean"] == A(1.96 * 0.02 / math.sqrt(3)) and r["n"] == 3


# ---- the tables -----------------------------------------------------------------------------------------------------
def test_price_bands_are_the_six_ranges():
    assert [rc.band(p) for p in (0.01, 0.10, 0.11, 0.25, 0.50, 0.51, 0.76, 0.91)] == ["1-10¢", "1-10¢", "11-25¢", "11-25¢", "26-50¢", "51-75¢", "76-90¢", "91-99¢"]


def test_the_by_type_table_adds_up_to_the_total(store):
    c = rc.card(loaded(store), Settings())
    assert sum(r["pnl"] for r in c["tables"]["market_type"]) == A(c["totals"]["pnl"]) == A(27.855)
    by = {r["key"]: r for r in c["tables"]["market_type"]}
    assert (by["moneyline"]["n"], by["moneyline"]["pnl"], by["parlay"]["pnl"], by["parlay"]["unknown"]) == (2, A(67.435), A(-10.64), 1)
    assert {r["key"] for r in c["tables"]["legs"]} == {"3 Legs", "Unknown"}


def test_the_fee_on_the_same_fills_as_resting_orders(store):
    f = rc.card(loaded(store), Settings())["fees"]
    assert f["paid"] == A(4.11 + 2.135) and f["taker_fills"] == 9 and f["maker_fills"] == 1 and 0 < f["as_maker"] < f["paid"]


# ---- the three tests ------------------------------------------------------------------------------------------------
def held(n, price, wins, size=10.0, kind="moneyline", fee=0.0):
    fs = [fill(f"M{kind}{i}", price=price, contracts=size, fee=fee, market_type=kind, ts=f"2026-06-{1 + i // 20:02d}T{i % 20:02d}:00:00+00:00") for i in range(n)]
    return rc.positions(fs, {f"M{kind}{i}": {"payout_yes": 1.0 if i < wins else 0.0} for i in range(n)})


def test_a_record_that_matches_its_prices_sits_in_the_middle_of_the_replays():
    r = rc.luck(held(100, 0.5, 50))["overall"]
    assert r["n"] == 100 and r["won"] == 50 and r["expected_wins"] == A(50) and 0.35 < r["percentile"] < 0.65 and r["reading"] == "what luck alone would give"


def test_too_few_wins_for_the_prices_paid_is_called_worse_than_luck():
    r = rc.luck(held(200, 0.10, 6, kind="parlay"))["by_type"][0]
    assert (r["key"], r["won"], r["expected_wins"]) == ("parlay", 6, A(20)) and r["percentile"] < 0.02 and r["reading"] == "worse than luck explains"


def test_the_replay_gives_the_same_answer_every_time():
    ps = held(60, 0.4, 30)
    assert rc.luck(ps) == rc.luck(ps)


def test_how_many_bets_a_small_edge_needs():
    n = rc.bets_needed(edge=0.02, sd=0.5)
    assert n == math.ceil(((1.96 + 0.8416) * 0.5 / 0.02) ** 2) and rc.bets_needed(0.0, 0.5) is None and rc.bets_needed(None, 0.5) is None


def test_the_what_if_drops_caps_and_holds_as_labelled(store):
    w = {r["key"]: r for r in rc.what_if(rc.positions(th.fills(loaded(store)), th.markets(store)), cap=20.0)}
    actual = 27.855
    assert w["no_parlays"]["pnl"] == A(actual + 10.64)
    assert w["stake_cap"]["pnl"] == A(27.27 * 20 / 41.68 + 34.26 + (-10.64) - 50 * 20 / 50 + 33.175 * 20 / 41.2 - 6.21)
    assert w["hold_to_result"]["pnl"] == A(actual + (60 * 0.5 + 1.05) + (50 * 0.5 + 0.625))      # both early sales were of sides that then won
    assert all(r["hindsight"] for r in w.values())


def test_a_range_never_says_more_than_the_whole_stake_was_lost():
    fs = [fill("A", price=0.1), fill("B", price=0.1), fill("C", price=0.9)]
    row = rc._table(rc.positions(fs, {m: {"payout_yes": 0.0} for m in "ABC"}), lambda p: "all")[0]
    assert row["roi"] == A(-1.0) and row["roi_lo"] == -1.0


# ---- patterns -------------------------------------------------------------------------------------------------------
def test_stakes_after_a_win_are_compared_with_stakes_after_a_loss():
    fs, ms = [], {}
    for i, (stake, won) in enumerate([(10, 1), (40, 0), (10, 1), (40, 0), (10, 0)]):              # 40 after each win, 10 after each loss
        fs.append(fill(f"W{i}", price=0.5, contracts=stake * 2, ts=f"2026-06-01T1{i}:00:00+00:00"))
        ms[f"W{i}"] = {"payout_yes": float(won), "settled_ts": f"2026-06-01T1{i}:30:00+00:00"}
    s = rc.stakes(rc.positions(fs, ms))
    assert (s["after_win"]["median"], s["after_loss"]["median"], s["multiple"]) == (40, 10, A(4.0))


def test_a_stake_while_up_is_compared_with_the_first_bet_of_the_day():
    fs, ms = [], {}
    for i, (ts, stake, won) in enumerate([("01T15", 10, 1), ("01T17", 80, 0), ("02T15", 10, 1), ("02T17", 80, 0), ("03T15", 10, 0)]):      # the first bet of a day is 10 and pays 90
        fs.append(fill(f"D{i}", price=0.1, contracts=stake * 10, ts=f"2026-06-{ts}:00:00+00:00"))
        ms[f"D{i}"] = {"payout_yes": float(won), "settled_ts": f"2026-06-{ts}:30:00+00:00"}
    s = rc.stakes(rc.positions(fs, ms))
    assert (s["first_of_day"]["median"], s["up_on_day"]["median"], s["day_multiple"]) == (10, 80, A(8.0))
    ms["D0"]["payout_yes"] = ms["D2"]["payout_yes"] = 0.45                                      # up 35: less than five first bets, so not well ahead
    assert rc.stakes(rc.positions(fs, ms))["up_on_day"]["n"] == 0


def test_the_two_bigger_stake_patterns_take_one_place(store):
    fs = [fill(f"L{i}", price=0.1, contracts=c * 10, ts=f"2026-06-0{d}T{h}:00:00+00:00") for i, (d, h, c) in enumerate([(1, 15, 10), (1, 17, 80), (2, 15, 10), (2, 17, 80), (3, 15, 10)])]
    ms = {f["market_id"]: {"payout_yes": float(i in (0, 2)), "settled_ts": f["ts"].replace(":00:00+", ":30:00+")} for i, f in enumerate(fs)}
    ps = rc.positions(fs, ms)
    keys = [x["key"] for x in rc.leaks(ps, rc._fees(fs), rc.luck(ps), rc.stakes(ps), [])]
    assert len({"after_win", "up_on_day"} & set(keys)) == 1


def test_a_betting_day_runs_from_six_to_six_so_a_late_night_stays_with_its_evening():
    ps = rc.positions([fill("A", ts="2026-06-02T01:00:00+00:00"), fill("B", ts="2026-06-02T09:59:00+00:00"), fill("C", ts="2026-06-02T10:00:00+00:00")], {})     # 9 PM, 5:59 AM, 6 AM Eastern
    assert sorted("".join(p["market_id"] for p in g) for g in rc._per_day(ps).values()) == ["AB", "C"]


def test_one_venue_can_be_read_on_its_own(store):
    whole, k, p = (rc.card(loaded(store), Settings(), venue=v) for v in (None, "kalshi", "polymarket_us"))
    assert k["totals"]["bets"] + p["totals"]["bets"] == whole["totals"]["bets"] and k["totals"]["pnl"] + p["totals"]["pnl"] == A(whole["totals"]["pnl"])
    assert [v["key"] for v in k["totals"]["venues"]] == ["kalshi", "polymarket_us"] and k["venue"] == "kalshi"      # the choice stays on screen
    assert p["cash"] is None and k["cash"] is not None                                                          # only Kalshi's file has a cash record


def test_leaks_are_ranked_by_dollars_and_each_names_its_evidence_and_its_rule(store):
    leaks = rc.card(loaded(store), Settings())["leaks"]
    assert leaks and len(leaks) <= 5 and [x["cost"] for x in leaks] == sorted((x["cost"] for x in leaks), reverse=True)
    assert all(x["cost"] > 0 and x["evidence"] and x["rule"] and x["n"] for x in leaks)
    assert {"short_markets"} <= {x["key"] for x in leaks}


def test_an_empty_history_is_an_empty_card_not_a_row_of_zeros(store):
    c = rc.card(store, Settings())
    assert c["totals"]["bets"] == 0 and c["totals"]["pnl"] is None and c["leaks"] == []


def test_the_words_the_app_never_uses_are_not_in_the_card(store):
    text = str(rc.card(loaded(store), Settings())).lower()
    assert not [w for w in ("guarantee", "sharp money", "verified", "proof", "winning") if w in text]
