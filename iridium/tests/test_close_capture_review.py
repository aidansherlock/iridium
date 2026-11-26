"""IRI-112 review defects in close capture, one regression test each (each fails on bf3a001)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.core.devig import devig_decimal
from iridium.core.ev import kalshi_fee
from iridium.data.store import Store
from iridium.engine import close_capture as cc
from iridium.models import Event, Quote, Snapshot, selection_key, utcnow
from iridium.signals.ledger import Ledger
from iridium.tests.test_close_capture import LEAGUE, FakeOddsAPI, _dec, _quotes


def _store(tmp_path, now, scan_env="live"):
    st = Store(tmp_path / "t.sqlite")
    opened = now - timedelta(hours=3)
    st.execute("INSERT INTO scans(started,finished,environment,status) VALUES(?,?,?,'complete')", (opened.isoformat(), (opened + timedelta(minutes=5)).isoformat(), scan_env))
    return st, opened


def _game(st, opened, eid, start, venue="fanduel", dec=2.10, stake=10, payload=None, market="h2h"):
    ev = Event(eid, "nfl", LEAGUE, "Home " + eid, "Away " + eid, start, "live", {"odds_api": eid})
    st.save_snapshot(Snapshot(ev, opened + timedelta(minutes=1), _quotes(ev, opened + timedelta(minutes=1))))
    st.execute("INSERT INTO decisions(created,scan_id,environment,run_id,sport,event_id,selection_key,market,side,point,venue,decimal,stake,eligibility,payload) "
               "VALUES(?,1,'live','live','nfl',?,?,?,?,NULL,?,?,?,'eligible',?)",
               ((opened + timedelta(minutes=2)).isoformat(), ev.id, selection_key(ev.id, market, ev.home, None), market, ev.home, venue, dec, stake,
                json.dumps(payload) if payload is not None else None))
    return ev, int(st.query("SELECT MAX(id) FROM decisions")[0][0])


def test_kalshi_d_eff_is_the_stored_fee_inclusive_decimal(tmp_path):
    """Review #1 (blocker): decisions.decimal already includes the Kalshi fee; it must not be charged twice."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    eff = 100.0 / (54.0 + kalshi_fee(0.54, 100))           # what bridge.py stores for 100 contracts at 54c
    ev, i = _game(st, opened, "K", now + timedelta(minutes=30), venue="kalshi", dec=eff, stake=54.0 + kalshi_fee(0.54, 100),
                  payload={"best_venue": {"venue": "kalshi", "decimal": eff, "raw_price": 0.54, "fee_known": True}})
    api = FakeOddsAPI({"K": Snapshot(ev, now, _quotes(ev, now, home_h2h=1.70, away_h2h=2.25))})
    cc.run_pass(st, Settings(), api, now=now)
    d = _dec(st, i)
    q = devig_decimal([1.70, 2.25], "power")[0]
    assert d["close_status"] == "qualified"
    assert abs(d["clv_points"] - (q - 1.0 / eff)) < 1e-12
    assert "d_eff=%.4f" % eff in d["close_reason"]


def test_prediction_market_fee_unknown_at_open_is_not_graded(tmp_path):
    """Review #1 guard: a prediction-market decimal stored with no fee (fee unknown) is not a d_eff."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    ev, i = _game(st, opened, "P", now + timedelta(minutes=30), venue="polymarket", dec=1.0 / 0.54,
                  payload={"best_venue": {"venue": "polymarket", "fee_known": False}})
    api = FakeOddsAPI({"P": Snapshot(ev, now, _quotes(ev, now))})
    cc.run_pass(st, Settings(), api, now=now)
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=now + timedelta(minutes=31))
    d = _dec(st, i)
    assert d["close_status"] == "unqualified" and "fee unknown" in d["close_reason"] and d["clv_points"] is None


def test_postponed_game_regrades_provisional_close_at_the_real_start(tmp_path):
    """Review #2 (blocker): a provisional T-30 close is not final when the game moves 24 h later."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    start = now + timedelta(minutes=30)
    ev, i = _game(st, opened, "PP", start)
    cc.run_pass(st, Settings(), FakeOddsAPI({"PP": Snapshot(ev, now, _quotes(ev, now))}), now=now)
    assert _dec(st, i)["close_status"] == "qualified"            # provisional
    moved = Event(ev.id, ev.sport, ev.league, ev.home, ev.away, start + timedelta(hours=24), "live", ev.provider_ids)
    st.upsert_event(moved)
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=moved.commence + timedelta(minutes=5))
    d = _dec(st, i)
    assert d["close_status"] == "unqualified" and "window 60" in d["close_reason"]
    assert d["clv_points"] is None and d["close_fair"] is None


