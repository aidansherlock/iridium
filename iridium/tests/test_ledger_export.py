"""IRI-69: the opt-in export of a tester's paper orders, for the pre-registered CLV test.

Written before the code. The field list is fixed by docs/prereg/CLV_PREREGISTRATION_2026-11-21.md section 9; the
behaviour is specified in docs/LEDGER_EXPORT.md. Do not loosen these tests to make a change pass: off-by-default and
"raw prices, every live row, nothing personal" are promises made to testers and to whoever audits the result."""
import json
import re
import uuid
from datetime import timedelta

import pytest

from iridium import cli
from iridium.config import Settings
from iridium.core.ev import kalshi_fee
from iridium.data.store import Store
from iridium.engine import ledger_export as lx
from iridium.engine import paper
from iridium.models import Event, Pick, Quote, Snapshot, VenuePrice, utcnow

PREREG_FIELDS = [
    "schema_version", "install_id", "app_version", "build", "policy_version", "entry_policy", "order_id", "decision_id",
    "sport", "league", "event_id", "home", "away", "commence_at_open", "commence_latest", "market", "side", "point",
    "selection_key", "open_ts", "quote_source_ts", "quote_captured_ts", "venue", "venue_kind", "open_price_raw",
    "contracts", "fee_rate", "fee_multiplier", "venue_fee", "open_decimal_effective", "stake", "fair_prob_at_open",
    "fair_source", "model_prob", "ev", "pin_open_prices", "pin_close_prices", "pin_close_fetch_ts", "pin_close_source_ts",
    "result", "result_version", "settled_at", "home_score", "away_score", "exported_at",
]
ISO_UTC = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?\+00:00$")
HOME, AWAY = "Kansas City Chiefs", "Buffalo Bills"


def pin(ev, ts, home_dec, away_dec, src=None):
    q = [Quote("pinnacle", "h2h", HOME, home_dec, None, src or ts, ts), Quote("pinnacle", "h2h", AWAY, away_dec, None, src or ts, ts),
         Quote("pinnacle", "spreads", HOME, 1.95, -3.0, src or ts, ts), Quote("pinnacle", "spreads", AWAY, 1.95, 3.0, src or ts, ts)]
    return Snapshot(ev, ts, q)


def pick(ev, market, side, point, vp, stake, decision_id, model_prob=0.56):
    return Pick(event=ev, market=market, side=side, point=point, fair_prob=0.53, fair_source="pinnacle", best_venue=vp, ev=0.03, edge=0.02,
                kelly_pct=0.01, stake=stake, tier="A", confluence=60.0, psr=1.0, families=["pinnacle"], signals=[], explanation=[],
                model_prob=model_prob, eligibility="eligible", decision_id=decision_id)


def decision(store, ev, market, side, point, venue, dec, env="live"):
    return store.save_decision(1, env, ev.sport, ev.id, f"{ev.id}|{market}|{side}", market, side, point, "A", "eligible", [], 60.0, 1.0,
                               0.53, "pinnacle", 0.56, 0.03, venue, dec, None, None, 0.01, 10.0, "decision-policy/3", {}, run_id=env)


@pytest.fixture
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    store = Store(s.db_path)
    now = utcnow()
    start = now + timedelta(hours=2)
    ev = Event("oddsapi-nfl-1", "nfl", "americanfootball_nfl", HOME, AWAY, start, "live")
    store.save_snapshot(pin(ev, now - timedelta(minutes=10), 1.80, 2.10))                    # the open reference
    store.save_snapshot(pin(ev, start - timedelta(minutes=50), 1.75, 2.18))
    store.save_snapshot(pin(ev, start - timedelta(minutes=5), 1.70, 2.25, src=start - timedelta(minutes=7)))   # the close
    store.save_snapshot(pin(ev, start + timedelta(minutes=10), 1.30, 3.60))                  # in play: never the close
    # a sportsbook order on the moneyline and a Kalshi order on the other side
    sb = VenuePrice("draftkings", 1.91, None, 0.0, source_ts=now - timedelta(minutes=2), captured_ts=now - timedelta(minutes=1))
    fee = kalshi_fee(0.48, 20, 0.07, 1.0)
    kx = VenuePrice("kalshi", 1.0 / (0.48 + fee / 20), 0.48, fee, "KXNFLGAME-X", None, now - timedelta(minutes=3), now - timedelta(minutes=1),
                    fill_qty=20.0, fee_rate=0.07, verification="book_read")
    d1 = decision(store, ev, "h2h", HOME, None, "draftkings", 1.91)
    d2 = decision(store, ev, "h2h", AWAY, None, "kalshi", kx.decimal)
    n = paper.place_from_board(store, "live", "live", 1, [pick(ev, "h2h", HOME, None, sb, 10.0, d1), pick(ev, "h2h", AWAY, None, kx, 9.9, d2)],
                               "decision-policy/3", settings=s)
    assert n == 2
    # rows that must never be exported: demo and replay
    dev = Event("demo-nfl-1", "nfl", "americanfootball_nfl", HOME, AWAY, start, "demo")
    store.upsert_event(dev)
    paper.place_from_board(store, "demo", "demo", 2, [pick(dev, "h2h", HOME, None, sb, 10.0, None)], "decision-policy/3", settings=s)
    paper.place_from_board(store, "replay", "sim-1", None, [pick(ev, "h2h", HOME, None, sb, 10.0, None)], "decision-policy/3+replay", settings=s)
    return s, store, ev, now, start, fee


