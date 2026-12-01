"""The props board payload (engine/propboard.py): what the Research screen draws for one game. The browser check that
judges the screen itself is docs/qa/props/check.mjs (61 checks, desktop and phone)."""
import json
import urllib.request
from pathlib import Path

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.engine import propboard as pb
from iridium.models import Event, parse_iso

FIX = Path(__file__).parent / "fixtures"


def demo_app(tmp_path, monkeypatch, **kw):
    def no_network(*a, **k):
        raise AssertionError("demo mode touched the network")
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    app = create_app(Settings(db_path=tmp_path / "b.sqlite", odds_api_key="", sports=["nfl"], **kw))
    assert app.client().post("/api/scan?sports=nfl&mode=demo").status_code == 200
    return app, next(e["event"]["id"] for e in app.state["last"]["events"])


def test_the_demo_board_has_every_element_and_makes_no_request(tmp_path, monkeypatch):
    app, eid = demo_app(tmp_path, monkeypatch, license_mode="personal")
    b = app.client().get(f"/api/propboard/{eid}").json()
    assert b["label"] == "demo" and b["pricing"] == "display" and b["counts"]["ou_rows"] > 0 and b["counts"]["yesno_rows"] > 0
    rows = [r for m in b["yesno"] for r in m["rows"]]
    quotes = [q for r in rows for k in r["books"] for q in (k["yes"], k["no"]) if q]
    assert quotes and all(q["captured_ts"] and q["freshness"]["status"] for q in quotes)                    # two clocks' worth of facts and a status on every price
    assert all(k["yes"] or k["no"] for r in rows for k in r["books"])
    assert any(k["no_note"] and k["no_note"].startswith("No side not offered at ") for r in rows for k in r["books"])
    venue = [k for r in rows for k in r["books"] if k["class"] == "prediction"]
    assert venue and all(k["rule_id"] and "fee_known" in k["yes"] for k in venue) and all(k["rule_id"] for r in rows for k in r["books"])
    model = next(m for r in rows for m in r["model"])
    assert set(model) >= {"venue", "american", "fair", "source", "edge_pts", "updated"} and "vig removed" in model["source"]
    hit = next(r["hit"] for r in rows if r["hit"])
    assert all(set(hit[w]) == {"k", "n"} and hit[w]["k"] <= hit[w]["n"] for w in ("L5", "L10", "L20")) and len(hit["strip"]) <= 12      # a count, never a bare percentage
    assert any(r.get("fair_note") == "One-sided market: no fair price" for r in rows) and b["grades"] == [] and b["grading"]["available"] is True
    hist = app.client().get(f"/api/props/{eid}/history?player_id={rows[0]['player_id']}&market_key={rows[0]['market_key']}").json()
    assert hist["sweeps"] == 3                                                                               # three demo sweeps: a line history exists
    assert app.client().get("/api/propboard/nope").status_code == 404


def test_fair_prices_are_off_in_commercial_mode_and_missing_logs_say_why(tmp_path, monkeypatch):
    app, eid = demo_app(tmp_path, monkeypatch, license_mode="commercial")
    b = app.client().get(f"/api/propboard/{eid}").json()
    assert b["pricing"] == "off" and not any(r.get("fair") or r["model"] for m in b["yesno"] for r in m["rows"])
    syn = json.loads((FIX / "synthetic_nfl_event_props.json").read_text(encoding="utf-8"))
    from iridium.engine import proppipe as pp
    ev = Event("live-1", "nfl", "americanfootball_nfl", syn["home_team"], syn["away_team"], parse_iso(syn["commence_time"]), "live")
    app.store.upsert_event(ev)
    pp.ingest(app.store, app.settings, ev, syn, parse_iso(syn["commence_time"]), "s")
    live = pb.board(app.store, app.settings, None, "live-1")
    assert live["label"] == "live" and live["coverage"]["hit_rates"] and all(r["hit"] is None and r["hit_note"] for m in live["ou"] for r in m["rows"])     # no rate is invented


def test_the_rule_route_returns_plain_language_and_unknown_stays_unknown(tmp_path, monkeypatch):
    app, _eid = demo_app(tmp_path, monkeypatch)
    c = app.client()
    r = c.get("/api/proprule?id=kalshi:nfl_td").json()
    assert r["known"] is True and any("does not play" in x for x in r["plain"]) and r["terms_url"].endswith("FOOTBALLENTITYSTAT.pdf")
    u = c.get("/api/proprule?id=sportsbook:any").json()
    assert u["known"] is False and any("unknown" in x for x in u["plain"]) and u["terms_url"] is None
    assert c.get("/api/proprule?id=nope:x").status_code == 404