def test_later_failing_snapshot_beats_an_earlier_qualified_close(tmp_path):
    """Review #3: Pinnacle quotes one side at T-5; the T-50 close must not survive the start."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    start = now + timedelta(minutes=50)
    ev, i = _game(st, opened, "PS", start)
    cc.run_pass(st, Settings(), FakeOddsAPI({"PS": Snapshot(ev, now, _quotes(ev, now))}), now=now)
    assert _dec(st, i)["close_status"] == "qualified"
    t5 = start - timedelta(minutes=5)
    one_side = [q for q in _quotes(ev, t5, home_h2h=1.85) if not (q.book == "pinnacle" and q.market == "h2h" and q.outcome == ev.away)]
    cc.run_pass(st, Settings(), FakeOddsAPI({"PS": Snapshot(ev, t5, one_side)}), now=t5)
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=start + timedelta(minutes=5))
    d = _dec(st, i)
    assert d["close_status"] == "unqualified" and "market missing" in d["close_reason"] and d["close_ts"] == t5.isoformat()
    # final: another pass after the start changes nothing
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=start + timedelta(minutes=20))
    assert _dec(st, i) == d


def test_future_book_clock_is_not_a_qualified_close(tmp_path):
    """Review #4: a Pinnacle quote whose book time is 2 h after its capture is a clock error, not a close."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    start = now + timedelta(minutes=30)
    ev, i = _game(st, opened, "CE", start)
    cc.run_pass(st, Settings(), FakeOddsAPI({"CE": Snapshot(ev, now, _quotes(ev, now, src=now + timedelta(hours=2)))}), now=now)
    assert _dec(st, i)["close_status"] != "qualified"
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=start + timedelta(minutes=1))
    d = _dec(st, i)
    assert d["close_status"] == "unqualified" and "clock" in d["close_reason"]


def test_wider_window_widens_fetch_not_qualification(tmp_path):
    """Review #5: --window-min 180 fetches a game 150 min out, but its close still has to be within 60 min."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    start = now + timedelta(minutes=150)
    ev, i = _game(st, opened, "W", start)
    api = FakeOddsAPI({"W": Snapshot(ev, now, _quotes(ev, now))})
    r = cc.run_pass(st, Settings(), api, now=now, window_min=180)
    assert api.calls and {e["id"] for c in r["calls"] for e in c["events"]} == {"W"}
    assert _dec(st, i)["close_status"] is None
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=start + timedelta(minutes=1), window_min=180)
    d = _dec(st, i)
    assert d["close_status"] == "unqualified" and "window 60" in d["close_reason"]


def test_ledger_opening_scan_ignores_other_environments(tmp_path):
    """Review #6: a demo scan inside a live scan is not the live signal's opening scan."""
    st = Store(tmp_path / "t.sqlite")
    t0 = utcnow().replace(microsecond=0) - timedelta(hours=2)
    st.execute("INSERT INTO scans(started,finished,environment,status) VALUES(?,?,'live','complete')", (t0.isoformat(), (t0 + timedelta(minutes=14)).isoformat()))
    st.execute("INSERT INTO scans(started,finished,environment,status) VALUES(?,?,'demo','complete')", ((t0 + timedelta(minutes=5)).isoformat(), (t0 + timedelta(minutes=6)).isoformat()))
    commence = t0 + timedelta(minutes=30)
    st.execute("INSERT INTO signal_ledger(fired_at,sport,event_id,commence,family,type,market,side,point_key,pin_fair_at_fire,environment,run_id) "
               "VALUES(?,'nfl','E','%s','pinnacle','steam','h2h','Home E',0,0.5,'live','live')" % commence.isoformat(), ((t0 + timedelta(minutes=7)).isoformat(),))
    Ledger(st, "live", 180).grade_close("E", {"h2h": {"Home E": 0.52}}, None, "nfl", close_ts=t0 + timedelta(minutes=10), commence=commence)
    row = st.query("SELECT close_status, close_reason FROM signal_ledger WHERE event_id='E'")[0]
    assert row["close_status"] == "unqualified" and "scan that fired" in row["close_reason"]


