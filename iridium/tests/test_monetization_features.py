"""The audited record, the alert channels and the delayed tier, each against answers worked out by hand."""
from typing import Any, Dict

import pytest

from iridium.config import Settings
from iridium.dashboard import server
from iridium.engine import audit_ledger

A = pytest.approx


@pytest.fixture
def app():
    return server.create_app(Settings())


def call(store, key, sport, created, decimal, fair, eligibility="eligible", commence="2026-12-01T19:00:00+00:00", close=None, clv=None, status=None, result=None):
    eid = "ev-" + key.split(":")[0]
    store.execute("INSERT OR IGNORE INTO events(id,sport,home,away,commence,environment) VALUES(?,?,?,?,?,'demo')", (eid, sport, "Home " + eid, "Away " + eid, commence))
    store.execute("INSERT INTO decisions(created,environment,run_id,sport,event_id,selection_key,market,side,eligibility,fair_prob,fair_source,venue,decimal) "
                  "VALUES(?,'demo','demo',?,?,?,'h2h',?,?,?,'pinnacle','kalshi',?)", (created, sport, eid, key, "Home " + eid, eligibility, fair, decimal))
    rid = store.query("SELECT max(id) AS i FROM decisions")[0]["i"]
    store.execute("UPDATE decisions SET close_status=?, close_fair=?, clv_points=?, result=? WHERE id=?", (status, close, clv, result, rid))   # the grade, as the settlement job writes it


@pytest.fixture
def ledger(app):
    s, t = app.store, "2026-12-01T10:00:00+00:00"
    call(s, "a:h2h:home", "nba", t, 2.0, 0.52, close=0.55, clv=0.05, status="qualified", result="WIN")
    call(s, "b:h2h:home", "nba", t, 2.5, 0.42, close=0.38, clv=-0.02, status="qualified", result="LOSS")
    call(s, "c:h2h:home", "nfl", t, 1.8, 0.57, close=0.60, clv=0.04, status="unqualified", result="WIN")     # the close did not qualify
    call(s, "a:h2h:home", "nba", "2026-12-01T12:00:00+00:00", 1.9, 0.54, close=0.55, clv=0.02, status="qualified", result="WIN")   # a later look at call a
    call(s, "e:h2h:home", "nfl", "2026-12-01T20:00:00+00:00", 2.0, 0.5, close=0.6, clv=0.1, status="qualified", result="WIN")       # written after the start
    call(s, "f:h2h:home", "nba", t, 2.0, 0.5, eligibility="watch_price", close=0.6, clv=0.1, status="qualified", result="WIN")     # never a call
    call(s, "g:h2h:home", "nfl", t, 2.0, 0.51)                                                                                      # still open
    return app


# ---- the audited record -----------------------------------------------------------------------------------------------
def test_record_counts_each_call_once_and_keeps_an_unknown_close_unknown(ledger):
    d = ledger.client().get("/api/public-record?environment=demo").json()
    s = d["summary"]
    assert (s["calls"], s["open"], s["settled"], s["wins"], s["losses"], s["pushes"]) == (4, 1, 3, 2, 1, 0)
    assert (s["graded_close"], s["beat_close"]) == (2, 1) and s["beat_rate"] == A(0.5)
    assert s["avg_clv_points"] == A(0.015)                              # (0.05 - 0.02) / 2; the unqualified 0.04 is not in it
    assert s["brier_n"] == 2 and s["brier_entry"] == A(0.2034) and s["brier_close"] == A(0.17345)
    assert [r["event"] for r in d["rows"]] == ["Away ev-c @ Home ev-c", "Away ev-b @ Home ev-b", "Away ev-a @ Home ev-a"]      # newest first; the open call is not listed
    a = d["rows"][-1]
    assert a["signal_at"] == "2026-12-01T10:00:00+00:00" and a["entry_cost"] == A(0.5) and a["reference_fair"] == A(0.52) and a["clv_points"] == A(0.05)
    c = d["rows"][0]
    assert c["clv_points"] is None and c["close_fair"] is None and c["result"] == "WIN"
    assert "not a record of profit" in d["note"]


def test_record_by_league_and_as_a_file(ledger):
    nba = ledger.client().get("/api/public-record?environment=demo&sport=nba").json()["summary"]
    assert (nba["calls"], nba["graded_close"]) == (2, 2) and nba["avg_clv_points"] == A(0.015)
    r = ledger.client().get("/api/public-record.csv?environment=demo&sport=nfl")
    assert r.status_code == 200
    lines = r.text.strip().split("\n")
    assert lines[0] == ",".join(audit_ledger.CSV_COLUMNS) and len(lines) == 3          # the header, call c and the open call g
    assert ",unqualified,,,WIN" in lines[1]                                             # unknown stays empty, never 0


def test_record_is_empty_not_zero_before_anything_is_graded(app):
    s = app.client().get("/api/public-record?environment=demo").json()["summary"]
    assert s["calls"] == 0 and s["beat_rate"] is None and s["avg_clv_points"] is None and s["brier_entry"] is None


