"""Fix 5 of the new-user round: a user is never locked out of their own history.

Journal, history and CSV export work with no API key, in demo or live, and nothing about them is capped or gated. This file
is a tripwire: if someone later puts the journal behind a key, a licence, a plan or a "last 30 days" cap, these tests fail
and say why. Do not weaken them to make such a change pass; the promise is to the user."""
import csv
import io
import urllib.parse

import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app

N = 75          # more than any "free tier" row cap anyone is likely to invent


def bet(i, env):
    return {"sport": "nba", "market": "h2h", "side": f"Team {i}", "event_label": f"Away {i} @ Team {i}", "odds_american": -110 + i, "stake": 5 + i,
            "placed_on": f"2024-{1 + i % 12:02d}-{1 + i % 27:02d}", "environment": env, "venue": "draftkings", "notes": f"note {i}"}


@pytest.fixture(params=["demo", "live"])
def desk(request, tmp_path, monkeypatch):
    monkeypatch.setenv("ODDS_API_KEY", "")
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")     # no key at all
    assert not s.live_possible
    app = create_app(s)
    return app, app.client(), request.param


def test_with_no_key_every_bet_can_be_recorded_read_and_exported(desk):
    _app, c, env = desk
    for i in range(N):
        r = c.post("/api/journal", json=bet(i, env))
        assert r.status_code == 200, r.text
    j = c.get(f"/api/journal?environment={env}")
    assert j.status_code == 200
    assert len(j.json()["entries"]) == N                        # all of it, however old (the dates span a year two years back)
    x = c.get(f"/api/journal/export.csv?environment={env}")
    assert x.status_code == 200
    rows = list(csv.DictReader(io.StringIO(x.text)))
    assert len(rows) == N                                       # the export is the whole journal: no cap, no sample, no watermark rows
    assert {r["side"] for r in rows} == {f"Team {i}" for i in range(N)}
    assert all(r["environment"] == env for r in rows)


def test_with_no_key_a_bet_can_be_settled_corrected_audited_and_deleted(desk):
    _app, c, env = desk
    rid = c.post("/api/journal", json=bet(1, env)).json()["entry"]["id"]
    assert c.post(f"/api/journal/{rid}/settle", json={"result": "WIN"}).status_code == 200
    assert c.patch(f"/api/journal/{rid}", json={"stake": 12, "note": "typo"}).status_code == 200
    audit = c.get(f"/api/journal/{rid}/corrections")
    assert audit.status_code == 200 and len(audit.json()["corrections"]) >= 2
    ctx = c.get(f"/api/journal/{rid}/context")
    assert ctx.status_code == 200 and ctx.json()["entry"]["id"] == rid
    assert c.delete(f"/api/journal/{rid}").status_code == 200
    assert all(e["id"] != rid for e in c.get(f"/api/journal?environment={env}").json()["entries"])


def test_no_journal_or_history_route_asks_for_a_key_a_plan_or_a_payment(desk):
    """Every route that reads or writes the user's own record answers with no key. 401, 402 and 403 are the paywall codes."""
    app, c, env = desk
    rid = c.post("/api/journal", json=bet(2, env)).json()["entry"]["id"]
    own = [(m, rx.pattern) for m, rx, _f in app.routes if "/api/journal" in rx.pattern or rx.pattern.rstrip("$").endswith("/api/history") or "/api/home" in rx.pattern]
    assert len(own) >= 9, own                                   # the journal's routes are all still here
    probes = [("GET", f"/api/journal?environment={env}"), ("GET", f"/api/journal/export.csv?environment={env}"), ("GET", f"/api/journal/{rid}/corrections"),
              ("GET", f"/api/journal/{rid}/context"), ("GET", f"/api/home?environment={env}"), ("GET", "/api/history?selection_key=" + urllib.parse.quote("x|h2h|y|"))]
    for method, url in probes:
        r = c.get(url)
        assert r.status_code not in (401, 402, 403), (url, r.status_code)
        assert r.status_code == 200, (url, r.status_code, r.text[:200])
    for word in ("upgrade", "subscribe", "subscription required", "premium", "paywall", "trial expired"):
        assert word not in c.get(f"/api/journal?environment={env}").text.lower()
        assert word not in c.get(f"/api/journal/export.csv?environment={env}").text.lower()


def test_losing_the_key_later_does_not_take_the_history_with_it(tmp_path, monkeypatch):
    monkeypatch.setenv("ODDS_API_KEY", "")
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="0123456789abcdef0123456789abcdef", demo=False)
    c = create_app(s).client()
    for i in range(5):
        assert c.post("/api/journal", json=bet(i, "live")).status_code == 200
    s.odds_api_key = ""                                         # the key is removed, expires or is never renewed
    c2 = create_app(s).client()
    assert len(c2.get("/api/journal?environment=live").json()["entries"]) == 5
    assert len(list(csv.DictReader(io.StringIO(c2.get("/api/journal/export.csv?environment=live").text)))) == 5
    assert c2.post("/api/journal", json=bet(9, "live")).status_code == 200      # and new bets can still be recorded
