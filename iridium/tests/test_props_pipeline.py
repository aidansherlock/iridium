"""Phase 3 judge: props in the quote pipeline. Three sweeps of one game (24 h, 2 h and 5 min before the start) are
replayed through the real ingest path into `prop_quotes`, with a journal prop bet, and the answers are checked by hand.

Clocks: every stored quote has the book's clock (or an explicit NULL: never "now") and Iridium's capture clock.
The base payload is the synthetic fixture; each sweep keeps the fixture's price ages (1 min, 45 min, 3 h) unless it says so.
"""
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import proppipe as pp
from iridium.engine import research
from iridium.journal import Journal
from iridium.models import Event, parse_iso
from iridium.stats import props as props_mod

FIX = Path(__file__).parent / "fixtures"
BASE = json.loads((FIX / "synthetic_nfl_event_props.json").read_text(encoding="utf-8"))
BASE_CAPTURED = parse_iso(json.loads((FIX / "synthetic_nfl_event_props.meta.json").read_text(encoding="utf-8"))["captured_ts"])
COMMENCE = parse_iso(BASE["commence_time"])
T24, T2, T5 = COMMENCE - timedelta(hours=24), COMMENCE - timedelta(hours=2), COMMENCE - timedelta(minutes=5)
HALE = "Marcus Hale"


def sweep(captured, lines, lag_min=None, strip_clock=()):
    """The fixture re-timed to `captured`, with Hale's passing-yards line and prices per book: {book: (line, over, under)}."""
    d = copy.deepcopy(BASE)
    for bm in d["bookmakers"]:
        for m in bm["markets"]:
            lag = (BASE_CAPTURED - parse_iso(m["last_update"])) if lag_min is None else timedelta(minutes=lag_min[bm["key"]] if bm["key"] in lag_min else 1)
            m["last_update"] = (captured - lag).strftime("%Y-%m-%dT%H:%M:%SZ")
            if bm["key"] in strip_clock:
                del m["last_update"]
            if m["key"] == "player_pass_yds" and bm["key"] in lines:
                line, over, under = lines[bm["key"]]
                m["outcomes"] = [o for o in m["outcomes"] if o["description"] != HALE] + [{"name": "Over", "description": HALE, "price": over, "point": line},
                                                                                            {"name": "Under", "description": HALE, "price": under, "point": line}]
    return d


S1 = sweep(T24, {"draftkings": (247.5, 1.91, 1.91), "fanduel": (247.5, 1.91, 1.91), "betmgm": (245.5, 1.87, 1.91)}, strip_clock=("betmgm",))
S2 = sweep(T2, {"draftkings": (249.5, 1.87, 1.95), "fanduel": (249.5, 1.91, 1.91), "betmgm": (247.5, 1.87, 1.91)})
S3 = sweep(T5, {"draftkings": (249.5, 1.80, 2.02), "fanduel": (249.5, 1.83, 2.00), "betmgm": (249.5, 1.85, 1.97)}, lag_min={"draftkings": 1, "fanduel": 2, "betmgm": 3})


@pytest.fixture
def world(tmp_path):
    s = Settings(db_path=tmp_path / "p.sqlite", odds_api_key="test-key-not-real", devig_method="multiplicative", license_mode="personal")
    store = Store(s.db_path)
    ev = Event(BASE["id"], "nfl", "americanfootball_nfl", BASE["home_team"], BASE["away_team"], COMMENCE, "live")
    store.upsert_event(ev)
    return s, store, ev


def ingest(world, payload, at, sid):
    s, store, ev = world
    return pp.ingest(store, s, ev, payload, at, sid)


def hale_pass(markets):
    return next(r for r in markets["player_pass_yds"] if r["player"] == HALE)


