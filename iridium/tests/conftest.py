"""Shared test setup. No test may write into the real data folder or see a real key (test_tests_stay_private.py is the judge)."""
import re
from dataclasses import fields
from datetime import date

import pytest

from iridium import config
from iridium.data import licensed, sample


CREDENTIAL = re.compile(r"(_key|_token|_topic|_user|_chat_id|webhook|secret|password)$")


@pytest.fixture(autouse=True)
def private_desk(tmp_path_factory, monkeypatch):
    """Every test gets its own empty data folder and no credentials, whichever folder the suite runs from. config.py reads
    the developer's .env and picks the data folder once, at import, so both are replaced here: without this a test run in
    the owner's folder writes into data/ and hands the owner's Odds API key to any Settings() it builds."""
    d = tmp_path_factory.mktemp("data")
    monkeypatch.setenv("IRIDIUM_DATA_DIR", str(d))            # the launcher reads the variable on every call
    monkeypatch.delenv("IRIDIUM_DB", raising=False)
    monkeypatch.setattr(config, "DATA_DIR", d)                # the funnel file, the source cache and Settings().db_path read this
    monkeypatch.setattr(config.settings, "db_path", d / "iridium.sqlite")
    for f in fields(config.Settings):
        if CREDENTIAL.search(f.name):
            monkeypatch.setenv(f.name.upper(), "")            # a new Settings() reads the variable
            monkeypatch.setattr(config.settings, f.name, "")  # the app's default settings were built at import


@pytest.fixture(autouse=True)
def private_source_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(licensed, "cache_dir", lambda: tmp_path / "sources")


@pytest.fixture(autouse=True)
def release_licence_mode(monkeypatch):
    """Tests run as a release does (commercial), whatever the developer's own .env says. A test that wants the owner's
    mode asks for it by name: Settings(license_mode="personal")."""
    monkeypatch.setenv("LICENSE_MODE", "commercial")


SLATE_DAY = date(2026, 12, 31)


@pytest.fixture(autouse=True)
def one_demo_slate(monkeypatch):
    """The demo slate is drawn from the date, and about one day in seven has no pick that earns a stake, so every test
    that needs one failed on those days (28 December 2026 was one). Tests draw the slate of one fixed day. Start times
    still count from the real clock, so the games are always ahead."""
    drawn = sample.DemoWorld.upcoming_events

    def fixed(self, *a, **kw):
        real, self.today = self.today, SLATE_DAY
        try:
            return drawn(self, *a, **kw)
        finally:
            self.today = real
    monkeypatch.setattr(sample.DemoWorld, "upcoming_events", fixed)
