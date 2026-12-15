"""A trader's Kalshi and Polymarket US exports, read into one table. The two fixture files use the venues' real column layouts with
made-up markets and amounts, and carry every trap the real files do. Each figure below was worked out by hand from their rows."""
from pathlib import Path

import pytest

from iridium.data.store import Store
from iridium.engine import tradehistory as th

A = pytest.approx
DIR = Path(__file__).parent / "fixtures" / "trades"
KALSHI, POLY = ((DIR / n).read_text(encoding="utf-8") for n in ("kalshi_recent_activity.csv", "polymarket_us_trades.csv"))
SPREAD, GAME = "KXMLBSPREAD-26MAY012210AAABBB-AAA2", "KXMLBGAME-26MAY021905CCCDDD-CCC"
PARLAY, BTC = "KXMVECROSSCATEGORY-S0000000000001-AAAA", "KXBTC15M-26MAY030015-15"


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite")
    yield s
    s.close()


def fills(parsed, market):
    return [f for f in parsed["fills"] if f["market_id"] == market]


def test_the_kalshi_price_is_the_yes_price_so_a_no_fill_costs_the_rest():
    f, = fills(th.parse(KALSHI, "k.csv"), GAME)
    assert (f["venue"], f["side"], f["price"], f["contracts"], f["fee"], f["cost"]) == ("kalshi", "no", A(0.30), 50, 0.74, A(15.74))
    assert (f["role"], f["sport"], f["market_type"], f["ts"]) == ("taker", "mlb", "moneyline", "2026-05-02T19:00:00+00:00")


def test_order_rows_are_not_fills_and_two_identical_trades_are_both_kept():
    p = th.parse(KALSHI, "k.csv")
    assert len(p["fills"]) == 6 and len(fills(p, PARLAY)) == 2
    assert len({f["uid"] for f in p["fills"]}) == 6


def test_thousands_commas_and_maker_fills_are_read():
    f, = fills(th.parse(KALSHI, "k.csv"), BTC)
    assert (f["contracts"], f["role"], f["fee"], f["sport"], f["market_type"]) == (1000, "maker", 0, "crypto", "under an hour")


def test_cash_rows_are_kept_and_a_missing_withdrawal_fee_is_unknown_not_zero():
    cash = {c["kind"]: c for c in th.parse(KALSHI, "k.csv")["cash"]}
    assert (cash["deposit"]["amount"], cash["deposit"]["fee"]) == (200, 4)
    assert (cash["withdrawal"]["amount"], cash["withdrawal"]["fee"]) == (50, None)
    assert cash["credit"]["amount"] == 5


def test_settlement_rows_give_a_result_only_where_the_file_has_one():
    assert {k: v["payout_yes"] for k, v in th.parse(KALSHI, "k.csv")["results"].items()} == {GAME: 0.0}


def test_polymarket_buy_cost_includes_the_fee_and_sell_cost_is_net_of_it():
    buy, sell = fills(th.parse(POLY, "trades.csv"), "aec-mlb-aaa-bbb-2026-06-10")
    assert (buy["venue"], buy["action"], buy["price"], buy["fee"], buy["cost"]) == ("polymarket_us", "buy", 0.40, 1.2, A(41.2))
    assert (sell["action"], sell["price"], sell["fee"], sell["cost"]) == ("sell", 0.50, 0.625, A(24.375))
    assert buy["ts"] == "2026-06-10T22:00:00+00:00"                                   # the file is in Eastern time


def test_a_polymarket_settle_row_with_no_side_settles_the_side_that_was_held():
    r = th.parse(POLY, "trades.csv")["results"]
    assert r["aec-mlb-aaa-bbb-2026-06-10"]["payout_yes"] == 1.0                       # held Yes, won
    assert r["atc-fwc-xxx-yyy-2026-06-20-xxx"]["payout_yes"] == 1.0                   # held No, lost, so Yes paid
    assert "caoc-b000000000000001" not in r                                           # still open


@pytest.mark.parametrize("mid,sport,kind", [
    ("KXITFWMATCH-26AUG03X-Y", "tennis", "moneyline"), ("KXUCLGAME-26OCT13X-Y", "soccer", "three-way"), ("KXNFLSPREAD-26NOV15X-Y3", "nfl", "spread"),
    ("KXNCAAFTOTAL-26OCT14X-50", "ncaaf", "total"), ("KXNBAPTS-26NOV05X-Y", "nba", "prop"), ("KXMVESPORTSMULTIGAMEEXTENDED-S1-A", "parlay", "parlay"),
    ("KXGTA6-26OCT31", "not sport", "other"), ("KXBTCD-26MAY03-T1", "crypto", "other"), ("KXMLBF5-26SEP10X-Y", "mlb", "prop"), ("KXNBASUMMERGAME-26JUL16X-Y", "nba", "moneyline"),
    ("asc-nba-a-b-2026-11-01", "nba", "spread"), ("tsc-mlb-a-b-2026-06-01", "mlb", "total"), ("aadc-fwc-a-b-2026-07-01", "soccer", "advance"),
    ("caoc-b1", "parlay", "parlay"), ("aec-itfwo-a-b-2026-07-01", "tennis", "moneyline"), ("astatc-mlb-a", "mlb", "prop"), ("aec-cod-a-b", "other sport", "moneyline")])
