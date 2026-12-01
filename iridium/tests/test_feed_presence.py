"""Phase 8 judge: Data Health logs books and markets that come and go.

The three Phase 3 sweeps are replayed (24 h, 2 h and 5 min before the start). In the third sweep one book is gone and
one market appears for the first time. Exactly one `disappeared` row and one `market opened` row must be logged, with
the right times, and the disappearance reads "suspended?" for the first 15 minutes and "removed" after that.
"""
import copy
from datetime import timedelta

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import feedpresence as fp
from iridium.engine import proppipe as pp
from iridium.models import Event
from iridium.tests.test_props_pipeline import BASE, COMMENCE, S1, S2, S3, T2, T5, T24


def third_sweep():
    """S3 without BetMGM, and with a market no sweep has carried before (player_rush_yds at DraftKings)."""
    d = copy.deepcopy(S3)
    d["bookmakers"] = [b for b in d["bookmakers"] if b["key"] != "betmgm"]
    dk = next(b for b in d["bookmakers"] if b["key"] == "draftkings")
    dk["markets"].append({"key": "player_rush_yds", "last_update": (T5 - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "outcomes": [{"name": "Over", "description": "Devon Ruiz", "price": 1.9, "point": 68.5}, {"name": "Under", "description": "Devon Ruiz", "price": 1.9, "point": 68.5}]})
    return d


@pytest.fixture
def world(tmp_path):
    s = Settings(db_path=tmp_path / "f.sqlite", odds_api_key="k", license_mode="personal")
    store = Store(s.db_path)
    ev = Event(BASE["id"], "nfl", "americanfootball_nfl", BASE["home_team"], BASE["away_team"], COMMENCE, "live")
    store.upsert_event(ev)
    for payload, at, sid in ((S1, T24, "s1"), (S2, T2, "s2"), (third_sweep(), T5, "s3")):
        pp.ingest(store, s, ev, payload, at, sid)
    return s, store, ev


def test_exactly_one_disappearance_and_one_market_opened_with_the_right_times(world):
    _s, store, ev = world
    events = [dict(r) for r in store.query("SELECT * FROM feed_events ORDER BY id")]
    gone = [e for e in events if e["kind"] == "disappeared"]
    opened = [e for e in events if e["kind"] == "market opened"]
    assert len(gone) == 1 and len(opened) == 1 and len(events) == 2
    assert (gone[0]["book"], gone[0]["event_id"], gone[0]["league"]) == ("betmgm", ev.id, "nfl")
    assert gone[0]["last_seen"] == T2.isoformat() and gone[0]["at"] == T5.isoformat()            # last present in the T-2 h sweep, first found absent in the T-5 min sweep
    assert "player_pass_yds" in gone[0]["note"]
    assert (opened[0]["market_key"], opened[0]["book"], opened[0]["at"]) == ("player_rush_yds", "draftkings", T5.isoformat())


def test_a_disappearance_reads_suspended_for_fifteen_minutes_and_removed_after(world):
    _s, store, _ev = world
    at10 = fp.recent(store, now=T5 + timedelta(minutes=10))
    at20 = fp.recent(store, now=T5 + timedelta(minutes=20))
    assert [e["status"] for e in at10 if e["kind"] == "disappeared"] == ["suspended?"]
    assert [e["status"] for e in at20 if e["kind"] == "disappeared"] == ["removed"]
    assert [e["status"] for e in at20 if e["kind"] == "market opened"] == ["market opened"]
    gone = next(e for e in at10 if e["kind"] == "disappeared")
    assert gone["gap_min"] == 10.0 and "BetMGM" in gone["text"] and "suspended?" in gone["text"]


def test_presence_rows_keep_first_and_last_seen_and_a_replay_changes_nothing(world):
    s, store, ev = world
    rows = {(r["book"], r["market_key"]): dict(r) for r in store.query("SELECT * FROM feed_presence WHERE event_id=?", (ev.id,))}
    dk = rows[("draftkings", "player_pass_yds")]
    assert (dk["first_seen"], dk["last_seen"], dk["league"]) == (T24.isoformat(), T5.isoformat(), "nfl") and dk["n_outcomes"] == 4
    assert rows[("betmgm", "player_pass_yds")]["last_seen"] == T2.isoformat()                      # not carried forward once it is gone
    assert rows[("draftkings", "player_rush_yds")]["first_seen"] == T5.isoformat()
    before = store.query("SELECT COUNT(*) FROM feed_events")[0][0], store.query("SELECT COUNT(*) FROM feed_presence")[0][0]
    pp.ingest(store, s, ev, third_sweep(), T5, "s3")
    assert before == (store.query("SELECT COUNT(*) FROM feed_events")[0][0], store.query("SELECT COUNT(*) FROM feed_presence")[0][0])


def test_a_market_that_was_not_asked_for_is_not_called_disappeared_and_a_return_is_noticed(world):
    s, store, ev = world
    only_td = copy.deepcopy(S3)
    for b in only_td["bookmakers"]:
        b["markets"] = [m for m in b["markets"] if m["key"] == "player_anytime_td"]
    only_td["bookmakers"] = [b for b in only_td["bookmakers"] if b["markets"]]
    n = store.query("SELECT COUNT(*) FROM feed_events")[0][0]
    pp.ingest(store, s, ev, only_td, T5 + timedelta(minutes=2), "s4")                             # a click that fetched one market: the others were simply not requested
    assert store.query("SELECT COUNT(*) FROM feed_events")[0][0] == n
    pp.ingest(store, s, ev, S3, T5 + timedelta(minutes=4), "s5")                                  # BetMGM is quoting again
    back = fp.recent(store, now=T5 + timedelta(minutes=30))
    assert [e["status"] for e in back if e["kind"] == "disappeared"] == ["returned"]


def test_a_book_gone_from_every_game_in_a_league_is_flagged_and_health_shows_it(world, monkeypatch):
    from iridium.dashboard.server import create_app
    s, store, ev = world
    second = Event("g2", "nfl", "americanfootball_nfl", "Dallas Cowboys", "Philadelphia Eagles", COMMENCE, "live")
    store.upsert_event(second)
    pp.ingest(store, s, second, dict(S2, id="g2"), T2, "s2")
    pp.ingest(store, s, second, dict(third_sweep(), id="g2"), T5, "s3")
    summ = fp.summary(store, now=T5 + timedelta(minutes=20))
    assert summ["leagues"]["nfl"]["books_removed"] == ["BetMGM removed"]
    assert "draftkings" in summ["leagues"]["nfl"]["books"] and "betmgm" not in summ["leagues"]["nfl"]["books"] and "player_rush_yds" in summ["leagues"]["nfl"]["markets"]
    assert summ["leagues"]["nfl"]["events"] == 2 and len([e for e in summ["recent"] if e["kind"] == "disappeared"]) == 2
    monkeypatch.setattr(fp, "utcnow", lambda: T5 + timedelta(minutes=20))                        # the health route reads the last 48 hours from the clock: without this the test passes only near the fixture's date
    h = create_app(s).client().get("/api/health").json()["props"]
    assert set(h) >= {"presence", "staleness", "dropped", "crosswalk", "credits"}                 # everything the Data Health panel shows for props
    # the second game re-used the first game's seven players on two other teams: each is queued as "a trade or a namesake", never bound silently
    assert h["presence"]["leagues"]["nfl"]["events"] == 2 and h["crosswalk"]["unmatched"] == 7 and "estimated" in h["credits"] and "actual" in h["credits"]
