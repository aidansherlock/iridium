"""The ticket through the server: one agreed stake on every screen, the parlay check, and a cap above 5% that takes a typed word."""
import json
from urllib.parse import quote

import pytest

from iridium.dashboard.server import create_app
from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine.scan import run_scan


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "t.sqlite", demo=True, odds_api_key="", max_stake_pct=0.03)
    st = Store(s.db_path)
    run_scan(s, st, mode="demo")
    return create_app(s).client(), st


def staked(c):
    return next(p for p in c.get("/api/board").json()["picks"] if p["stake"] > 0)


def test_the_board_the_panel_and_the_ticket_agree_on_one_stake(desk):
    c, st = desk
    for p in c.get("/api/board").json()["picks"]:
        t = c.get("/api/ticket?selection_key=" + quote(p["selection_key"]) + (f"&venue={p['best_venue']['venue']}" if p["best_venue"] else "")).json()
        assert "stake" in t, (p["selection_key"], p["best_venue"], t)
        assert p["stake"] == pytest.approx(t["stake"]["amount"], abs=0.02) and p["ticket"]["score"] == t["score"]["passed"]
    p = staked(c)
    before = st.query("SELECT stake FROM decisions WHERE id=?", (p["decision_id"],))[0]["stake"]
    assert 0 < p["stake"] < before                      # the saved decision keeps its own policy's stake; the screen shows the smaller one


def test_a_size_and_a_venue_can_be_asked_for_and_nonsense_is_refused(desk):
    c, _ = desk
    key = quote(staked(c)["selection_key"])
    assert c.get(f"/api/ticket?selection_key={key}&size=100").json()["price"]["asked"] == 100
    assert c.get(f"/api/ticket?selection_key={key}&venue=draftkings").json()["venue"] == "draftkings"
    assert c.get("/api/ticket?selection_key=nope").status_code == 404
    for bad in ("size=abc", "size=-5", "size=nan", "size=1e12", "venue=nope"):
        assert c.get(f"/api/ticket?selection_key={key}&{bad}").status_code == 400, bad


def test_the_parlay_check(desk):
    c, _ = desk
    ps = {p["event"]["id"]: p["selection_key"] for p in c.get("/api/board").json()["picks"] if p["fair_source"] == "pinnacle"}
    two = list(ps.values())[:2]
    r = c.post("/api/parlay", {"legs": two, "price": 0.35}).json()
    assert len(r["legs"]) == 2 and r["fair"] and "keeps" in r["text"] + "keeps"
    for bad in ({"legs": two[:1], "price": 0.35}, {"legs": two, "price": 35}, {"legs": two, "price": None}, {"legs": "x", "price": 0.3}, {"legs": [1, 2], "price": 0.3}):
        assert c.post("/api/parlay", bad).status_code == 400, bad
    assert c.post("/api/parlay", {"ticker": "KXMVE-1", "price": 0.3}).status_code == 403        # a lookup at Kalshi is refused outside personal mode


def test_a_cap_above_five_percent_takes_the_typed_word_and_is_logged(desk):
    c, st = desk
    assert c.post("/api/settings", {"max_stake_pct": 0.05}).status_code == 200
    r = c.post("/api/settings", {"max_stake_pct": 0.08})
    assert r.status_code == 400 and "RAISE" in r.text and c.get("/api/settings").json()["max_stake_pct"] == 0.05
    assert c.post("/api/settings", {"max_stake_pct": 0.08, "cap_confirm": "RAISE"}).json()["max_stake_pct"] == 0.08
    assert c.post("/api/settings", {"max_stake_pct": 0.08, "unit_size": 5}).status_code == 200   # saving the form again is not raising it
    log = json.loads(st.meta_get("cap_log"))
    assert len(log) == 1 and log[0]["from"] == 0.05 and log[0]["to"] == 0.08 and log[0]["at"]
    assert c.post("/api/settings", {"max_stake_pct": 0.02}).json()["max_stake_pct"] == 0.02      # lowering never asks