def test_sport_and_market_type_come_from_the_market_id(mid, sport, kind):
    assert th.classify(mid) == (sport, kind)


def test_importing_the_same_file_twice_adds_nothing_and_a_longer_export_adds_only_the_new_rows(store):
    p = th.parse(KALSHI, "k.csv")
    assert th.save(store, p, "k.csv") == {"new_fills": 6, "known_fills": 0}
    assert th.save(store, th.parse(KALSHI, "again.csv"), "again.csv") == {"new_fills": 0, "known_fills": 6}
    newer = KALSHI.split("\n", 1)[0] + "\nTrade,,10,2026-05-05T10:00:00.000Z,,,,0.17,," + GAME + ",,,,Yes,Taker,50,,,,,,,,,\n" + KALSHI.split("\n", 1)[1]
    assert th.save(store, th.parse(newer, "newer.csv"), "newer.csv") == {"new_fills": 1, "known_fills": 6}
    assert store.query("SELECT COUNT(*) n FROM trade_cash")[0]["n"] == 3


def test_a_result_from_the_venue_is_not_overwritten_by_a_file_with_none(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    th.put_market(store, "kalshi", SPREAD, payout_yes=1.0, result_from="kalshi")
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    m = th.markets(store)
    assert m[SPREAD]["payout_yes"] == 1.0 and m[GAME]["payout_yes"] == 0.0 and m[GAME]["result_from"] == "file"
    assert m[PARLAY]["payout_yes"] is None


def test_deleting_the_history_removes_every_row_of_it(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    th.forget(store)
    assert all(store.query(f"SELECT COUNT(*) n FROM {t}")[0]["n"] == 0 for t in ("trade_fills", "trade_cash", "trade_markets"))


def test_a_file_that_is_not_an_export_says_so():
    p = th.parse("a,b\n1,2\n", "x.csv")
    assert not p["fills"] and "not an export" in p["warnings"][0]


def test_the_other_kalshi_layouts_still_come_in():
    p = th.parse("market_ticker,side,quantity_fp,entry_price_dollars,open_fees_dollars,open_timestamp\nKXNFLGAME-26NOV29KCBUF-KC,yes,100.00,0.6300,1.64,2026-11-29T17:00:00Z\n", "p.csv")
    f, = p["fills"]
    assert (f["venue"], f["market_id"], f["price"], f["cost"]) == ("kalshi", "KXNFLGAME-26NOV29KCBUF-KC", 0.63, A(64.64))


# ---- results, starts and closing prices -----------------------------------------------------------------------------
class FakeHttp:
    """Answers the venues' public endpoints from a table, and remembers what was asked."""
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get_json(self, url, params=None, **_):
        self.asked.append((url, dict(params or {})))
        for part, a in self.answers:
            if part in url:
                out = a(url, params or {}) if callable(a) else a
                if isinstance(out, Exception):
                    raise out
                return out
        raise AssertionError("not expected: " + url)


def gone(url, params):
    from iridium.data.http import HttpError
    return HttpError(url, 404, "not found")


def personal():
    from iridium.config import Settings
    return Settings(license_mode="personal")


def test_the_licence_gate_refuses_the_fetch_outside_personal_mode(store):
    from iridium.config import Settings
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    http = FakeHttp([])
    out = th.fetch_markets(store, Settings(license_mode="commercial"), http=http)
    assert out["fetched"] == 0 and "permission" in out["refused"] and not http.asked


def test_kalshi_results_starts_and_the_last_quote_before_the_start_are_stored(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    quote = {"end_period_ts": 1777687740, "yes_bid": {"close": "0.4400"}, "yes_ask": {"close": "0.4600"}}
    http = FakeHttp([
        ("/historical/markets/", {"candlesticks": [dict(quote, end_period_ts=1777687680, yes_bid={"close": "0.1"}), quote]}),
        ("/historical/markets", {"markets": [{"ticker": SPREAD, "event_ticker": "E1", "result": "yes", "settlement_value_dollars": "1.0000", "close_time": "2026-05-02T05:00:00Z"},
                                             {"ticker": BTC, "event_ticker": "E3", "result": "no", "close_time": "2026-05-03T04:15:00Z"},
                                             {"ticker": PARLAY, "event_ticker": "E4", "result": "no", "close_time": "2026-05-03T04:15:00Z", "mve_selected_legs": [{}, {}, {}]}]}),
        ("/markets", lambda u, p: gone(u, p) if "candlesticks" in u else {"markets": [{"ticker": GAME, "event_ticker": "E2", "result": "no", "close_time": "2026-05-03T02:00:00Z"}]}),
        ("/milestones", lambda u, p: {"milestones": [{"type": "baseball_game", "start_date": "2026-05-02T02:10:00Z"}]}),
    ])
    out = th.fetch_markets(store, personal(), http=http, pause=0)
    m = th.markets(store)
    assert out == {"fetched": 4, "failed": 0, "refused": None}
    assert (m[SPREAD]["payout_yes"], m[SPREAD]["result_from"], m[SPREAD]["start_ts"], m[SPREAD]["venue_bid"], m[SPREAD]["venue_ask"]) == (1.0, "kalshi", "2026-05-02T02:10:00+00:00", 0.44, 0.46)
    assert m[PARLAY]["legs"] == 3 and m[PARLAY]["start_ts"] is None and m[BTC]["start_ts"] is None and m[BTC]["payout_yes"] == 0.0
    window = next(p for u, p in http.asked if "candlesticks" in u and SPREAD in u)
    assert window["end_ts"] == 1777687800 - 60 and window["end_ts"] - window["start_ts"] == 3540       # never a quote from after the start
    http.asked.clear()
    assert th.fetch_markets(store, personal(), http=http, pause=0)["fetched"] == 0 and not http.asked   # what is known is not asked for again


def test_polymarket_prices_are_turned_into_a_bid_and_an_ask(store):
    th.save(store, th.parse(POLY, "p.csv"), "p.csv")
    http = FakeHttp([("/settlement", gone), ("/market/slug/caoc", gone), ("/market/slug/", {"market": {"gameStartTime": "2026-06-10T23:10:00Z", "question": "AAA vs BBB"}}),
                     ("/price-history", {"history": [{"timestamp": 1781132940, "longPrice": 0.56, "shortPrice": 0.45}]})])
    th.fetch_markets(store, personal(), http=http, pause=0)
    m = th.markets(store)["aec-mlb-aaa-bbb-2026-06-10"]
    assert (m["venue_bid"], m["venue_ask"], m["start_ts"], m["payout_yes"], m["result_from"]) == (A(0.55), A(0.56), "2026-06-10T23:10:00+00:00", 1.0, "file")


@pytest.mark.parametrize("slug, bid, ask, paid", [("asc-mlb-aaa-bbb-2026-06-11-pos-1pt5", 0.29, 0.31, 1.0), ("asc-mlb-aaa-bbb-2026-06-11-neg-1pt5", 0.69, 0.71, 0.0)])
def test_a_plus_spreads_public_yes_is_the_other_side_of_the_exports_yes(store, slug, bid, ask, paid):
    """Checked on 15 December 2026 against 173 settled markets: every one of the 32 "pos" spreads settled opposite to the export, no other market did."""
    facts = {"venue": "polymarket_us", "fills": [th._fill("polymarket_us", slug, "AAA vs BBB", "yes", "buy", 0.30, 10, 0.1, "taker", "2026-06-11T18:00:00+00:00")], "cash": [], "results": {}}
    th._uids(facts["fills"], th._SAME)
    th.save(store, facts, "p.csv")
    http = FakeHttp([("/settlement", {"settlement": 0}), ("/market/slug/", {"market": {"gameStartTime": "2026-06-11T23:10:00Z"}}),
                     ("/price-history", {"history": [{"timestamp": 1781219340, "longPrice": 0.71, "shortPrice": 0.31}]})])
    assert th.fetch_markets(store, personal(), http=http, pause=0)["fetched"] == 1
    m = th.markets(store)[slug]
    assert (m["venue_bid"], m["venue_ask"], m["payout_yes"]) == (A(bid), A(ask), paid)


def test_a_venue_that_stops_answering_leaves_the_market_unknown_and_is_asked_again_later(store):
    th.save(store, th.parse(POLY, "p.csv"), "p.csv")
    out = th.fetch_markets(store, personal(), http=FakeHttp([("", RuntimeError("down"))]), pause=0)
    assert out["failed"] == 3 and all(m["fetched_at"] is None for m in th.markets(store).values())


def test_a_baseball_ticker_states_its_own_start_so_no_request_is_needed_for_it(store):
    th.save(store, th.parse(KALSHI, "k.csv"), "k.csv")
    m = th.markets(store)
    assert (m[SPREAD]["start_ts"], m[SPREAD]["start_from"]) == ("2026-05-02T02:10:00+00:00", "ticker") and m[BTC]["start_ts"] is None
