"""The audited record, the alert channels and the delayed tier, each against answers worked out by hand."""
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
    row = dict.fromkeys(audit_ledger.CSV_COLUMNS)
    row.update(event="=HYPERLINK(1) @ Home", clv_points=-0.02)
    out = audit_ledger.to_csv([row]).split("\n")[1]
    assert "'=HYPERLINK(1) @ Home" in out and ",-0.02," in out
