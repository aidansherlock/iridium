"""Fix 7 of the new-user round: the install check answers in plain words, with what to do, and never needs the network unless asked."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data import http as http_mod
from iridium.data.store import Store
from iridium.newuser import doctor

KEY = "0123456789abcdef0123456789abcdef"


def must_not(*a, **k):
    raise AssertionError("this check must not use the network")


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    return s, Store(s.db_path)


def by_id(r):
    return {c["id"]: c for c in r["checks"]}


def test_a_healthy_install_has_nothing_to_fix(desk):
    s, st = desk
    r = doctor.run(s, st, ask_key=must_not, reach=must_not)
    assert r["ok"] is True and r["problems"] == 0 and r["net"] is False
    c = by_id(r)
    assert set(c) >= {"python", "files", "data_folder", "database", "odds_key", "download_mark"}
    assert all(x["ok"] and x["fix"] == "" for x in c.values())
    assert c["odds_key"]["level"] == "info" and "demo mode" in c["odds_key"]["plain"]      # no key is a state, not a fault


def test_a_data_folder_that_cannot_be_written_is_said_in_plain_words_with_the_fix(desk, monkeypatch):
    s, st = desk
    monkeypatch.setattr(doctor, "_writable", lambda folder: "PermissionError")
    r = doctor.run(s, st)
    c = by_id(r)["data_folder"]
    assert r["ok"] is False and r["problems"] == 1
    assert c["ok"] is False and c["level"] == "problem"
    assert "cannot write to its data folder" in c["plain"] and "would not be saved" in c["plain"]
    assert "Move the Iridium folder" in c["fix"]
    for word in ("Traceback", "errno", "Exception", "PermissionError"):                    # words for a person, not for a log
        assert word not in c["plain"] and word not in c["fix"]


def test_a_database_that_will_not_open_is_reported_not_raised(desk):
    s, _st = desk

    class Broken:
        def schema_version(self):
            raise RuntimeError("database is locked")

        def stats(self):
            return {}
    r = doctor.run(s, Broken())
    c = by_id(r)["database"]
    assert r["ok"] is False and c["ok"] is False and "could not be opened" in c["plain"] and "backups" in c["fix"]


def test_without_being_asked_it_never_touches_the_network_even_with_a_key(tmp_path, monkeypatch):
    monkeypatch.setattr(http_mod.Http, "request", must_not)
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key=KEY)
    r = doctor.run(s, Store(s.db_path), ask_key=must_not, reach=must_not)
    assert r["ok"] is True and "An API key is saved" in by_id(r)["odds_key"]["plain"]
    assert "stats" not in by_id(r)
    assert create_app(s).client().get("/api/doctor").status_code == 200       # the route's default is local checks only


def test_asked_to_it_tests_the_key_and_the_stats_source(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key=KEY)
    st = Store(s.db_path)
    seen = []
    good = doctor.run(s, st, net=True, ask_key=lambda k: (seen.append(k), {"ok": True, "remaining": 312})[1], reach=lambda url: 200)
    assert seen == [KEY] and good["ok"] is True and good["problems"] == 0
    assert "312 credits are left" in by_id(good)["odds_key"]["plain"] and by_id(good)["stats"]["ok"] is True
    for c in good["checks"]:
        assert KEY not in c["plain"] and KEY not in c["fix"]


def test_a_key_the_feed_no_longer_accepts_is_a_problem_with_the_way_to_fix_it(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key=KEY)
    r = doctor.run(s, Store(s.db_path), net=True, ask_key=lambda k: {"ok": False, "why": "rejected"}, reach=lambda url: 200)
    c = by_id(r)["odds_key"]
    assert r["ok"] is False and c["level"] == "problem" and "no longer accepts the saved key" in c["plain"] and "Paste your key again in Settings" in c["fix"]


def test_no_internet_is_a_warning_not_a_broken_install(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key=KEY)

    def down(url):
        raise OSError("no route to host")
    r = doctor.run(s, Store(s.db_path), net=True, ask_key=lambda k: {"ok": False, "why": "unreachable"}, reach=down)
    c = by_id(r)
    assert r["ok"] is True and r["problems"] == 2                                # nothing is broken; two things could not be checked
    assert c["odds_key"]["level"] == "warning" and c["stats"]["level"] == "warning"
    assert "keeps working" in c["odds_key"]["fix"] and "not affected" in c["stats"]["fix"]
