"""Commercial licence mode: the maker desk and the execution autopsy make no request to anyone. The plan is Pinnacle's stored
no-vig price and a published fee schedule; the autopsy is a file the user chose; a guard reads the local store. The only
request any of it may ever send is the user's own alert, to the alert service the user configured."""
import socket
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.data import sources
from iridium.data.store import Store
from iridium.engine import autopsy
from iridium.engine import maker_guards as mg
from iridium.markets import bridge
from iridium.markets.view import OutcomeView
from iridium.models import Event, Quote, Snapshot
from iridium.tests.test_autopsy import ACTIVITY, FILLS_JSON, POSITIONS_2025, POSITIONS_2026

NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
FORBIDDEN = ("api.elections.kalshi.com", "assets.kalshi.com", "gamma-api.polymarket.com", "clob.polymarket.com", "site.api.espn.com", "site.web.api.espn.com",
             "a.espncdn.com", "statsapi.mlb.com", "baseballsavant.mlb.com", "api-web.nhle.com", "stats.nba.com")


class Answer:
    status, headers = 200, {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"ok"


@pytest.fixture
def wire(monkeypatch):
    """Every attempt to reach the network, by either door: an HTTP request or a raw connection."""
    seen = []

    def urlopen(req, *a, **kw):
        seen.append(urllib.parse.urlparse(req.full_url if hasattr(req, "full_url") else str(req)).hostname)
        return Answer()

    def connect(self, address, *a, **kw):
        seen.append(address[0] if isinstance(address, tuple) else str(address))
        raise OSError("no network in this test")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", lambda address, *a, **kw: connect(None, address))
    return seen


def desk(tmp_path, **kw):
    s = Settings(db_path=tmp_path / "offline.sqlite", license_mode="commercial", odds_api_key="", **kw)
    store = Store(s.db_path)
    ev = Event("ev1", "nba", "basketball_nba", "Boston Celtics", "Los Angeles Lakers", NOW + timedelta(hours=2))
    for age, home in ((70, 0.62), (20, 0.60), (1, 0.57)):
        t = NOW - timedelta(minutes=age)
        store.save_snapshot(Snapshot(ev, t, [Quote("pinnacle", "h2h", ev.home, 1 / (home + 0.02), None, t, t), Quote("pinnacle", "h2h", ev.away, 1 / (1 - home + 0.02), None, t, t),
                                             Quote("kalshi", "h2h", ev.home, 1 / 0.58, None, t, t, contract_id="KXNBAGAME-26NOV30LALBOS-BOS")]))
    return s, store, ev


def test_the_licence_mode_under_test_is_commercial(tmp_path):
    s, _store, _ev = desk(tmp_path)
    assert sources.license_mode(s) == "commercial" and not sources.direct_venue_allowed(s)
    assert not sources.allowed("kalshi", s) and not sources.allowed("polymarket", s) and not sources.allowed("espn", s)


def test_plan_parse_report_and_guards_send_nothing(tmp_path, wire):
    s, store, ev = desk(tmp_path)
    t = NOW - timedelta(minutes=1)
    ov = OutcomeView(ev.home, None, fair=0.60, fair_source="pinnacle", ref_ts=t, quotes=[Quote("draftkings", "h2h", ev.home, 1.70, None, t, t), Quote("kalshi", "h2h", ev.home, 1 / 0.58, None, t, t, tie_rule="loss")])
    for sport in ("nba", "nfl", "mlb", "soccer"):
        assert bridge.best_for(ov, s, NOW, ev.commence, sport)["maker_plan"]["status"] == "ok"
    for content, name in ((ACTIVITY, "a.csv"), (POSITIONS_2026, "b.csv"), (POSITIONS_2025, "c.csv"), (FILLS_JSON, "d.json"), ("not an export", "e.txt")):
        parsed = autopsy.parse_kalshi_export(content, name)
        if parsed["fills"]:
            autopsy.analyze_batch(store, autopsy.save_batch(store, parsed, name), s)
    report = autopsy.analyze_batch(store, autopsy.seed_demo_autopsy(store), s)
    assert report["pinnacle"]["matched_count"] == 20
    matched = autopsy.analyze_batch(store, autopsy.save_batch(store, autopsy.parse_kalshi_export(FILLS_JSON, "d.json"), "d.json"), s)["pinnacle"]
    assert matched["matched_count"] == 2                               # the two BOS fills were graded from the local store alone
    mg.create_guard(store, ev.id, "h2h", ev.home, 59, 100.0, 0.59, commence=ev.commence.isoformat())
    fired = mg.evaluate_guards(store, s, now=NOW, notify=True)         # alerts asked for, no channel set up: still nothing leaves
    assert fired[0]["triggered"] and mg.view(store, s, now=NOW)["triggered"]
    assert wire == []


def test_the_only_request_a_guard_can_cause_is_the_users_own_alert(tmp_path, wire):
    s, store, ev = desk(tmp_path, ntfy_topic="my-own-topic")
    mg.create_guard(store, ev.id, "h2h", ev.home, 59, 100.0, 0.59, event_label="LAL @ BOS", commence=ev.commence.isoformat())
    fired = mg.evaluate_guards(store, s, now=NOW, notify=True)
    assert fired[0]["triggered"] and fired[0]["alert_sent_at"]
    assert wire == ["ntfy.sh"]                                         # the alert service the user configured, once
    alerts = sources.source_for_host("ntfy.sh")
    assert alerts is not None and alerts.status == sources.USER_OUTBOUND
    assert not set(wire) & set(FORBIDDEN)