def test_a_name_that_opens_like_a_formula_is_written_as_text():
    row: Dict[str, Any] = dict.fromkeys(audit_ledger.CSV_COLUMNS)
    row.update(event="=HYPERLINK(1) @ Home", clv_points=-0.02)
    out = audit_ledger.to_csv([row]).split("\n")[1]
    assert "'=HYPERLINK(1) @ Home" in out and ",-0.02," in out


# ---- alerts: Discord and ntfy -------------------------------------------------------------------------------------------
from datetime import datetime, timedelta, timezone

from iridium.alerts import push
from iridium.core.ev import maker_limit_plan
from iridium.models import Event, Pick, VenuePrice

HOOK = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 60
NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)


def pick(key="x", psr=80.0, ev=0.031, tier="A", eligibility="eligible", fair=0.55, raw=0.52, venue="kalshi", maker=True, hours=3.0):
    e = Event(id="ev-" + key, sport="nba", league="nba", home="Harbor City", away="Ridgefield", commence=datetime.now(timezone.utc) + timedelta(hours=hours))
    v = VenuePrice(venue=venue, decimal=1 / (raw + 0.0175), raw_price=raw)
    plan = {"status": "ok", "fair_prob": fair, "contracts": 100.0, "tie_rule": None, "p_tie": 0.0, "p_push": 0.0} if maker else {}
    return Pick(event=e, market="h2h", side="Harbor City", point=None, fair_prob=fair, fair_source="pinnacle", best_venue=v, ev=ev, edge=0.02, kelly_pct=0.01, stake=10.0,
                tier=tier, confluence=70.0, psr=psr, families=[], signals=[], explanation=[], all_venues=[v], eligibility=eligibility, maker_plan=plan)


@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(push.Http, "post", lambda self, url, data=None, json_body=None, headers=None, raw=None, timeout=10.0: box.append({"url": url, "json": json_body, "raw": raw, "headers": headers}) or 204)
    return box


def test_settings_keep_a_discord_webhook_and_refuse_any_other_address(app):
    c = app.client()
    assert c.post("/api/settings", {"discord_webhook": HOOK, "ntfy_topic": "iridium-x7q2", "alert_min_edge": 2.5}).json()["discord_webhook"] == HOOK
    for bad in ("https://example.com/api/webhooks/1/abc", "http://discord.com/api/webhooks/123456789012345678/" + "a" * 60, HOOK + "/../x", "https://discord.com.evil.test/api/webhooks/123456789012345678/" + "a" * 60):
        assert c.post("/api/settings", {"discord_webhook": bad}).json()["discord_webhook"] == HOOK, bad         # what was there stays
    assert c.post("/api/settings", {"ntfy_topic": "has a space"}).json()["ntfy_topic"] == "iridium-x7q2"
    u = c.post("/api/settings", {"alert_min_edge": 999}).json()
    assert u["alert_min_edge"] == 2.5 and c.post("/api/settings", {"discord_webhook": ""}).json()["discord_webhook"] == ""


def test_test_notification_goes_to_discord_and_ntfy(app, sent):
    c = app.client()
    assert "none" in c.post("/api/alerts/test").json() and not sent                  # nothing set up: nothing is sent
    c.post("/api/settings", {"discord_webhook": HOOK, "ntfy_topic": "iridium-x7q2"})
    assert c.post("/api/alerts/test").json() == {"discord": "204", "ntfy": "204"}
    d, n = sent
    assert d["url"] == HOOK and d["json"]["username"] == "Iridium" and "alerts work" in d["json"]["content"] and push.FOOTER in d["json"]["content"]
    assert n["url"] == "https://ntfy.sh/iridium-x7q2" and b"alerts work" in n["raw"]


def test_embed_carries_the_six_fields():
    e = push.discord_embed("[IRIDIUM] Benchmark Signal: Ridgefield @ Harbor City", push.signal_fields(pick(), "Take Ask at 52c", NOW), NOW)
    assert e["title"] == "[IRIDIUM] Benchmark Signal: Ridgefield @ Harbor City" and e["timestamp"] == "2026-12-01T18:00:00+00:00"
    f = {x["name"]: x["value"] for x in e["fields"]}
    assert list(f) == ["Contract", "Target Venue", "Current Quote", "Pinnacle Benchmark", "Action Recipe", "Timestamp"]
    assert f["Contract"] == "Harbor City" and f["Target Venue"] == "kalshi" and f["Current Quote"] == "52c, 53.8% after fees"
    assert f["Pinnacle Benchmark"] == "55.0% no-vig, movement score 80" and f["Action Recipe"] == "Take Ask at 52c" and f["Timestamp"] == "2026-12-01T18:00:00+00:00"
    text = str(e)
    assert "—" not in text and not any(w in text.lower() for w in ("guarantee", "winning", "sharp money", "lock"))


