"""The suite must not pass or fail by the calendar: the demo slate in tests is one fixed day's (conftest.one_demo_slate)."""
from datetime import datetime, timedelta, timezone

from iridium.config import Settings
from iridium.data.sample import DemoWorld
from iridium.data.store import Store
from iridium.engine.scan import run_scan


def test_the_slate_is_the_same_on_any_day():
    now = datetime.now(timezone.utc)
    games = lambda t: [(e.home, e.away) for e in DemoWorld(7, t).upcoming_events(["nba", "nfl"])]
    assert games(now) == games(now + timedelta(days=1)) == games(now + timedelta(days=40))


def test_the_slate_has_a_pick_with_a_stake(tmp_path):
    for sports in (None, ["nba"]):
        s = Settings(db_path=tmp_path / f"{len(sports or [])}.sqlite", demo=True, odds_api_key="", max_stake_pct=0.03)
        res = run_scan(s, Store(s.db_path), sports, "demo")
        assert any(p.stake > 0 for p in res.board.picks), sports
