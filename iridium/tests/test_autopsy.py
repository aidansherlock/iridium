"""The execution autopsy: a trader's own Kalshi export, read locally, and what it says about their fills.
Parser layouts are the ones named in the build brief; every figure below was worked out by hand from the rows in this file."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.data.store import GRADED, Store
from iridium.engine import autopsy
from iridium.models import Event, Quote, Snapshot

A = pytest.approx
BOS = "KXNBAGAME-26NOV30BOSLAL-BOS"

ACTIVITY = """Type,Market_Ticker,Direction,Action,Contracts,Price_In_Cents,Fee_In_Dollars,Profit_In_Dollars,Created
Deposit,,,,,,,,2026-11-01T12:00:00Z
Trade,KXNBAGAME-26NOV30BOSLAL-BOS,Yes,Buy,100,50,1.75,,2026-11-30T18:00:00Z
Trade,KXNBAGAME-26NOV30BOSLAL-BOS,Yes,Buy,100,50,0.00,,2026-11-30T18:05:00Z
Trade,KXNHLGAME-26NOV30NYRTOR-NYR,Yes,Buy,50,40,0.84,,2026-11-30T19:00:00Z
Trade,KXNHLGAME-26NOV30NYRTOR-NYR,Yes,Sell,50,45,0.87,,2026-11-30T20:00:00Z
Trade,KXMVESPORTSMULTIGAME-ABC,Yes,Buy,10,20,0.12,,2026-11-30T17:00:00Z
Settlement,KXNBAGAME-26NOV30BOSLAL-BOS,Yes,,200,100,,98.25,2026-12-01T04:00:00Z
Settlement,KXMVESPORTSMULTIGAME-ABC,Yes,,10,0,,-2.12,2026-12-01T04:00:00Z
Withdrawal,,,,,,,,2026-12-02T12:00:00Z
"""
POSITIONS_2026 = """market_ticker,side,quantity_fp,entry_price_dollars,open_fees_dollars,open_timestamp,settlement_value_dollars
KXNFLGAME-26NOV29KCBUF-KC,yes,100.00,0.6300,1.64,2026-11-29T17:00:00Z,0.5000
KXMLBGAME-26JUL04LADSF-LAD,no,25.00,0.4100,0.00,2026-07-04T19:00:00+00:00,
"""
POSITIONS_2025 = """ticker,side,quantity,entry_price_cents,open_fees_cents,open_timestamp
KXNBAGAME-25DEC01DENMIA-DEN,yes,10,44,18,2025-12-01T23:00:00Z
"""
FILLS_JSON = json.dumps({"fills": [
    {"fill_id": "f1", "ticker": BOS, "side": "yes", "action": "buy", "count_fp": "100.00", "yes_price_dollars": "0.5900", "no_price_dollars": "0.4100",
     "is_taker": True, "fee_cost": "1.70", "created_time": "2026-11-30T18:00:00Z"},
    {"fill_id": "f2", "market_ticker": BOS, "side": "no", "action": "buy", "count_fp": "10.00", "yes_price_dollars": "0.5900", "no_price_dollars": "0.4100",
     "is_taker": False, "fee_cost": "0.0000", "created_time": "2026-11-30T18:01:00Z"},
    {"fill_id": "f3", "ticker": "KXOTHER-1", "side": "yes", "action": "buy", "count": 5, "yes_price": 30, "is_taker": False, "fee_cost": "0.02", "created_time": "2026-11-30T18:02:00Z"},
]})


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "autopsy.sqlite")
    yield s
    s.close()


def by_ticker(parsed):
    out = {}
    for f in parsed["fills"]:
        out.setdefault(f["ticker"], []).append(f)
    return out


# ---- the new tables -------------------------------------------------------------------------------------------------
def test_the_three_new_tables_exist_and_are_not_sealed(store):
    mine = {"import_batches", "imported_fills", "maker_guards"}
    assert mine <= {r["name"] for r in store.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not mine & set(GRADED)                                                                 # the seal's own list is not widened here
    assert not [r["name"] for r in store.query("SELECT name, tbl_name FROM sqlite_master WHERE type='trigger'") if r["tbl_name"] in mine]
    store.execute("INSERT INTO import_batches(imported_at, source_format, row_count, skipped_count) VALUES('2026-12-01', 'x', 0, 0)")
    store.execute("UPDATE import_batches SET filename='renamed.csv'")
    store.execute("DELETE FROM import_batches")                                                   # an import is the user's own file: it can go
    Store(store.path).close()                                                                     # opening again changes nothing


# ---- the four layouts -----------------------------------------------------------------------------------------------
def test_activity_csv_keeps_trades_merges_settlements_and_counts_cash_rows():
    p = autopsy.parse_kalshi_export(ACTIVITY, "Kalshi-Recent-Activity-2026.csv")
    assert (p["source_format"], p["row_count"], p["skipped_count"], p["unknown_unit_rows"]) == ("activity_csv", 5, 2, 0)
    t = by_ticker(p)
    a, b = t[BOS]
    assert (a["price_dollars"], a["fee_dollars"], a["contracts"], a["side"], a["action"]) == (0.50, 1.75, 100.0, "yes", "buy")   # cents to dollars; the fee was dollars already
    assert (a["fee_role"], b["fee_role"]) == ("taker", "maker_zero")
    assert a["fill_ts"] == "2026-11-30T18:00:00+00:00"
    assert (a["settled_payout"], a["realized_pnl"]) == (1.0, A(48.25))        # 100 x (1.00 - 0.50) - 1.75
    assert b["realized_pnl"] == A(50.0)
    buy, sell = t["KXNHLGAME-26NOV30NYRTOR-NYR"]
    assert (buy["action"], sell["action"], sell["price_dollars"], buy["settled_payout"]) == ("buy", "sell", 0.45, None)
    combo = t["KXMVESPORTSMULTIGAME-ABC"][0]
    assert (combo["market_kind"], combo["series"], combo["settled_payout"], combo["realized_pnl"]) == ("combo", "KXMVE", 0.0, A(-2.12))
    assert (a["market_kind"], a["series"], buy["series"]) == ("straight", "KXNBA", "KXNHL")


def test_positions_2026_csv_reads_decimal_dollars():
    p = autopsy.parse_kalshi_export(POSITIONS_2026, "positions.csv")
    assert (p["source_format"], p["row_count"], p["skipped_count"]) == ("positions_2026_csv", 2, 0)
    kc, lad = p["fills"]
    assert (kc["price_dollars"], kc["fee_dollars"], kc["contracts"], kc["action"], kc["fee_role"]) == (0.63, 1.64, 100.0, "buy", "taker")
    assert (kc["settled_payout"], kc["realized_pnl"], kc["series"]) == (0.5, A(-14.64), "KXNFL")      # 100 x (0.50 - 0.63) - 1.64
    assert (lad["side"], lad["price_dollars"], lad["fee_role"], lad["settled_payout"], lad["realized_pnl"]) == ("no", 0.41, "maker_zero", None, None)


def test_positions_2025_csv_reads_integer_cents():
    p = autopsy.parse_kalshi_export(POSITIONS_2025, "positions-2025.csv")
    f = p["fills"][0]
    assert p["source_format"] == "positions_2025_csv"
    assert (f["price_dollars"], f["fee_dollars"], f["contracts"], f["fee_role"]) == (0.44, 0.18, 10.0, "taker")   # 0.07 x 10 x 0.2464 = 0.1725, up to 18c


def test_an_unlabelled_price_column_is_read_only_when_its_unit_is_plain():
    head = "Ticker,Side,Contracts,Average_Price,Created\n"
    cents = autopsy.parse_kalshi_export(head + "A-1,yes,10,44,2025-12-01 23:00:00\nA-2,yes,5,61,2025-12-02 23:00:00\n", "legacy.csv")
    assert [f["price_dollars"] for f in cents["fills"]] == [0.44, 0.61] and cents["unknown_unit_rows"] == 0
    assert cents["fills"][0]["fee_dollars"] is None and cents["fills"][0]["fee_role"] == "unknown"     # no fee column: unknown, not zero
    assert cents["fills"][0]["fill_ts"] == "2025-12-01T23:00:00"                                       # no time zone given: none invented
    mixed = autopsy.parse_kalshi_export(head + "A-1,yes,10,44,2025-12-01 23:00:00\nA-2,yes,5,0.61,2025-12-02 23:00:00\n", "legacy.csv")
    assert [f["price_dollars"] for f in mixed["fills"]] == [None, None] and mixed["unknown_unit_rows"] == 2
    assert any("cents or dollars" in w for w in mixed["warnings"])


def test_fills_json_trusts_is_taker_and_picks_the_price_of_the_side():
    for content in (FILLS_JSON, json.dumps(json.loads(FILLS_JSON)["fills"])):          # {"fills": [...]} or the bare list
        p = autopsy.parse_kalshi_export(content, "fills.json")
        f1, f2, f3 = p["fills"]
        assert (p["source_format"], p["row_count"]) == ("fills_json", 3)
        assert (f1["fill_uid"], f1["price_dollars"], f1["fee_dollars"], f1["contracts"], f1["fee_role"]) == ("f1", 0.59, 1.70, 100.0, "taker")
        assert (f2["ticker"], f2["side"], f2["price_dollars"], f2["fee_role"]) == (BOS, "no", 0.41, "maker_zero")
        assert (f3["price_dollars"], f3["contracts"], f3["fee_role"], f3["series"]) == (0.30, 5.0, "maker_fee", "OTHER")   # legacy cents; a maker that paid a fee


def test_a_file_that_is_not_an_export_gives_no_fills_and_says_so():
    for content in ("name,age\nA,3\n", "", "{not json", '{"hello": 1}'):
        p = autopsy.parse_kalshi_export(content, "x.csv")
        assert (p["source_format"], p["fills"], p["row_count"]) == ("unknown", [], 0) and p["warnings"]


def test_a_file_the_readers_choke_on_is_refused_not_crashed_on():
    huge_field = "x" * 1_500_000                                       # one field far past what the CSV reader accepts
    nested = "[" * 100_000                                             # brackets deeper than the JSON reader will follow
    for content in (huge_field, "Ticker,Side\n" + huge_field + ",yes\n", nested, "Ticker,Side\n\x00,yes\n"):
        p = autopsy.parse_kalshi_export(content, "odd.csv")
        assert (p["source_format"], p["fills"]) == ("unknown", []) and p["warnings"]


def test_combo_detection():
    assert autopsy.market_kind("kxmve-anything") == "combo" and autopsy.market_kind("KXNBAGAME-X") == "straight"
    assert autopsy.series_of("KXMLBGAME-26JUL04LADSF-LAD") == "KXMLB" and autopsy.series_of("PRES-2028") == "OTHER"


# ---- the report -----------------------------------------------------------------------------------------------------
def report(store, content, name="x.csv"):
    return autopsy.analyze_batch(store, autopsy.save_batch(store, autopsy.parse_kalshi_export(content, name), name))


def test_fee_bucket_and_the_maker_counterfactual(store):
    r = report(store, ACTIVITY)
    fees = r["fees"]
    assert (fees["total_fills"], fees["taker_fills"], fees["maker_zero_fills"], fees["maker_fee_fills"], fees["unknown_fee_fills"]) == (5, 4, 1, 0, 0)
    assert fees["total_fees_paid"] == A(3.58) and fees["taker_fees_paid"] == A(3.58)       # 1.75 + 0.84 + 0.87 + 0.12
    assert fees["counterfactual_maker_zero_savings"] == A(3.58)
    assert fees["counterfactual_maker_fee_savings"] == A(2.68)                             # less maker fees of 0.44, 0.21, 0.22, 0.03
    assert (fees["early_exit_round_trips"], fees["early_exit_fees"]) == (1, A(0.87))       # the NYR position was sold before it settled
    assert r["summary"]["total_fills"] == 5 and r["summary"]["combo_share"] == A(0.2)
    assert r["batch"]["is_demo"] is False and r["batch"]["filename"] == "x.csv"


def test_combo_split_and_price_bucket_calibration(store):
    r = report(store, ACTIVITY)["combos"]
    assert (r["combo"]["fills"], r["combo"]["volume"], r["combo"]["fees"], r["combo"]["realized_pnl"], r["combo"]["pnl_n"]) == (1, A(2.0), A(0.12), A(-2.12), 1)
    assert (r["straight"]["fills"], r["straight"]["volume"], r["straight"]["fees"]) == (4, A(142.5), A(3.46))
    assert (r["straight"]["realized_pnl"], r["straight"]["pnl_n"]) == (A(98.25), 2)        # two of the four are settled
    rows = {b["bucket"]: b for b in r["calibration"]}
    assert list(rows) == ["Under 10c", "10-19c", "20-29c", "30-49c", "50-69c", "70c+"]
    mid = rows["50-69c"]
    assert (mid["n"], mid["actual_win_rate"], mid["avg_entry_all_in"], mid["fee_drag_pts"]) == (2, 1.0, A(0.50875), A(0.00875))
    assert mid["win_interval"] == {"lo": 0.3424, "hi": 1.0}                                # Wilson 95% for 2 of 2
    # two fills at 50c call for one win and both won; fees 1.75 + 0; P&L 48.25 + 50.00
    assert (mid["expected_wins"], mid["wins"], mid["fees"], mid["realized_pnl"], mid["pnl_n"]) == (A(1.0), 2, A(1.75), A(98.25), 2)
    low = rows["10-19c"]
    assert (low["n"], low["actual_win_rate"], low["win_interval"]) == (0, None, None)   # the combo is not a straight fill
    assert (low["expected_wins"], low["fees"], low["realized_pnl"]) == (None, None, None)                          # an empty bucket is unknown, not zero


def test_a_settlement_between_a_cent_and_99_cents_is_flagged(store):
    r = report(store, POSITIONS_2026)
    an = r["settlement_anomalies"]
    assert an["count"] == 1 and an["items"] == [{"ticker": "KXNFLGAME-26NOV29KCBUF-KC", "payout": 0.5, "fills": 1, "contracts": 100.0}]
    assert "not legal or tax advice" in an["note"]
    assert report(store, ACTIVITY)["settlement_anomalies"]["count"] == 0
    cal = {b["bucket"]: b for b in r["combos"]["calibration"]}
    assert cal["50-69c"]["n"] == 0                                                         # a split is neither a win nor a loss


def test_with_nothing_recorded_every_fill_is_unknown_not_graded(store):
    p = report(store, ACTIVITY)["pinnacle"]
    assert (p["graded_fills"], p["matched_count"], p["unmatched_count"]) == (4, 0, 4)       # the four buys; a sale is not an entry
    assert p["unmatched_reasons"] == {"no_event": 3, "combo": 1} and p["log"] == []
    assert p["clean"]["count"] == 0 and p["picked_off"]["count"] == 0 and p["clean"]["avg_clv"] is None
    assert "Unknown (not recorded)" in p["note"] and "scanning" in p["note"]
    assert report(store, ACTIVITY)["summary"]["picked_off_fills"] is None                  # unknown, never 0


# ---- matching against what Iridium recorded ---------------------------------------------------------------------------
C = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)             # tip-off


def game(store, event_id="ev1", commence=C, environment="live"):
    ev = Event(event_id, "nba", "basketball_nba", "Boston Celtics", "Los Angeles Lakers", commence, environment)
    store.upsert_event(ev)
    return ev


def pinnacle(store, ev, at, home, extra=()):
    """One capture with Pinnacle near `home` for the home side (a 4-point hold, split evenly)."""
    qs = [Quote("pinnacle", "h2h", ev.home, 1.0 / (home + 0.02), None, at, at), Quote("pinnacle", "h2h", ev.away, 1.0 / (1.0 - home + 0.02), None, at, at)]
    store.save_snapshot(Snapshot(ev, at, qs + list(extra)))


def fill(uid, ticker, when, price, fee=0.0, side="yes", action="buy", contracts=100.0):
    return {"fill_uid": uid, "fill_ts": when, "ticker": ticker, "series": autopsy.series_of(ticker), "market_kind": autopsy.market_kind(ticker), "side": side,
            "action": action, "contracts": contracts, "price_dollars": price, "fee_dollars": fee, "fee_role": "unknown", "settled_payout": None, "realized_pnl": None, "raw": {}}


def graded(store, fills):
    bid = autopsy.save_batch(store, {"source_format": "fills_json", "fills": fills, "row_count": len(fills), "skipped_count": 0, "unknown_unit_rows": 0, "warnings": []}, "t.json")
    r = autopsy.analyze_batch(store, bid, Settings())["pinnacle"]
    return r, {x["fill_uid"]: x for x in r["log"]}


def at(h, m):
    return datetime(2026, 11, 30, h, m, tzinfo=timezone.utc)


def test_fills_are_graded_against_the_recorded_pinnacle_path(store):
    ev = game(store)
    for when, home in ((at(17, 0), 0.60), (at(18, 0), 0.60), (at(18, 10), 0.57), (at(19, 55), 0.58)):
        pinnacle(store, ev, when, home)
    r, log = graded(store, [
        fill("A", BOS, "2026-11-30T18:02:00+00:00", 0.59, 1.70),          # Pinnacle fell 3 points in the next 8 minutes
        fill("B", BOS, "2026-11-30T17:30:00+00:00", 0.57),                # a quiet fill under the reference
        fill("C", BOS, "2026-11-30T19:57:00+00:00", 0.62),                # filled at 62c with Pinnacle already at 58%
        fill("D", BOS, "2026-11-30T20:05:00+00:00", 0.55),                # filled five minutes after tip-off
        fill("E", BOS, "2026-11-30T18:30:00+00:00", 0.41, side="no"),     # the other side of the same contract
        fill("F", "KXNBAGAME-26NOV30DENMIA-DEN", "2026-11-30T18:30:00+00:00", 0.50),
        fill("G", BOS, "2026-11-30T18:02:00", 0.59),                      # no time zone on the fill
        fill("H", BOS, "2026-11-30T18:40:00+00:00", 0.60, action="sell"),
    ])
    assert (r["graded_fills"], r["matched_count"], r["unmatched_count"]) == (7, 5, 2)
    assert r["unmatched_reasons"] == {"no_event": 1, "no_timezone": 1}
    a, b, c, d, e = (log[k] for k in "ABCDE")
    assert (a["entry_fair"], a["post_fair"], a["close_fair"]) == (A(0.60, abs=0.01), A(0.57, abs=0.01), A(0.58, abs=0.01))
    assert a["clv"] == A(a["close_fair"] - 0.607, abs=1e-9)               # the close less the all-in cost, 0.59 + 1.70 / 100
    assert (a["picked_off"], a["reasons"]) == (True, ["adverse_after_fill"])
    assert (b["picked_off"], b["post_fair"], b["post_tipoff_snipe"]) == (False, None, False) and b["clv"] == A(b["close_fair"] - 0.57, abs=1e-9)
    assert (c["picked_off"], c["reasons"]) == (True, ["stale_at_fill"])
    assert (d["picked_off"], d["post_tipoff_snipe"], d["reasons"]) == (True, True, ["post_tipoff"])
    assert (e["picked_off"], e["entry_fair"], e["close_fair"]) == (False, A(0.43, abs=0.01), A(0.42, abs=0.01))     # 1 less the home side
    assert (r["clean"]["count"], r["picked_off"]["count"]) == (2, 3)
    assert r["clean"]["avg_clv"] == A((b["clv"] + e["clv"]) / 2) and r["clean"]["clv_n"] == 2
    assert (r["picked_off"]["post_tipoff"], r["picked_off"]["stale_at_fill"], r["picked_off"]["adverse_after_fill"]) == (1, 1, 1)


def test_a_reference_older_than_an_hour_is_not_an_entry_price(store):
    ev = game(store)
    pinnacle(store, ev, at(15, 0), 0.60)
    pinnacle(store, ev, at(19, 55), 0.58)
    _r, log = graded(store, [fill("A", BOS, "2026-11-30T18:02:00+00:00", 0.59)])
    assert (log["A"]["entry_fair"], log["A"]["picked_off"]) == (None, False) and log["A"]["close_fair"] == A(0.58, abs=0.01)


def test_a_stored_contract_id_matches_a_ticker_the_heuristic_cannot_read(store):
    ev = game(store)
    k = Quote("kalshi", "h2h", ev.home, 1 / 0.6, None, at(18, 0), at(18, 0), contract_id="KXODD-123")
    pinnacle(store, ev, at(18, 0), 0.60, extra=[k])
    r, log = graded(store, [fill("A", "KXODD-123", "2026-11-30T18:02:00+00:00", 0.59)])
    assert r["matched_count"] == 1 and log["A"]["event_id"] == "ev1"


def test_two_games_the_ticker_could_mean_are_never_guessed_between(store):
    for eid, start in (("ev1", C), ("ev2", C + timedelta(hours=3))):       # a doubleheader: same teams, same day
        pinnacle(store, game(store, eid, start), at(18, 0), 0.60)
    r, _log = graded(store, [fill("A", BOS, "2026-11-30T18:02:00+00:00", 0.59)])
    assert (r["matched_count"], r["unmatched_reasons"]) == (0, {"ambiguous": 1})


def test_demo_games_never_grade_a_real_fill(store):
    pinnacle(store, game(store, "demo-ev", environment="demo"), at(18, 0), 0.60)
    r, _log = graded(store, [fill("A", BOS, "2026-11-30T18:02:00+00:00", 0.59)])
    assert r["unmatched_reasons"] == {"no_event": 1}


# ---- the labelled demo ------------------------------------------------------------------------------------------------
def test_the_demo_batch_is_labelled_seeded_once_and_shows_all_four_buckets(store):
    live = autopsy.save_batch(store, autopsy.parse_kalshi_export(ACTIVITY, "mine.csv"), "mine.csv")
    bid = autopsy.seed_demo_autopsy(store)
    assert autopsy.seed_demo_autopsy(store) == bid != live                                 # asking twice loads it once
    rows = {b["id"]: b for b in autopsy.list_batches(store)}
    assert (rows[bid]["is_demo"], rows[live]["is_demo"], rows[bid]["row_count"]) == (True, False, 24)
    r = autopsy.analyze_batch(store, bid)
    assert r["batch"]["is_demo"] is True and r["batch"]["label"] == "DEMO DATA"
    assert r["fees"]["total_fills"] == 24 and r["fees"]["taker_fills"] > r["fees"]["maker_zero_fills"] > 0 and r["fees"]["taker_fees_paid"] > 0
    assert r["fees"]["early_exit_round_trips"] == 1
    assert (r["combos"]["combo"]["fills"], r["combos"]["combo"]["pnl_n"]) == (3, 3) and r["combos"]["combo"]["realized_pnl"] < 0
    assert r["settlement_anomalies"]["count"] == 1 and r["settlement_anomalies"]["items"][0]["payout"] == 0.5
    p = r["pinnacle"]
    assert (p["picked_off"]["count"], p["unmatched_count"]) == (4, 3)                      # the three combos have no single game behind them
    assert p["picked_off"]["post_tipoff"] == 2 and p["clean"]["count"] > 0 and p["clean"]["avg_clv"] is not None
    assert store.query("SELECT COUNT(*) FROM events")[0][0] == 0 and store.query("SELECT COUNT(*) FROM quotes")[0][0] == 0   # the demo writes no games and no prices


def test_a_fill_after_the_start_has_no_clv_and_clv_splits_into_gap_and_drift():
    from datetime import datetime, timedelta, timezone
    from iridium.engine.autopsy import _grade
    start = datetime(2026, 11, 20, 23, 0, tzinfo=timezone.utc)
    ref = {"event_id": "e", "commence": start, "path": [(start - timedelta(minutes=90), 0.50), (start - timedelta(minutes=50), 0.47), (start - timedelta(minutes=5), 0.46)]}
    fill = lambda mins: {"fill_uid": "u", "ticker": "T", "side": "yes", "fill_ts": (start - timedelta(minutes=mins)).isoformat(), "contracts": 100.0,
                         "price_dollars": 0.48, "fee_dollars": 0.0, "fee_role": "maker_zero", "realized_pnl": None}
    g = _grade(fill(60), ref)
    assert abs(g["gap"] - 0.02) < 1e-9 and abs(g["drift"] + 0.04) < 1e-9 and abs(g["markout"] + 0.03) < 1e-9
    assert abs(g["clv"] - (g["gap"] + g["drift"])) < 1e-9          # the identity the screen states
    late = _grade(fill(-6), ref)
    assert late["clv"] is None and late["drift"] is None and late["post_tipoff_snipe"] and "post_tipoff" in late["reasons"]


def test_the_report_groups_gap_and_drift_by_order_role():
    import pathlib
    js = (pathlib.Path(__file__).resolve().parents[1] / "dashboard" / "static" / "js" / "pages" / "autopsy.js").read_text(encoding="utf-8")
    assert "by_role" in js and "Drift To Close" in js and "No Close" in js


def test_the_role_table_rises_once_per_report_and_never_shows_a_figure_it_did_not_compute():
    import pathlib
    static = pathlib.Path(__file__).resolve().parents[1] / "dashboard" / "static" / "js"
    motion, page, app = ((static / n).read_text(encoding="utf-8") for n in ("motion.js", "pages/autopsy.js", "app.js"))
    assert "export function countRows(root, key)" in motion and "if (!live()) return;" in motion.split("export function countRows")[1].split("export ")[0]
    assert 'class="xa-roles"' in page and "countRows(roles," in page and 'if (page !== "autopsy") countRows(null)' in app


def test_the_cost_bridge_is_reference_value_less_price_less_fees_over_fills_with_all_three_known(store):
    ev = game(store)
    for when in (at(17, 0), at(18, 0)):
        pinnacle(store, ev, when, 0.60)
    r, log = graded(store, [
        fill("A", BOS, "2026-11-30T17:30:00+00:00", 0.57, 1.75),                  # 100 contracts: paid 57.00, fee 1.75
        fill("B", BOS, "2026-11-30T17:40:00+00:00", 0.58, 0.0, contracts=50.0),   # 50 contracts: paid 29.00, no fee
        fill("C", BOS, "2026-11-30T17:45:00+00:00", 0.58, None)])                 # fee unknown: left out, never counted as free
    b, ref = r["bridge"], 100 * log["A"]["entry_fair"] + 50 * log["B"]["entry_fair"]
    assert (b["n"], b["entries"]) == (2, 3) and log["A"]["entry_fair"] == A(0.60, abs=0.005)
    assert (b["reference_value"], b["price_paid"], b["fees"]) == (A(ref, abs=0.01), A(86.00), A(1.75))
    assert b["edge_before_fees"] == A(ref - 86.00, abs=0.01) and b["net_after_fees"] == A(ref - 87.75, abs=0.01)
    assert "not the result" in b["note"]


def test_the_cost_bridge_is_unknown_when_nothing_is_matched(store):
    b = report(store, ACTIVITY)["pinnacle"]["bridge"]
    assert b["n"] == 0 and b["reference_value"] is None and b["net_after_fees"] is None
