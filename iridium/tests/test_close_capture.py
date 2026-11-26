"""Close capture: fetch only games starting inside the window, close = the in-window Pinnacle snapshot, CLV per the
pre-registration formula (q_close + line_adj - 1/d_eff), a re-run adds nothing, demo never fetches."""
from datetime import timedelta

from iridium.config import Settings
from iridium.core.devig import devig_decimal
from iridium.data.store import Store
from iridium.engine import close_capture as cc
from iridium.models import Event, Quote, Snapshot, selection_key, utcnow
from iridium.signals.ledger import Ledger, point_value

LEAGUE = "americanfootball_nfl"


class FakeOddsAPI:
    """Stands in for data.odds_api.OddsAPI: returns prepared snapshots and records every call."""

    def __init__(self, snaps):
        self.snaps = snaps              # event_id -> Snapshot
        self.calls = []
        self.markets = ""
        self.remaining = 480

    def odds(self, league, commence_from=None, commence_to=None, bookmakers=None):
        self.calls.append(("league", league, bookmakers, self.markets))
        return [s for s in self.snaps.values() if commence_from <= s.event.commence <= commence_to]

    def event_odds(self, league, event_id, markets=None, bookmakers=None):
        self.calls.append(("event", event_id, bookmakers, markets))
        return self.snaps.get(event_id)


def _ev(eid, start):
    return Event(eid, "nfl", LEAGUE, "Home " + eid, "Away " + eid, start, "live", {"odds_api": eid})


def _quotes(ev, ts, home_h2h=1.90, away_h2h=2.00, home_pt=-3.5, src=None):
    src = src or ts
    return [Quote("pinnacle", "h2h", ev.home, home_h2h, None, src, ts), Quote("pinnacle", "h2h", ev.away, away_h2h, None, src, ts),
            Quote("pinnacle", "spreads", ev.home, 1.95, home_pt, src, ts), Quote("pinnacle", "spreads", ev.away, 1.95, -home_pt, src, ts),
            Quote("fanduel", "h2h", ev.home, 2.10, None, src, ts), Quote("fanduel", "h2h", ev.away, 1.80, None, src, ts)]


def _setup(tmp_path):
    st = Store(tmp_path / "t.sqlite")
    now = utcnow().replace(microsecond=0)
    opened = now - timedelta(hours=3)
    st.execute("INSERT INTO scans(started,finished,environment,status) VALUES(?,?,'live','complete')", (opened.isoformat(), (opened + timedelta(minutes=5)).isoformat()))
    evs = {"A": _ev("A", now + timedelta(minutes=20)), "B": _ev("B", now + timedelta(minutes=40)),
           "C": _ev("C", now + timedelta(minutes=120)), "D": _ev("D", now - timedelta(minutes=10))}
    for ev in evs.values():                         # the opening scan's snapshot: 3 h before now
        st.save_snapshot(Snapshot(ev, opened + timedelta(minutes=1), _quotes(ev, opened + timedelta(minutes=1), home_pt=-3.0)))
    ids = {}
    for k, ev in evs.items():
        market, point, venue, dec = ("spreads", -3.0, "draftkings", 1.95) if k == "B" else ("h2h", None, "fanduel", 2.10)
        st.execute("INSERT INTO decisions(created,scan_id,environment,run_id,sport,event_id,selection_key,market,side,point,venue,decimal,stake,eligibility) "
                   "VALUES(?,1,'live','live','nfl',?,?,?,?,?,?,?,10,'eligible')",
                   ((opened + timedelta(minutes=2)).isoformat(), ev.id, selection_key(ev.id, market, ev.home, point), market, ev.home, point, venue, dec))
        ids[k] = int(st.query("SELECT MAX(id) FROM decisions")[0][0])
    st.execute("INSERT INTO paper_orders(created,environment,run_id,decision_id,sport,event_id,selection_key,market,side,venue,decimal,stake,status) "
               "VALUES(?,'live','live',?,'nfl','A','A|h2h|Home A|','h2h','Home A','fanduel',2.10,10,'open')", ((opened + timedelta(minutes=2)).isoformat(), ids["A"]))
    close = {k: Snapshot(evs[k], now, _quotes(evs[k], now)) for k in ("A", "B", "C")}
    return st, now, evs, ids, FakeOddsAPI(close)


def _dec(st, i):
    return dict(st.query("SELECT * FROM decisions WHERE id=?", (i,))[0])