def test_every_stored_row_has_both_clocks_and_nothing_is_dropped_silently(world):
    _s, store, _ev = world
    out = ingest(world, S1, T24, "s1")
    n_outcomes = sum(len(m["outcomes"]) for bm in S1["bookmakers"] for m in bm["markets"])
    assert out["rows"] + sum(out["dropped"].values()) == n_outcomes and out["rows"] > 0          # every outcome is stored or counted under a reason
    rows = [dict(r) for r in store.query("SELECT * FROM prop_quotes")]
    assert len(rows) == out["rows"]
    for r in rows:
        assert parse_iso(r["captured_ts"]) == T24 and r["ingested_ts"] and r["sweep_id"] == "s1"
        assert r["source_ts"] is None or parse_iso(r["source_ts"]) < T24                         # the book's clock, never ours
    assert {r["book"] for r in rows if r["source_ts"] is None} == {"betmgm"}                   # no clock from the feed stays an explicit NULL
    assert all(r["player_id"] for r in rows if r["entity"] == "player") and out["unbound"] == []
    assert ingest(world, S1, T24, "s1")["rows"] == out["rows"] and len(store.query("SELECT 1 FROM prop_quotes")) == out["rows"]      # replaying a sweep changes nothing
    assert all(r["verification"] == "indicative" for r in rows if r["book"] == "kalshi") and all(r["verification"] == "feed" for r in rows if r["book"] in ("draftkings", "novig"))


def test_the_three_hour_old_price_is_expired_and_never_the_best_price(world):
    s, store, ev = world
    ingest(world, S1, T24, "s1")
    ingest(world, S2, T2, "s2")
    markets = pp.research_markets(store, ev.id)
    props_mod.annotate_freshness(markets, T2, s, 120.0)
    row = hale_pass(markets)
    status = {q["book"]: q["freshness"]["status"] for h in [row] + row["alts"] for side in ("over", "under") for q in h[side]}
    assert status == {"draftkings": "fresh", "fanduel": "stale", "betmgm": "expired"}
    assert row["line"] == 249.5 and row["best_over"]["book"] == "draftkings" and row["best_over"]["decimal"] == 1.87      # FanDuel pays more (1.91) but is stale
    assert {x["book"] for x in row["best_skipped"]} == {"fanduel"} and row["player_id"]
    q = row["best_over"]
    assert parse_iso(q["source_ts"]) == T2 - timedelta(minutes=1) and parse_iso(q["captured_ts"]) == T2                   # two clocks on the price shown


def test_history_returns_the_line_moves_in_order_per_book(world):
    _s, store, ev = world
    for payload, at, sid in ((S1, T24, "s1"), (S2, T2, "s2"), (S3, T5, "s3")):
        ingest(world, payload, at, sid)
    pid = store.query("SELECT player_id FROM prop_quotes WHERE participant=? LIMIT 1", (HALE,))[0][0]
    h = pp.history(store, ev.id, pid, "player_pass_yds")
    dk = [(x["point"], x["decimal"], x["change"]) for x in h["books"]["draftkings"] if x["outcome"] == "over"]
    assert dk == [(247.5, 1.91, "open"), (249.5, 1.87, "line"), (249.5, 1.80, "price")]
    mgm = [(x["point"], x["decimal"]) for x in h["books"]["betmgm"] if x["outcome"] == "under"]
    assert mgm == [(245.5, 1.91), (247.5, 1.91), (249.5, 1.97)]
    assert [parse_iso(x["captured_ts"]) for x in h["books"]["draftkings"] if x["outcome"] == "over"] == [T24, T2, T5]
    assert h["player_id"] == pid and h["latest_ts"] == T5.isoformat()


def test_the_close_is_the_last_sweep_before_the_start_and_bet_clv_matches_a_hand_calculation(world):
    s, store, ev = world
    for payload, at, sid in ((S1, T24, "s1"), (S2, T2, "s2"), (S3, T5, "s3")):
        ingest(world, payload, at, sid)
    j = Journal(store)
    bet = j.add({"market": "prop", "side": "Over", "point": 249.5, "odds_decimal": 2.05, "stake": 10, "event_id": ev.id, "prop_player": HALE, "prop_stat": "PASS_YDS", "environment": "live"})
    off = j.add({"market": "prop", "side": "Over", "point": 251.5, "odds_decimal": 2.20, "stake": 10, "event_id": ev.id, "prop_player": HALE, "prop_stat": "PASS_YDS", "environment": "live"})
    rows = {r["id"]: {**r, "placed_at": T24.isoformat()} for r in j.entries(limit=10)}       # both bets were made a day out; the close came after
    got = research.qualified_close(store, rows[bet["id"]], s.close_window_min, s.devig_method)
    assert research.qualified_close(store, {**rows[bet["id"]], "placed_at": ev.commence.isoformat()}, s.close_window_min, s.devig_method)["reasons"] == ["close_before_bet"]
    # by hand: no Pinnacle and no exchange quotes this market, three soft books quote both sides at 249.5 in the T-5 min sweep
    fair = [(1 / o) / (1 / o + 1 / u) for o, u in ((1.80, 2.02), (1.83, 2.00), (1.85, 1.97))]
    want = sum(fair) / 3 - 1 / 2.05
    assert got["status"] == "qualified" and got["clv_raw"] == pytest.approx(want, abs=1e-9) and got["close_fair_raw"] == pytest.approx(sum(fair) / 3, abs=1e-9)
    assert got["close_ts"] == T5.isoformat() and got["close_sweep"] == "s3" and got["line"] == 249.5 and got["beat_close"] is (want > 0)
    assert "consensus of 3 books" in got["reference_source"] and got["player_id"]
    miss = research.qualified_close(store, rows[off["id"]], s.close_window_min, s.devig_method)
    assert miss["status"] == "unavailable" and miss["reasons"] == ["no_close_at_line"] and "249.5" in miss["note"]
    # a close that is too old is not a close
    far = research.qualified_close(store, rows[bet["id"]], 3.0, s.devig_method)
    assert far["status"] == "unavailable" and far["reasons"] == ["outside_close_window"]


