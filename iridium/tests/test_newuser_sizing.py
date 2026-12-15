"""Fix 9 of the new-user round: a new desk starts at half size; anyone who already had their own numbers keeps them."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine.scan import apply_user_settings, run_scan
from iridium.journal import Journal
from iridium.newuser import sizing


@pytest.fixture()
def clean_env(monkeypatch):
    monkeypatch.delenv("KELLY_FRACTION", raising=False)
    monkeypatch.delenv("MAX_STAKE_PCT", raising=False)


BANK = 100000.0


def desk(tmp_path, **kw):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", **kw)
    return s, Store(s.db_path)


def test_a_new_desk_starts_at_half_the_standard_size(tmp_path, clean_env):
    s, st = desk(tmp_path)
    assert (s.kelly_fraction, s.max_stake_pct) == (0.25, 0.03)                 # the standard, from config
    mine = apply_user_settings(s, st)
    assert (mine.kelly_fraction, mine.max_stake_pct) == (0.125, 0.015)
    assert (s.kelly_fraction, s.max_stake_pct) == (0.25, 0.03)                 # the app's own settings object is never edited
    status = create_app(s).client().get("/api/status").json()
    assert status["kelly_fraction"] == 0.125 and status["max_stake_pct"] == 0.015
    assert status["sizing"]["kelly_source"] == "starter" and status["sizing"]["max_source"] == "starter"
    assert status["sizing"]["starter"] == {"kelly_fraction": 0.125, "max_stake_pct": 0.015} and status["sizing"]["standard"] == {"kelly_fraction": 0.25, "max_stake_pct": 0.03}


def test_a_desk_that_finished_setup_before_this_version_keeps_what_it_had(tmp_path, clean_env):
    s, st = desk(tmp_path)
    st.meta_set("user_settings", '{"bankroll": 2500, "unit_size": 25, "setup_done": true, "my_books": ["draftkings"]}')   # exactly what an older version saved: no sizing keys
    mine = apply_user_settings(s, st)
    assert (mine.kelly_fraction, mine.max_stake_pct) == (0.25, 0.03)
    status = create_app(s).client().get("/api/status").json()
    assert status["kelly_fraction"] == 0.25 and status["max_stake_pct"] == 0.03 and status["sizing"]["kelly_source"] == "standard"


def test_numbers_set_in_the_env_file_win_over_the_starter_size(tmp_path, monkeypatch):
    monkeypatch.setenv("KELLY_FRACTION", "0.5")
    monkeypatch.delenv("MAX_STAKE_PCT", raising=False)
    s, st = desk(tmp_path)
    eff = sizing.effective(s, Journal(st).settings())
    assert eff["kelly_fraction"] == (0.5, "env")                               # the user set this themselves, in the file
    assert eff["max_stake_pct"] == (0.015, "starter")                          # the one they did not set still starts small


def test_the_first_run_dialog_saves_the_choice_and_it_is_then_the_users(tmp_path, clean_env):
    s, st = desk(tmp_path)
    c = create_app(s).client()
    # saved unchanged: the starter numbers become the user's own, and stay after setup is done
    c.post("/api/settings", json={"setup_done": True, "bankroll": 1000, "kelly_fraction": 0.125, "max_stake_pct": 0.015})
    eff = sizing.effective(s, Journal(st).settings())
    assert eff["kelly_fraction"] == (0.125, "yours") and eff["max_stake_pct"] == (0.015, "yours")
    # raised later in Settings
    c.post("/api/settings", json={"kelly_fraction": 0.25, "max_stake_pct": 0.03})
    mine = apply_user_settings(s, st)
    assert (mine.kelly_fraction, mine.max_stake_pct) == (0.25, 0.03)
    assert c.get("/api/status").json()["sizing"]["kelly_source"] == "yours"


def test_a_user_who_skips_the_fields_is_not_silently_moved_to_the_standard_size(tmp_path, clean_env):
    """An older page, or a script, that saves setup without the two fields: the desk is no longer new, so it prices at the
    standard size. That is the same thing every existing desk does; it is pinned so it is a decision, not an accident."""
    s, st = desk(tmp_path)
    create_app(s).client().post("/api/settings", json={"setup_done": True, "bankroll": 1000})
    assert sizing.effective(s, Journal(st).settings())["kelly_fraction"] == (0.25, "standard")


@pytest.mark.parametrize("bad", [0, -0.1, 1.5, "lots", 0.0001])
def test_a_number_out_of_range_is_ignored_and_the_old_one_stays(tmp_path, clean_env, bad):
    s, st = desk(tmp_path)
    c = create_app(s).client()
    c.post("/api/settings", json={"setup_done": True, "kelly_fraction": 0.125, "max_stake_pct": 0.015})
    c.post("/api/settings", json={"kelly_fraction": bad, "max_stake_pct": bad if bad in (0, -0.1, "lots", 0.0001) else 0.9})
    eff = sizing.effective(s, Journal(st).settings())
    assert eff["kelly_fraction"] == (0.125, "yours") and eff["max_stake_pct"] == (0.015, "yours")


def test_the_starter_size_is_what_a_new_desks_scan_actually_stakes_with(tmp_path, clean_env):
    # The demo slate is seeded by the date. The bankroll is large so the venue's minimum order never hides a small stake
    # (at 1,000 the 2026-11-16 slate sized nothing); a day whose slate has no edge at all skips the comparison, visibly.
    s, st = desk(tmp_path, bankroll=BANK)
    plan = run_scan(s, st, ["nba", "nhl", "nfl", "mlb"], mode="demo", log_to_ledger=False, settle=False).to_dict()["board"]["picks"]
    c = create_app(s).client()
    board = c.get("/api/board").json()
    assert c.get("/api/status").json()["last_user"]["kelly_fraction"] == 0.125
    staked = [p for p in board["picks"] if float(p.get("stake") or 0) > 0]
    if not staked:
        pytest.skip("today's demo slate has no row with an edge, so there is no stake to compare")
    assert max(float(p["stake"]) for p in staked) <= BANK * 0.015 + 0.01        # nothing above 1.5% of bankroll

    def fractions(picks):
        """Share of full Kelly each staked row was sized at, for rows no cap or venue limit cut down."""
        free = [p for p in picks if float(p.get("stake") or 0) > 0 and (p.get("portfolio") or {}).get("full_kelly") and p["portfolio"].get("binding") is None]
        return [p["kelly_pct"] / p["portfolio"]["full_kelly"] for p in free]

    assert fractions(plan) and all(f == pytest.approx(0.125) for f in fractions(plan))          # the scan's plan: every row at one-eighth Kelly
    assert all(f <= 0.125 + 1e-9 for f in fractions(staked))                                    # the screen shows the ticket's stake, never more
    # The standard size sizes every row at twice that share. The stakes themselves are not compared row by row: each demo
    # scan draws a new price tick, so a row with a thin edge can have a smaller edge, and a smaller stake, the second time
    # (2026-11-27: Colorado's edge went from 0.42% to 0.13% between the two scans and its stake from 75.92 to 47.61).
    Journal(st).save_settings({"setup_done": True, "bankroll": BANK, "kelly_fraction": 0.25, "max_stake_pct": 0.03})
    plan = run_scan(s, st, ["nba", "nhl", "nfl", "mlb"], mode="demo", log_to_ledger=False, settle=False).to_dict()["board"]["picks"]
    again = [p for p in create_app(s).client().get("/api/board").json()["picks"] if float(p.get("stake") or 0) > 0]
    assert fractions(plan) and all(f == pytest.approx(0.25) for f in fractions(plan))
    assert max(float(p["stake"]) for p in again) <= BANK * 0.03 + 0.01


def test_the_shipped_env_example_does_not_set_the_size_for_everyone():
    """install.py copies .env.example to .env. If the example set KELLY_FRACTION or MAX_STAKE_PCT, every new install would
    count as having chosen its own size (rule 2) and the starter size would never apply to anyone."""
    from iridium import config
    example = config.ROOT / ".env.example"
    vals = config.read_env_file(example)
    assert "KELLY_FRACTION" not in vals and "MAX_STAKE_PCT" not in vals
    assert "BANKROLL" in vals                                                    # the file is still the real example