def test_fetches_only_in_window_and_grades_by_preregistered_formula(tmp_path):
    st, now, evs, ids, api = _setup(tmp_path)
    r = cc.run_pass(st, Settings(), api, now=now, window_min=60)
    # one league call covers A and B; C (120 min out) and D (started) are not fetched
    assert [c[0] for c in api.calls] == ["league"]
    assert {e["id"] for c in r["calls"] for e in c["events"]} == {"A", "B"}
    assert set(api.calls[0][2].split(",")) == {"pinnacle", "fanduel", "draftkings"}
    assert r["estimate"] == 2                          # markets {h2h, spreads} x ceil(3 books / 10)
    a, b, c, d = (_dec(st, ids[k]) for k in "ABCD")
    # the close is the in-window snapshot, never the opening scan's
    assert a["close_status"] == "qualified" and a["close_ts"] == now.isoformat()
    q_home = devig_decimal([1.90, 2.00], "power")[0]
    assert abs(a["clv_points"] - (q_home + 0.0 - 1 / 2.10)) < 1e-12
    q_sp = devig_decimal([1.95, 1.95], "power")[0]
    adj = point_value("nfl", "spreads", "Home B", -3.0, -3.5)
    assert adj != 0
    assert b["close_status"] == "qualified" and abs(b["clv_points"] - (q_sp + adj - 1 / 1.95)) < 1e-12
    assert c["close_status"] is None                   # outside the window and not started: nothing yet
    assert d["close_status"] == "unqualified" and "opened this decision" in d["close_reason"]
    assert d["close_fair"] is None and d["clv_points"] is None
    # the paper order's CLV comes through its decision
    from iridium.engine import paper
    assert paper.close_report(st, "live")["n_with_qualified_close"] == 1


def test_rerun_adds_nothing_and_only_a_later_snapshot_regrades(tmp_path):
    st, now, evs, ids, api = _setup(tmp_path)
    cc.run_pass(st, Settings(), api, now=now, window_min=60)
    n_quotes = st.query("SELECT COUNT(*) FROM quotes")[0][0]
    before = [_dec(st, ids[k]) for k in "ABCD"]
    # same prices, same source clock, fetched again 5 minutes later
    later = now + timedelta(minutes=5)
    api.snaps = {k: Snapshot(evs[k], later, _quotes(evs[k], later, src=now)) for k in ("A", "B")}
    r = cc.run_pass(st, Settings(), api, now=later, window_min=60)
    assert r["quotes_saved"] == 0
    assert st.query("SELECT COUNT(*) FROM quotes")[0][0] == n_quotes
    assert [_dec(st, ids[k]) for k in "ABCD"] == before
    # a genuinely new Pinnacle price later in the window replaces the provisional close
    api.snaps = {"A": Snapshot(evs["A"], later, _quotes(evs["A"], later, home_h2h=1.80, away_h2h=2.10))}
    cc.run_pass(st, Settings(), api, now=later, window_min=60)
    a = _dec(st, ids["A"])
    assert a["close_ts"] == later.isoformat()
    assert abs(a["clv_points"] - (devig_decimal([1.80, 2.10], "power")[0] - 1 / 2.10)) < 1e-12


def test_demo_never_fetches_and_max_credits_refuses(tmp_path):
    st, now, evs, ids, api = _setup(tmp_path)
    r = cc.run_pass(st, Settings(), api, now=now, window_min=60, environment="demo")
    assert api.calls == [] and "demo environment never fetches" in r["skipped"]
    r = cc.run_pass(st, Settings(), api, now=now, window_min=60, max_credits=1)
    assert api.calls == [] and any("refused" in s for s in r["skipped"])
    assert _dec(st, ids["A"])["close_status"] is None      # no capture inside the window: no close
    r = cc.run_pass(st, Settings(), api, now=now, window_min=60, dry_run=True)
    assert api.calls == [] and r["estimate"] == 2


def test_ledger_never_closes_on_the_scan_that_fired(tmp_path):
    st, now, evs, ids, api = _setup(tmp_path)
    opened = now - timedelta(hours=3)
    st.execute("INSERT INTO signal_ledger(fired_at,sport,event_id,commence,family,type,market,side,point_key,pin_fair_at_fire,environment,run_id) "
               "VALUES(?,'nfl','D',?,'pinnacle','steam','h2h','Home D',0,0.5,'live','live')", (opened.isoformat(), evs["D"].commence.isoformat()))
    Ledger(st, "live", 10_000).grade_close("D", {"h2h": {"Home D": 0.52}}, None, "nfl", close_ts=opened + timedelta(minutes=1), commence=evs["D"].commence)
    row = st.query("SELECT close_status, close_reason FROM signal_ledger WHERE event_id='D'")[0]
    assert row["close_status"] == "unqualified" and "scan that fired" in row["close_reason"]