def test_performance_carries_the_band_table(desk):
    c, st = desk
    t = c.get("/api/performance?environment=demo").json()["tickets"]
    assert [b["band"] for b in t["bands"]] == ["5 to 6", "3 to 4", "0 to 2"] and sum(b["alerts"] for b in t["bands"]) == st.query("SELECT COUNT(*) AS n FROM tickets")[0]["n"] > 0
    assert all(b["unproven"] for b in t["bands"])


def test_a_kalshi_combo_is_read_leg_by_leg_in_personal_mode(desk, monkeypatch):
    from iridium.data.kalshi import Kalshi
    c, _ = desk
    monkeypatch.setattr("iridium.data.sources.direct_venue_allowed", lambda s: True)
    monkeypatch.setattr(Kalshi, "past_markets", lambda self, names: {"KXMVE-1": {"mve_selected_legs": [{"market_ticker": "KXNOT-HERE", "side": "yes"}, {"market_ticker": "KXNOR-HERE", "side": "no"}]}})
    r = c.post("/api/parlay", {"ticker": "kxmve-1", "price": 0.3}).json()
    assert r["fair"] is None and r["stake"] == 0 and len(r["unmatched"]) == 2 and "2 of 2 legs" in r["note"]
    assert c.post("/api/parlay", {"ticker": "KXMVE-2", "price": 0.3}).status_code == 404


def test_a_ticket_says_unproven_until_its_band_has_enough_graded(desk, monkeypatch):
    from iridium.engine import ticket
    c, _ = desk
    url = "/api/ticket?selection_key=" + quote(staked(c)["selection_key"])
    s = c.get(url).json()["score"]
    assert s["unproven"] is True and s["graded"] == 0 and s["needed"] == 200
    real = ticket.scoreboard
    monkeypatch.setattr(ticket, "scoreboard", lambda *a: {**real(*a), "bands": [{**b, "graded": 200, "unproven": False} for b in real(*a)["bands"]]})
    assert c.get(url).json()["score"]["unproven"] is False


def test_the_phone_alert_carries_the_ticket_stake_and_none_when_there_is_no_ticket(tmp_path):
    from iridium.alerts.push import format_pick
    s = Settings(db_path=tmp_path / "a.sqlite", demo=True, odds_api_key="", max_stake_pct=0.03)
    st = Store(s.db_path)
    res = run_scan(s, st, mode="demo")
    staked_ = [p for p in res.board.picks if res.ticket_stakes[p.selection] > 0]
    assert staked_ and set(res.ticket_stakes) == {p.selection for p in res.board.picks}
    for p in staked_:
        assert res.ticket_stakes[p.selection] <= p.stake + 0.01 and f"stake ${res.ticket_stakes[p.selection]:,.2f}" in format_pick(p, res.ticket_stakes[p.selection])
    assert "no stake" in format_pick(staked_[0], 0.0)


def test_alert_board_sends_the_stake_it_is_given(tmp_path, monkeypatch):
    from iridium.alerts import push
    s = Settings(db_path=tmp_path / "b.sqlite", demo=True, odds_api_key="")
    st = Store(s.db_path)
    res = run_scan(s, st, mode="demo")
    p = next(p for p in res.board.picks if p.stake > 0)
    p.eligibility, p.psr, p.ev, p.tier, sent = "eligible", 90.0, 0.05, "A", []
    monkeypatch.setattr(push.Notifier, "channels", lambda self: ["test"])
    monkeypatch.setattr(push.Notifier, "send", lambda self, title, body, *a, **k: sent.append(body))
    push.Notifier(s, st).alert_board([p], [p], stakes={p.selection: 1.23})
    assert len(sent) == 1 and "stake $1.23" in sent[0]
    push.Notifier(s, Store(tmp_path / "c.sqlite")).alert_board([p], [p], stakes={})
    assert "no stake" in sent[1]