def test_display_only_fair_price_names_its_source_and_never_uses_a_stale_quote(world):
    s, store, ev = world
    ingest(world, S3, T5, "s3")
    markets = pp.research_markets(store, ev.id)
    props_mod.annotate_freshness(markets, T5, s, 5.0)
    pp.add_fair_prices(markets, s)
    row = hale_pass(markets)
    fair = [(1 / o) / (1 / o + 1 / u) for o, u in ((1.80, 2.02), (1.83, 2.00), (1.85, 1.97))]
    assert row["fair"]["over"] == pytest.approx(sum(fair) / 3, abs=1e-9) and row["fair"]["under"] == pytest.approx(1 - sum(fair) / 3, abs=1e-9)
    assert row["fair"]["source"] == "consensus of 3 books (BetMGM, DraftKings, FanDuel), vig removed" and "stake" not in row["fair"]
    assert row["edge"]["over"] == pytest.approx(sum(fair) / 3 - 1 / row["best_over"]["decimal"], abs=1e-9)
    stale = pp.research_markets(store, ev.id)
    props_mod.annotate_freshness(stale, T5 + timedelta(minutes=30), s, -25.0)                   # after the start nothing pregame is current
    pp.add_fair_prices(stale, s)
    assert hale_pass(stale).get("fair") is None and "no fresh" in hale_pass(stale)["fair_note"]
    off = Settings(db_path=s.db_path, odds_api_key="k", license_mode="commercial")
    assert pp.pricing_mode(off) == "off" and pp.pricing_mode(s) == "display" and pp.pricing_mode(object()) == "display"
    plain = pp.research_markets(store, ev.id)
    props_mod.annotate_freshness(plain, T5, off, 5.0)
    pp.add_fair_prices(plain, off)
    assert "fair" not in hale_pass(plain)


def test_measured_staleness_is_reported_per_book(world):
    _s, store, _ev = world
    ingest(world, S2, T2, "s2")
    st = pp.staleness(store, now=T2)
    assert st["n"] > 0 and st["p50_s"] <= st["p90_s"] <= 180 * 60
    by = st["by_book"]
    assert by["draftkings"]["p50_s"] == 60 and by["fanduel"]["p50_s"] == 45 * 60 and by["betmgm"]["p90_s"] == 180 * 60
    assert "passing" in st["by_family"] or "player_pass_yds" in st["by_family"]


