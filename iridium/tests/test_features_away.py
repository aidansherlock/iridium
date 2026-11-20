"""Improvement round, item 3: a desk that stopped scanning is asked why, once, and the answer stays on the machine."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import diagnostics
from iridium.features import away

NOW = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    return s, Store(s.db_path)


def scanned(store, days_ago, now=NOW):
    t = (now - timedelta(days=days_ago)).isoformat()
    store.execute("INSERT INTO scans (started, finished, environment, status) VALUES (?,?,?,?)", (t, t, "demo", "complete"))


def test_a_desk_that_never_scanned_is_not_asked(desk):
    _s, st = desk
    assert away.state(st, NOW) == {"ask": False, "days": None, "reasons": away.state(st, NOW)["reasons"]}


@pytest.mark.parametrize("days,ask", [(0, False), (3, False), (6, False), (7, True), (8, True), (40, True)])
def test_it_asks_only_after_a_week_without_a_scan(desk, days, ask):
    _s, st = desk
    scanned(st, 30 + days); scanned(st, days)                 # the LATEST scan is what counts
    got = away.state(st, NOW)
    assert got["ask"] is ask and got["days"] == days


def test_the_four_reasons_are_the_ones_in_the_brief(desk):
    _s, st = desk
    assert [r["label"] for r in away.state(st, NOW)["reasons"]] == ["Too hard to set up", "Missing a feature", "Didn't find value", "Other"]


def test_once_shown_it_is_quiet_for_a_month_answered_or_not(desk):
    _s, st = desk
    scanned(st, 10)
    assert away.state(st, NOW)["ask"]
    away.shown(st, NOW)                                        # dismissed without an answer
    assert not away.state(st, NOW)["ask"]
    assert not away.state(st, NOW + timedelta(days=29))["ask"]
    assert away.state(st, NOW + timedelta(days=30))["ask"]     # still not scanning a month on: one more ask


def test_an_answer_is_kept_and_also_starts_the_quiet_month(desk):
    _s, st = desk
    scanned(st, 9)
    row = away.answer(st, "feature", "ignored for a listed reason", NOW)
    assert row == {"at": "2026-11-19T12:00:00+00:00", "days_away": 9, "reason": "feature", "label": "Missing a feature", "text": ""}
    assert away.answers(st) == [row] and not away.state(st, NOW)["ask"]


def test_free_text_is_only_for_other_and_is_trimmed(desk):
    _s, st = desk
    scanned(st, 9)
    row = away.answer(st, "other", "  the setup\n video   was too long " + "x" * 900, NOW)
    assert row["text"].startswith("the setup video was too long x") and len(row["text"]) == away.TEXT_MAX


def test_an_unknown_reason_is_refused(desk):
    _s, st = desk
    with pytest.raises(ValueError):
        away.answer(st, "because", "", NOW)
    assert away.answers(st) == []


def test_only_the_last_fifty_answers_are_kept(desk):
    _s, st = desk
    scanned(st, 9)
    for i in range(away.KEEP + 5):
        away.answer(st, "other", f"n{i}", NOW)
    kept = away.answers(st)
    assert len(kept) == away.KEEP and kept[0]["text"] == "n5" and kept[-1]["text"] == f"n{away.KEEP + 4}"


def test_a_damaged_record_reads_as_empty_not_as_an_error(desk):
    _s, st = desk
    st.meta_set("away_answers", "{not json")
    st.meta_set("away_asked_at", "yesterday-ish")
    scanned(st, 9)
    assert away.answers(st) == [] and away.state(st, NOW)["ask"]


def test_the_routes(desk):
    s, st = desk
    c = create_app(s).client()
    assert c.get("/api/away").json()["ask"] is False             # no scan yet
    t = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    st.execute("INSERT INTO scans (started, finished, environment, status) VALUES (?,?,?,?)", (t, t, "demo", "complete"))
    assert c.get("/api/away").json()["ask"] is True
    assert c.get("/api/away").json()["ask"] is True              # reading it never marks it asked
    assert c.post("/api/away", json={"shown": True}).status_code == 200
    assert c.get("/api/away").json()["ask"] is False
    assert c.post("/api/away", json={"reason": "value"}).json()["saved"]["label"] == "Didn't find value"
    assert c.post("/api/away", json={"reason": "nope"}).status_code == 400
    assert c.post("/api/away", json={}).status_code == 400
    assert len(away.answers(st)) == 1


def test_answers_ride_along_in_the_feedback_diagnostics_and_nowhere_when_there_are_none(desk):
    s, st = desk
    assert "away_answers" not in diagnostics.bundle(st, s)
    scanned(st, 12)
    away.answer(st, "other", "could not find my book, token=abc123secret", NOW)
    b = diagnostics.bundle(st, s)
    assert b["away_answers"][0]["reason"] == "other" and b["away_answers"][0]["days_away"] == 12
    assert "abc123secret" not in json.dumps(b)                   # the same redaction as the rest of the diagnostics