def rows_of(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def export_files(s):
    d = s.db_path.parent / "exports"
    return sorted(d.glob("*.jsonl")) if d.exists() else []


# ------------------------------------------------------------------ the contract with the pre-registration
def test_field_list_is_the_preregistered_one():
    assert list(lx.FIELDS) == PREREG_FIELDS
    assert lx.SCHEMA == "prereg-1"


# ------------------------------------------------------------------ consent
def test_off_by_default_nothing_written_and_no_install_id(desk):
    s, store, *_ = desk
    st = lx.consent_status(store)
    assert st["consent"] is False
    assert st["install_id"] is None
    r = lx.export(store, s)
    assert r["status"] == "consent_off" and r.get("path") is None
    assert lx.maybe_export_weekly(store, s) is None
    assert export_files(s) == []
    assert store.meta_get("install_id") is None                     # no identifier exists until the tester agrees


def test_consent_on_makes_one_random_install_id_and_records_when(desk):
    _s, store, *_ = desk
    a = lx.set_consent(store, True)
    assert a["consent"] is True and ISO_UTC.match(a["consent_at"])
    uid = a["install_id"]
    assert str(uuid.UUID(uid)) == uid and uuid.UUID(uid).version == 4
    lx.set_consent(store, False)
    b = lx.set_consent(store, True)
    assert b["install_id"] == uid                                    # made once per install, never re-rolled


def test_withdrawing_consent_stops_future_exports(desk):
    s, store, *_ = desk
    lx.set_consent(store, True)
    assert lx.export(store, s)["status"] == "written"
    lx.set_consent(store, False)
    assert lx.export(store, s)["status"] == "consent_off"
    assert lx.maybe_export_weekly(store, s, now=utcnow() + timedelta(days=30)) is None
    assert len(export_files(s)) == 1


# ------------------------------------------------------------------ the rows
def test_every_live_order_exported_with_exact_fields_and_nothing_personal(desk):
    s, store, ev, *_ = desk
    lx.set_consent(store, True)
    r = lx.export(store, s)
    rows = rows_of(r["path"])
    assert r["rows"] == 2 and len(rows) == 2                         # demo and replay rows never leave
    for row in rows:
        assert list(row.keys()) == PREREG_FIELDS
        assert row["schema_version"] == "prereg-1"
        assert row["install_id"] == store.meta_get("install_id")
        assert row["event_id"] == ev.id and row["league"] == "americanfootball_nfl" and row["home"] == HOME and row["away"] == AWAY
        assert row["result"] is None and row["settled_at"] is None   # open, unsettled orders are exported too
        assert row["build"].startswith("src-") and len(row["build"]) == 16
        assert row["app_version"]
    text = open(r["path"], encoding="utf-8").read().lower()
    for word in ("bankroll", "profit", "api_key", "email", "journal"):
        assert word not in text


def test_timestamps_are_utc_iso(desk):
    s, store, *_ = desk
    lx.set_consent(store, True)
    for row in rows_of(lx.export(store, s)["path"]):
        for k in ("open_ts", "commence_at_open", "commence_latest", "quote_source_ts", "quote_captured_ts", "pin_close_fetch_ts", "pin_close_source_ts", "exported_at"):
            assert row[k] is not None and ISO_UTC.match(row[k]), (k, row[k])
        for p in row["pin_open_prices"] + row["pin_close_prices"]:
            assert ISO_UTC.match(p["captured_ts"])


def test_sportsbook_row_has_raw_price_and_zero_fee(desk):
    s, store, *_ = desk
    lx.set_consent(store, True)
    row = next(x for x in rows_of(lx.export(store, s)["path"]) if x["venue"] == "draftkings")
    assert row["venue_kind"] == "sportsbook"
    assert row["open_price_raw"] == 1.91 and row["open_decimal_effective"] == 1.91
    assert row["venue_fee"] == 0 and row["fee_rate"] == 0 and row["contracts"] is None
    assert row["stake"] == 10.0
    assert row["fair_prob_at_open"] == 0.53 and row["fair_source"] == "pinnacle" and row["model_prob"] == 0.56 and row["ev"] == 0.03


def test_prediction_row_carries_the_fee_inputs_and_they_reproduce_the_fee(desk):
    s, store, _ev, _now, _start, fee = desk
    lx.set_consent(store, True)
    row = next(x for x in rows_of(lx.export(store, s)["path"]) if x["venue"] == "kalshi")
    assert row["venue_kind"] == "prediction"
    assert row["open_price_raw"] == 0.48 and row["contracts"] == 20.0
    assert row["fee_rate"] == 0.07 and row["fee_multiplier"] == 1.0
    assert row["venue_fee"] == fee
    assert row["venue_fee"] == kalshi_fee(row["open_price_raw"], row["contracts"], row["fee_rate"], row["fee_multiplier"])
    assert row["open_decimal_effective"] == pytest.approx(1.0 / (0.48 + fee / 20))   # the app's own fee-inclusive figure, for cross-checking


def test_kalshi_default_rate_is_recorded_when_the_market_published_none(desk):
    s, store, ev, now, *_ = desk
    vp = VenuePrice("kalshi", 1.0 / 0.41, 0.40, kalshi_fee(0.40, 10, s.kalshi_fee_rate), "KX", None, now, now, fill_qty=10.0, fee_rate=None)
    paper.place_from_board(store, "live", "live", 3, [pick(ev, "spreads", HOME, -3.0, vp, 4.0, None)], "decision-policy/3", settings=s)
    lx.set_consent(store, True)
    row = next(x for x in rows_of(lx.export(store, s)["path"]) if x["market"] == "spreads")
    assert row["fee_rate"] == s.kalshi_fee_rate                      # the rate the fee was actually computed at, not null
    assert row["venue_fee"] == kalshi_fee(0.40, 10, s.kalshi_fee_rate)


def test_pinnacle_open_and_close_are_raw_prices_for_every_outcome(desk):
    s, store, ev, now, start, _fee = desk
    lx.set_consent(store, True)
    row = next(x for x in rows_of(lx.export(store, s)["path"]) if x["side"] == HOME)
    close = {p["outcome"]: p for p in row["pin_close_prices"]}
    assert set(close) == {HOME, AWAY}                                # only the order's market, every outcome of it
    assert close[HOME]["decimal"] == 1.70 and close[AWAY]["decimal"] == 2.25   # raw, not devigged, and never the in-play snapshot
    assert row["pin_close_fetch_ts"] == (start - timedelta(minutes=5)).isoformat()
    assert row["pin_close_source_ts"] == (start - timedelta(minutes=7)).isoformat()
    opn = {p["outcome"]: p for p in row["pin_open_prices"]}
    assert opn[HOME]["decimal"] == 1.80 and opn[AWAY]["decimal"] == 2.10       # the latest Pinnacle fetch at or before the open
    assert opn[HOME]["captured_ts"] == (now - timedelta(minutes=10)).isoformat()


def test_no_pinnacle_close_is_null_not_guessed(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    store = Store(s.db_path)
    now = utcnow()
    ev = Event("oddsapi-nba-1", "nba", "basketball_nba", "A", "B", now + timedelta(hours=3), "live")
    store.upsert_event(ev)
    vp = VenuePrice("fanduel", 2.05, None, 0.0, source_ts=now, captured_ts=now)
    paper.place_from_board(store, "live", "live", 1, [pick(ev, "h2h", "A", None, vp, 5.0, None)], "p", settings=s)
    lx.set_consent(store, True)
    row = rows_of(lx.export(store, s)["path"])[0]
    assert row["pin_open_prices"] == [] and row["pin_close_prices"] == []
    assert row["pin_close_fetch_ts"] is None and row["pin_close_source_ts"] is None
    assert row["fair_prob_at_open"] is None and row["model_prob"] is None    # no decision linked: null, never invented


def test_a_moved_game_keeps_its_start_at_open(desk):
    s, store, ev, _now, start, _fee = desk
    moved = Event(ev.id, ev.sport, ev.league, ev.home, ev.away, start + timedelta(days=2), "live")
    store.upsert_event(moved)
    lx.set_consent(store, True)
    row = rows_of(lx.export(store, s)["path"])[0]
    assert row["commence_at_open"] == start.isoformat()
    assert row["commence_latest"] == (start + timedelta(days=2)).isoformat()


def test_settled_rows_carry_the_grade_and_score(desk):
    s, store, ev, *_ = desk
    store.save_result(ev.id, 27, 20)
    paper.settle(store, "live")
    lx.set_consent(store, True)
    rows = {x["side"]: x for x in rows_of(lx.export(store, s)["path"])}
    assert rows[HOME]["result"] == "WIN" and rows[AWAY]["result"] == "LOSS"
    assert rows[HOME]["result_version"] == 1 and rows[HOME]["home_score"] == 27 and rows[HOME]["away_score"] == 20
    assert ISO_UTC.match(rows[HOME]["settled_at"])


def test_orders_opened_before_this_release_export_with_nulls_not_guesses(desk):
    s, store, *_ = desk
    store.execute("DROP TRIGGER seal_paper_orders_update")      # an order from before these columns existed: only a test may lift the seal to imitate one
    store.execute("UPDATE paper_orders SET open_price_raw=NULL, contracts=NULL, fee_rate=NULL, fee_multiplier=NULL, venue_fee=NULL, commence_at_open=NULL")
    lx.set_consent(store, True)
    for row in rows_of(lx.export(store, s)["path"]):
        assert row["open_price_raw"] is None and row["venue_fee"] is None and row["contracts"] is None and row["commence_at_open"] is None
        assert row["open_decimal_effective"] is not None


# ------------------------------------------------------------------ weekly cadence
def test_weekly_export_runs_once_a_week(desk):
    s, store, *_ = desk
    lx.set_consent(store, True)
    t0 = utcnow()
    first = lx.maybe_export_weekly(store, s, now=t0)
    assert first and first["status"] == "written"
    assert lx.maybe_export_weekly(store, s, now=t0 + timedelta(days=6, hours=23)) is None
    again = lx.maybe_export_weekly(store, s, now=t0 + timedelta(days=7, minutes=1))
    assert again and again["status"] == "written"
    assert len(export_files(s)) == 2
    assert store.meta_get("ledger_export_last_file") == again["path"]


def test_each_weekly_file_is_a_full_copy(desk):
    s, store, ev, *_ = desk
    lx.set_consent(store, True)
    t0 = utcnow()
    a = rows_of(lx.maybe_export_weekly(store, s, now=t0)["path"])
    store.save_result(ev.id, 10, 13)
    paper.settle(store, "live")
    b = rows_of(lx.maybe_export_weekly(store, s, now=t0 + timedelta(days=8))["path"])
    assert {r["order_id"] for r in a} == {r["order_id"] for r in b}
    assert all(r["result"] in ("WIN", "LOSS") for r in b)


# ------------------------------------------------------------------ the command line, end to end
def test_cli_consent_off_then_on_end_to_end(desk, monkeypatch, capsys):
    s, store, *_ = desk
    monkeypatch.setattr(cli, "default_settings", s)
    assert cli.main(["ledger-export"]) == 2                         # consent off: refuses, writes nothing
    assert export_files(s) == []
    assert "off" in capsys.readouterr().out.lower()
    assert cli.main(["ledger-export", "--consent", "on"]) == 0
    out = capsys.readouterr().out
    assert lx.CONSENT_TEXT.splitlines()[0] in out
    assert cli.main(["ledger-export"]) == 0
    files = export_files(s)
    assert len(files) == 1 and len(rows_of(files[0])) == 2
    assert str(files[0]) in capsys.readouterr().out
    assert cli.main(["ledger-export", "--consent", "off"]) == 0
    assert cli.main(["ledger-export"]) == 2
    assert len(export_files(s)) == 1


def test_a_live_scan_hook_exports_only_with_consent(desk):
    s, store, *_ = desk
    from iridium.engine import scan as scan_mod
    assert scan_mod.weekly_ledger_export(store, s, "live") is None
    lx.set_consent(store, True)
    assert scan_mod.weekly_ledger_export(store, s, "demo") is None      # a demo scan never exports
    r = scan_mod.weekly_ledger_export(store, s, "live")
    assert r and r["status"] == "written"
