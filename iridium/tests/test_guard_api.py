"""Session Guard through the server: one answer on every screen, a typed reason to go past a rule, and every choice kept."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import guard
from iridium.engine.scan import run_scan


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "t.sqlite", demo=True, odds_api_key="", max_stake_pct=0.03)
    st = Store(s.db_path)
    run_scan(s, st, mode="demo")
    return create_app(s).client(), st


def entry(**more):
    soon = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    return {"market": "h2h", "side": "Team A", "odds_american": 100, "stake": 10, "environment": "demo", "venue": "draftkings", "commence": soon, **more}


def log(st, action):
    return [dict(r) for r in st.query("SELECT * FROM guard_log WHERE action=? ORDER BY id", (action,))]


def test_the_fourth_bet_asks_for_a_reason_and_keeps_it(desk):
    c, st = desk
    for i in range(3):
        assert c.post("/api/journal", entry(side=f"T{i}")).status_code == 200
    r = c.post("/api/journal", entry())
    assert r.status_code == 409 and [g["rule"] for g in r.json()["guard"]] == ["budget"] and "4" in r.json()["detail"]
    assert c.post("/api/journal", entry(guard_reason=" ")).status_code == 409
    assert len(st.query("SELECT id FROM journal WHERE side='Team A'")) == 0
    assert c.post("/api/journal", entry(guard_reason="the number is still there")).status_code == 200
    took = log(st, "took")
    assert len(took) == 4 and took[-1]["reason"] == "the number is still there" and json.loads(took[-1]["rules"]) == ["budget"] and took[-1]["journal_id"]
    assert json.loads(took[0]["rules"]) == [] and took[0]["amount"] == 10


def test_a_bad_bet_is_refused_for_being_bad_first_and_an_old_one_is_just_written_down(desk):
    c, _ = desk
    for i in range(3):
        c.post("/api/journal", entry(side=f"T{i}"))
    assert c.post("/api/journal", entry(odds_american="")).status_code == 400
    assert c.post("/api/journal", entry(placed_on="2026-01-05")).status_code == 200
    assert c.post("/api/journal", entry(result="WIN")).status_code == 200
    assert c.post("/api/journal", entry(entry_kind="saved_selection", stake=0)).status_code == 200


def test_a_bet_after_the_start_asks(desk):
    c, _ = desk
    r = c.post("/api/journal", entry(commence=(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()))
    assert r.status_code == 409 and r.json()["guard"][0]["rule"] == "live"


def test_a_closed_day_takes_the_stake_off_every_screen(desk):
    c, st = desk
    p = next(p for p in c.get("/api/board").json()["picks"] if p["stake"] > 0)
    url = "/api/ticket?selection_key=" + quote(p["selection_key"])
    assert c.get(url).json()["guard"] == []
    for _ in range(2):
        assert c.post("/api/guard/deposit", {"amount": 25}).status_code == 200
    t = c.get(url).json()
    assert t["stake"]["amount"] == 0 and t["guard"][0]["rule"] == "redeposit" and t["stake"]["note"] == t["guard"][0]["text"]
    assert all(x["stake"] == 0 for x in c.get("/api/board").json()["picks"])
    assert c.get("/api/guard").json()["closed"][0]["rule"] == "redeposit"


def test_a_scan_on_a_closed_day_keeps_the_ticket_and_marks_it_blocked(tmp_path):
    s = Settings(db_path=tmp_path / "t.sqlite", demo=True, odds_api_key="", max_stake_pct=0.03)
    st = Store(s.db_path)
    guard.log(st, "demo", "deposit", amount=10); guard.log(st, "demo", "deposit", amount=10)
    res = run_scan(s, st, mode="demo")
    saved = st.query("SELECT id, stake FROM tickets")
    assert saved and any(r["stake"] > 0 for r in saved)                      # the ticket's own stake is kept, so the rule can be graded
    assert {r["ticket_id"] for r in log(st, "blocked")} == {r["id"] for r in saved} and set(res.ticket_stakes.values()) == {0.0}


def test_skipping_and_posting_are_kept_beside_the_ticket(desk):
    c, st = desk
    key = next(p for p in c.get("/api/board").json()["picks"] if p["stake"] > 0)["selection_key"]
    assert c.post("/api/ticket/action", {"selection_key": key, "action": "skipped", "reason": "injury news"}).status_code == 200
    assert c.post("/api/ticket/action", {"selection_key": key, "action": "posted"}).status_code == 200
    assert log(st, "skipped")[0]["reason"] == "injury news" and log(st, "posted")[0]["ticket_id"]
    for bad in ({"selection_key": key, "action": "won"}, {"selection_key": "nope", "action": "skipped"}, {}):
        assert c.post("/api/ticket/action", bad).status_code in (400, 404), bad


def test_walking_away_is_written_down(desk):
    c, st = desk
    c.post("/api/guard/deposit", {"amount": 25}); c.post("/api/guard/deposit", {"amount": 25})
    assert c.post("/api/guard/stopped", entry()).status_code == 200
    assert json.loads(log(st, "stopped")[0]["rules"]) == ["redeposit"]
    assert not st.query("SELECT id FROM journal WHERE side='Team A'")


def test_the_guard_screen(desk):
    c, _ = desk
    g = c.get("/api/guard?full=1").json()
    assert g["rules"] == guard.DEFAULTS and g["state"]["bets"] == 0 and g["mirror"]["blocked"]["n"] == 0
    assert {x["rule"] for x in g["own"]} <= set(guard.RULES)
    r = c.post("/api/guard/rules", {"rules": {"budget": 9}})
    assert r.status_code == 400 and "reason" in r.json()["detail"]
    assert c.post("/api/guard/rules", {"rules": {"budget": 9}, "reason": "testing the limit"}).json()["rules"]["budget"] == 9
    for bad in ({"amount": -1}, {"amount": "x"}, {"amount": None}, {"amount": True}):
        assert c.post("/api/guard/deposit", bad).status_code == 400, bad
    assert c.post("/api/guard/rules", {"rules": [1]}).status_code == 400


def test_a_parlay_gets_no_stake_while_parlays_are_off(desk):
    c, _ = desk
    ps = {p["event"]["id"]: p["selection_key"] for p in c.get("/api/board").json()["picks"] if p["fair_source"] == "pinnacle"}
    legs = list(ps.values())[:2]
    r = c.post("/api/parlay", {"legs": legs, "price": 0.05}).json()
    assert r["stake"] == 0 and r["guard"][0]["rule"] == "parlays"
    c.post("/api/guard/rules", {"rules": {"parlays": True}, "reason": "only to test the check"})
    assert c.post("/api/parlay", {"legs": legs, "price": 0.05}).json()["guard"] == []


def test_the_mirror_is_sent_only_when_a_channel_is_set(desk, monkeypatch):
    c, _ = desk
    assert c.post("/api/guard/mirror/send").status_code == 400
    sent = []
    monkeypatch.setattr("iridium.alerts.push.Notifier.channels", lambda self: ["ntfy"])
    monkeypatch.setattr("iridium.alerts.push.Notifier.send", lambda self, title, body, *a, **k: sent.append(body) or {"ntfy": "200"})
    assert c.post("/api/guard/mirror/send").status_code == 200 and "$" not in sent[0]