def test_board_alert_needs_the_movement_score_and_the_edge_and_fires_once(app, sent):
    app.client().post("/api/settings", {"discord_webhook": HOOK})
    n = push.Notifier(app.settings, app.store)
    quiet = [pick("lowpsr", psr=74.9, maker=False), pick("lowedge", ev=0.019, maker=False), pick("watch", eligibility="watch_price", maker=False)]
    assert n.alert_board([p for p in quiet if p.eligibility == "eligible"], quiet)["sent"] == 0 and not sent
    good = pick("good", maker=False)
    out = n.alert_board([good], [good])
    assert out["sent"] == 1 and out["channels"] == ["discord"] and len(sent) == 1
    e = sent[0]["json"]["embeds"][0]
    assert e["title"] == "[IRIDIUM] Benchmark Signal: Ridgefield @ Harbor City" and e["fields"][4]["value"] == "Take Ask at 52c"
    assert n.alert_board([good], [good])["sent"] == 0 and len(sent) == 1               # the same call does not alert twice
    app.client().post("/api/settings", {"alert_min_edge": 5})
    other = pick("other", maker=False)
    assert n.alert_board([other], [other])["sent"] == 0                                # 3.1% is under the user's 5%


def test_maker_alert_is_the_three_percent_bid_near_the_ask(app, sent):
    bid = maker_limit_plan(0.55, 100.0, 0.03, 0.0).target_maker_bid_cents
    assert bid == 53                                                                   # 0.55 / 0.53 - 1 = 3.8%; at 54c it is 1.9%
    assert push.maker_bid(pick(raw=0.54)) == 53 and push.maker_bid(pick(raw=0.55)) == 53
    assert push.maker_bid(pick(raw=0.56)) is None                                      # three cents under the ask: not news
    assert push.maker_bid(pick(raw=0.53)) is None and push.maker_bid(pick(raw=0.50)) is None      # at or over the ask is a taker price, not a resting bid
    assert push.maker_bid(pick(raw=0.54, maker=False)) is None and push.maker_bid(pick(raw=0.54, venue="polymarket")) is None
    app.client().post("/api/settings", {"discord_webhook": HOOK})
    n, p = push.Notifier(app.settings, app.store), pick("mk", raw=0.54, eligibility="watch_price")
    out = n.alert_board([], [p])
    assert (out["sent"], out["makers"]) == (0, 1)
    e = sent[0]["json"]["embeds"][0]
    assert e["title"].startswith("[IRIDIUM] Resting Maker Alert") and e["fields"][4]["value"].startswith("Post Limit <= 53c on Kalshi") and "not known here" in e["fields"][4]["value"]
    assert n.alert_board([], [p])["makers"] == 0 and len(sent) == 1


# ---- the free tier's 15-minute delay ------------------------------------------------------------------------------------
from iridium.engine import tier


def test_free_tier_holds_a_signal_for_fifteen_minutes():
    made = lambda m: NOW - timedelta(minutes=m)
    picks = [{"selection_key": "new", "current": {"eligibility": "eligible"}}, {"selection_key": "old", "current": {"eligibility": "eligible"}},
             {"selection_key": "edge", "current": {"eligibility": "eligible"}}, {"selection_key": "price", "current": {"eligibility": "watch_price"}},
             {"selection_key": "unseen", "current": {"eligibility": "eligible"}}]
    first = {"new": made(14.99), "old": made(40), "edge": made(15), "price": made(1)}
    shown, note = tier.split(picks, first, NOW, "trace", "live")
    assert [p["selection_key"] for p in shown] == ["old", "edge", "price"]            # 15 minutes exactly is old enough; a price that is not a signal is never held
    assert note == {"minutes": 15.0, "held": 2, "next_release": (made(14.99) + timedelta(minutes=15)).isoformat()}
    assert tier.split(picks, first, NOW, "core", "live") == (picks, None)             # the paid desk sees everything as it is made
    assert tier.split(picks, first, NOW, "trace", "demo") == (picks, None)            # the demo's synthetic board is never delayed


def test_first_call_is_the_earliest_eligible_decision(ledger):
    first = tier.first_calls(ledger.store, "demo")
    assert first["a:h2h:home"].isoformat() == "2026-12-01T10:00:00+00:00" and "f:h2h:home" not in first      # the later look at call a does not move it


def test_tier_comes_from_the_environment_and_the_board_says_when_it_is_delayed(monkeypatch):
    assert Settings().tier == "core"
    monkeypatch.setenv("IRIDIUM_TIER", "Trace")
    s = Settings()
    assert s.tier == "trace"
    app = server.create_app(s)
    assert app.client().post("/api/scan?sports=nba&mode=demo").status_code == 200
    assert "delayed" not in app.client().get("/api/board").json()                      # a demo board is not delayed


# ---- the plans and the founder seat -------------------------------------------------------------------------------------
def test_founder_seat_is_an_email_with_the_seat_in_its_subject_and_no_promise():
    page = server.landing_page(Settings(contact_email="support.iridiumbusiness@gmail.com"))
    assert 'href="mailto:support.iridiumbusiness@gmail.com?subject=Claim%20Founder%20Beta%20Seat%20($35/mo)"' in page
    assert ">Claim founder seat</a>" in page and "first 50 founder seats at $35 a month for 12 months" in page and "no payment is taken" in page
    assert "15 minutes after it is made" in page and "promises no result" in page and "—" not in page