def test_ledger_rows_use_one_close_definition(tmp_path):
    """Review #7: close-capture no longer grades ledger rows at 60 min / power; settle grades them at the start
    with the app's window and devig, using the captured quotes."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    start = now + timedelta(minutes=30)
    ev, _ = _game(st, opened, "L", start)
    st.execute("INSERT INTO signal_ledger(fired_at,sport,event_id,commence,family,type,market,side,point_key,pin_fair_at_fire,environment,run_id) "
               "VALUES(?,'nfl','L',?,'pinnacle','steam','h2h','Home L',0,0.5,'live','live')", ((opened + timedelta(minutes=2)).isoformat(), start.isoformat()))
    cc.run_pass(st, Settings(), FakeOddsAPI({"L": Snapshot(ev, now, _quotes(ev, now, home_h2h=1.70, away_h2h=2.25))}), now=now)
    assert st.query("SELECT close_status FROM signal_ledger WHERE event_id='L'")[0][0] is None
    from iridium.engine.settle import settle_all
    s = Settings()
    settle_all(st, s, "live", now=start + timedelta(minutes=1))
    row = st.query("SELECT close_status, close_fair FROM signal_ledger WHERE event_id='L'")[0]
    assert row["close_status"] == "qualified"
    assert abs(row["close_fair"] - devig_decimal([1.70, 2.25], s.devig_method)[0]) < 1e-12


def test_orphan_paper_order_does_not_add_a_fetch(tmp_path):
    """Review #8: an open paper order with no decision can never be graded, so its game is not fetched."""
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    ev = Event("O", "nfl", LEAGUE, "Home O", "Away O", now + timedelta(minutes=20), "live", {"odds_api": "O"})
    st.upsert_event(ev)
    st.execute("INSERT INTO paper_orders(created,environment,run_id,decision_id,sport,event_id,selection_key,market,side,venue,decimal,stake,status) "
               "VALUES(?,'live','live',NULL,'nfl','O','O|h2h|Home O|','h2h','Home O','fanduel',2.10,10,'open')", (opened.isoformat(),))
    assert cc.select_targets(st, now) == {}


def test_offset_commence_is_compared_as_a_time(tmp_path):
    """Review #11: a commence stored with a +01:00 offset is graded once it has started."""
    now = datetime(2026, 11, 26, 20, 30, tzinfo=timezone.utc)
    st, opened = _store(tmp_path, now)
    start = datetime(2026, 11, 26, 21, 0, tzinfo=timezone(timedelta(hours=1)))   # 20:00 UTC
    ev, i = _game(st, opened, "TZ", start)
    cc.run_pass(st, Settings(), FakeOddsAPI({}), now=now)
    assert _dec(st, i)["close_status"] == "unqualified"


def test_loop_survives_a_failing_pass(monkeypatch):
    """Review #12: one failing pass does not end the game-day loop."""
    calls = []

    def fake_pass(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database is locked")
        return {}

    sleeps = []

    def fake_sleep(sec):
        sleeps.append(sec)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cc, "run_pass", fake_pass)
    monkeypatch.setattr(cc, "format_pass", lambda r: "ok")
    monkeypatch.setattr(cc.time, "sleep", fake_sleep)
    with pytest.raises(KeyboardInterrupt):
        cc.loop(None, Settings(), None, 15)
    assert len(calls) == 2


def test_cli_without_key_says_so_and_grades_started_decisions(tmp_path, capsys, monkeypatch):
    """Review #10: with no ODDS_API_KEY the command names the cause and still grades started live decisions."""
    from iridium import cli
    now = utcnow().replace(microsecond=0)
    st, opened = _store(tmp_path, now)
    ev, i = _game(st, opened, "NK", now - timedelta(minutes=10))
    s = Settings(odds_api_key="", db_path=tmp_path / "t.sqlite", demo=False)
    assert cli.cmd_close_capture(cli.build_parser().parse_args(["close-capture", "--dry-run"]), s) == 0
    out = capsys.readouterr().out
    assert "no ODDS_API_KEY" in out and "graded" not in out.split("\n")[0]       # a dry run grades nothing and says so
    assert _dec(st, i)["close_status"] is None
    args = cli.build_parser().parse_args(["close-capture"])
    assert cli.cmd_close_capture(args, s) == 0
    out = capsys.readouterr().out
    assert "no ODDS_API_KEY" in out and "demo environment never fetches" not in out
    assert _dec(st, i)["close_status"] == "unqualified"
