"""The licensed player table (nflverse, for NFL player IDs) is fetched only when the owner asks: by the command
`python -m iridium props-seed`, or inside a prop sweep he has switched on. Never when the app starts, and never on a
prop click. Aidan's decision of 1 December 2026."""
import time

from iridium import cli
from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.engine import proppipe


def settings(tmp_path, **kw):
    return Settings(db_path=tmp_path / "d.sqlite", odds_api_key="test-key-not-real", kalshi_logger_enabled=False, **kw)


def record(monkeypatch):
    calls = []
    monkeypatch.setattr(proppipe, "seed_licensed", lambda store, s, sport, adapter=None, max_age_h=24.0: calls.append((sport, max_age_h)) or 3)
    return calls


def test_starting_the_app_fetches_nothing(tmp_path, monkeypatch):
    calls = record(monkeypatch)
    app = create_app(settings(tmp_path))
    server = app.serve("127.0.0.1", 0)
    try:
        time.sleep(0.5)                                     # a start-up thread would have run by now
        assert calls == []
        assert not hasattr(app, "start_licensed_seed")
    finally:
        app.state["shutdown"] = True
        server.server_close()


def test_the_command_fetches_for_each_league_now_and_says_what_it_did(tmp_path, monkeypatch, capsys):
    calls = record(monkeypatch)
    assert cli.cmd_props_seed(None, settings(tmp_path, sports=["nfl", "nba"])) == 0
    assert calls == [("nfl", 0.0), ("nba", 0.0)]            # asked for by a person: not held back by the once-a-day limit
    out = capsys.readouterr().out
    assert "nfl" in out and "3" in out


def test_the_command_is_on_the_command_line():
    assert cli.build_parser().parse_args(["props-seed"]).fn is cli.cmd_props_seed