# ------------------------------------------------------------------ the screens read the table, not a 12-hour blob
def test_the_research_route_reads_the_latest_sweep_and_the_history_route_its_moves(world, tmp_path):
    from iridium.dashboard.server import create_app
    s, _store, ev = world
    app = create_app(s)
    for payload, at, sid in ((S1, T24, "s1"), (S2, T2, "s2"), (S3, T5, "s3")):
        pp.ingest(app.store, s, ev, payload, at, sid)
    c = app.client()
    got = c.get(f"/api/props/{ev.id}").json()
    assert got["cached"] is True and got["source"] == "live" and got["sweeps"] == 3 and got["fetched"] == T5.isoformat() and got["pricing"] == "display"
    row = next(r for r in got["markets"]["player_pass_yds"] if r["player"] == HALE)
    overs = [q for h in [row] + row["alts"] for q in h["over"] if q["market_key"] == "player_pass_yds"]
    assert {q["line"] for q in overs} == {249.5} and len(overs) == 3 and all(q["freshness"]["status"] for q in overs)   # the T-5 min sweep, a freshness status on every price
    assert app.store.query("SELECT COUNT(*) FROM stats_cache WHERE key LIKE 'props:%'")[0][0] == 0                   # no props blob is written any more
    h = c.get(f"/api/props/{ev.id}/history?player_id={row['player_id']}&market_key=player_pass_yds").json()
    assert [x["point"] for x in h["books"]["draftkings"] if x["outcome"] == "over"] == [247.5, 249.5, 249.5]
    assert c.get(f"/api/props/{ev.id}/history").status_code == 400


def test_demo_props_go_through_the_same_table_and_touch_no_network(tmp_path, monkeypatch):
    import urllib.request
    from iridium.engine.scan import run_scan

    def no_network(*a, **k):
        raise AssertionError("demo mode touched the network")
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    s = Settings(db_path=tmp_path / "demo.sqlite", odds_api_key="", sports=["nba"], prop_daily_credits=300)
    store = Store(s.db_path)
    res = run_scan(s, store, mode="demo", settle=False)
    ev = res.events[0].event
    n = store.query("SELECT COUNT(*) FROM prop_quotes WHERE event_id=? AND environment='demo'", (ev.id,))[0][0]
    assert n > 0 and res.events[0].props["source"] == "demo" and res.events[0].props["rows"] > 0
    assert store.query("SELECT COUNT(*) FROM prop_quotes WHERE source_ts IS NOT NULL AND outcome IN ('over','under')")[0][0] == 0      # the demo Over/Under generator carries no book clock: never shown as fresh
    assert store.query("SELECT COUNT(*) FROM players WHERE league NOT LIKE 'demo:%'")[0][0] == 0                     # demo names never enter the real crosswalk
    assert pp.auto_sweep(store, s)["ran"] is False                                                                    # no key: the budgeted sweep does nothing
    assert pp.staleness(store)["n"] == 0


def test_the_budgeted_auto_sweep_stores_rows_and_stays_inside_its_budget(world):
    from iridium.data.odds_api import OddsAPI
    from iridium.models import utcnow
    from iridium.tests.test_prop_credits import ChargingHttp
    s, store, _ev = world
    s.prop_daily_credits, s.sports = 30, ["nfl"]
    soon = Event("auto-1", "nfl", "americanfootball_nfl", BASE["home_team"], BASE["away_team"], utcnow() + timedelta(hours=2), "live")
    store.upsert_event(soon)
    http = ChargingHttp(remaining=5000)
    store.meta_set("crosswalk_seed:nfl", utcnow().isoformat())          # no licensed table in this test: names grow from the feed
    out = pp.auto_sweep(store, s, api=OddsAPI(s.odds_api_key, http=http))
    assert out["ran"] is True and out["actual"] <= 30 and len(http.calls) == 1
    assert store.query("SELECT COUNT(*) FROM prop_quotes WHERE event_id='auto-1'")[0][0] > 0
    s.prop_daily_credits = 0
    assert pp.auto_sweep(store, s, api=OddsAPI(s.odds_api_key, http=http))["ran"] is False and len(http.calls) == 1


def test_health_reports_measured_staleness_dropped_rows_and_unmatched_players(world):
    from iridium.dashboard.server import create_app
    from iridium.models import utcnow
    s, _store, ev = world
    app = create_app(s)
    now = utcnow().replace(microsecond=0)          # the feed's clocks are whole seconds
    live = sweep(now, {"draftkings": (249.5, 1.87, 1.95)})
    out = pp.ingest(app.store, s, ev, live, now, "h1")
    h = app.client().get("/api/health").json()["props"]
    assert h["staleness"]["n"] > 0 and h["staleness"]["by_book"]["draftkings"]["p50_s"] == 60 and h["staleness"]["p50_s"] <= h["staleness"]["p90_s"]
    assert h["dropped"] == out["dropped"] and h["crosswalk"]["unmatched"] == 0 and h["crosswalk"]["players"] > 0 and h["pricing"] == "display"
