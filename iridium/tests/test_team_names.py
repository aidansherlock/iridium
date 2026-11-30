"""Team names across sources: an exact name or a reviewed alias joins two sources, nothing else does. A near miss goes
to a review list instead of being accepted. Audit finding 6 (docs/audit/PHASE0-2026-11-30.md)."""
from datetime import date

import pytest

from iridium.config import Settings
from iridium.data import names as nm
from iridium.data.espn import ESPN
from iridium.data.mlb_statsapi import MLBStatsAPI
from iridium.data.nhl_api import NHLAPI
from iridium.data.store import Store
from iridium.stats.profile import TeamProfile
from iridium.stats.windows import profile_lookup


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "d.sqlite")


# ---------------------------------------------------------------- the rule
def test_an_exact_name_matches_whatever_the_case_or_accents():
    assert nm.match("new york yankees", ["Boston Red Sox", "New York Yankees"]) == "New York Yankees"
    assert nm.match("Montréal Canadiens", ["Montreal Canadiens", "Ottawa Senators"]) == "Montreal Canadiens"


def test_a_team_from_the_same_city_is_not_a_match():
    # the old matcher paired these: half the words are shared
    assert nm.match("Los Angeles Clippers", ["Los Angeles Lakers", "Boston Celtics"]) is None
    assert nm.match("New York Rangers", ["New York Islanders", "New Jersey Devils"]) is None


def test_a_near_spelling_is_not_a_match_until_it_is_reviewed():
    assert nm.match("Los Angeles Clippers", ["LA Clippers", "Los Angeles Lakers"]) is None
    assert nm.match("Oklahoma City Thunder", ["Oklahoma Cty Thunder"]) is None


# ---------------------------------------------------------------- the review list
def test_a_near_miss_is_listed_once_with_its_suggestion(store):
    for _ in range(3):
        assert nm.match("Los Angeles Clippers", ["LA Clippers", "Los Angeles Lakers"], store, "espn") is None
    assert nm.pending(store) == [{"source": "espn", "name": "Los Angeles Clippers", "suggestion": "LA Clippers"}]


def test_a_name_with_nothing_close_is_not_listed(store):
    assert nm.match("Seattle Kraken", ["Boston Bruins", "Dallas Stars"], store, "nhl") is None
    assert nm.pending(store) == []


def test_an_accepted_alias_matches_from_then_on_and_survives_a_restart(store, tmp_path):
    cands = ["LA Clippers", "Los Angeles Lakers"]
    nm.match("Los Angeles Clippers", cands, store, "espn")
    nm.review(store, "espn", "Los Angeles Clippers", accept=True)
    assert nm.pending(store) == []
    assert nm.match("Los Angeles Clippers", cands, store, "espn") == "LA Clippers"
    store.close()
    assert nm.match("Los Angeles Clippers", cands, Store(tmp_path / "d.sqlite"), "espn") == "LA Clippers"


def test_a_rejected_suggestion_stays_unmatched_and_is_not_listed_again(store):
    cands = ["Los Angeles Lakers"]
    nm.match("Los Angeles Clippers", cands, store, "espn")
    assert nm.pending(store)[0]["suggestion"] == "Los Angeles Lakers"
    nm.review(store, "espn", "Los Angeles Clippers", accept=False)
    assert nm.match("Los Angeles Clippers", cands, store, "espn") is None
    assert nm.pending(store) == []


def test_an_alias_belongs_to_the_source_it_was_reviewed_for(store):
    cands = ["LA Clippers"]
    nm.match("Los Angeles Clippers", cands, store, "espn")
    nm.review(store, "espn", "Los Angeles Clippers", accept=True)
    assert nm.match("Los Angeles Clippers", cands, store, "other") is None


def test_an_alias_never_invents_a_team_the_source_does_not_list(store):
    nm.match("Los Angeles Clippers", ["LA Clippers"], store, "espn")
    nm.review(store, "espn", "Los Angeles Clippers", accept=True)
    assert nm.match("Los Angeles Clippers", ["Los Angeles Lakers"], store, "espn") is None


def test_reviewing_a_name_that_is_not_listed_is_an_error(store):
    with pytest.raises(KeyError):
        nm.review(store, "espn", "Los Angeles Clippers", accept=True)


# ---------------------------------------------------------------- the three stats sources use the rule
def test_espn_does_not_hand_back_another_team(store):
    e = ESPN(store)
    e._teams["basketball/nba"] = {"Los Angeles Lakers": {"id": "13"}, "Boston Celtics": {"id": "2"}}
    assert e.find_team("basketball/nba", "Los Angeles Clippers") is None
    assert e.find_team("basketball/nba", "Boston Celtics") == {"id": "2"}
    assert nm.pending(store) == [{"source": "espn", "name": "Los Angeles Clippers", "suggestion": "Los Angeles Lakers"}]


def test_mlb_does_not_hand_back_another_team(store):
    m = MLBStatsAPI(store)
    m._teams = {"New York Mets": {"id": 121}, "Boston Red Sox": {"id": 111}}
    assert m.team_id("New York Yankees") is None
    assert m.team_id("Boston Red Sox") == 111
    assert [p["source"] for p in nm.pending(store)] == ["mlb"]


def test_nhl_does_not_hand_back_another_team(store):
    n = NHLAPI(store)
    n._standings = {"New York Islanders": {"abbr": "NYI"}, "Boston Bruins": {"abbr": "BOS"}}
    assert n.find("New York Rangers") is None
    assert n.find("Boston Bruins") == {"abbr": "BOS"}
    assert [p["source"] for p in nm.pending(store)] == ["nhl"]


# ---------------------------------------------------------------- finding a cached profile by a typed name
def _cache(store, team):
    prof = TeamProfile("nhl", team, date(2026, 11, 30), date(2026, 10, 1))
    store.cache_put(f"profile:nhl:{nm.normalize(team)}", {"profile": prof.to_dict(), "event_id": "e1", "opponent": ""})


def test_a_missing_team_does_not_show_a_neighbours_profile(store):
    _cache(store, "New York Islanders")
    assert profile_lookup(store, Settings(), None, "nhl", "New York Rangers")[0] is None


def test_a_partial_name_finds_the_one_team_it_can_mean(store):
    _cache(store, "New York Islanders")
    _cache(store, "Boston Bruins")
    assert profile_lookup(store, Settings(), None, "nhl", "Islanders")[0].team == "New York Islanders"
    assert profile_lookup(store, Settings(), None, "nhl", "New York Islanders")[0].team == "New York Islanders"


def test_a_partial_name_that_could_mean_two_teams_finds_neither(store):
    _cache(store, "New York Islanders")
    _cache(store, "New York Rangers")
    assert profile_lookup(store, Settings(), None, "nhl", "New York")[0] is None


# ---------------------------------------------------------------- the command
def _args(**kw):
    return type("A", (), {"accept": [], "reject": [], **kw})()


def test_the_command_lists_then_accepts_and_rejects_by_number(tmp_path, capsys):
    from iridium import cli
    s = Settings(db_path=tmp_path / "d.sqlite", demo=True, odds_api_key="")
    store = Store(s.db_path)
    nm.match("Los Angeles Clippers", ["LA Clippers"], store, "espn")
    nm.match("New York Rangers", ["New York Islanders"], store, "nhl")
    store.close()
    assert cli.cmd_names(_args(), s) == 0
    out = capsys.readouterr().out
    assert "1" in out and "Los Angeles Clippers" in out and "LA Clippers" in out and "2" in out and "New York Islanders" in out
    assert cli.cmd_names(_args(accept=[1], reject=[2]), s) == 0
    capsys.readouterr()
    store = Store(s.db_path)
    assert nm.pending(store) == []
    assert nm.match("Los Angeles Clippers", ["LA Clippers"], store, "espn") == "LA Clippers"
    assert nm.match("New York Rangers", ["New York Islanders"], store, "nhl") is None


def test_the_command_refuses_a_number_that_is_not_listed(tmp_path, capsys):
    from iridium import cli
    s = Settings(db_path=tmp_path / "d.sqlite", demo=True, odds_api_key="")
    assert cli.cmd_names(_args(accept=[4]), s) == 2
    assert "4" in capsys.readouterr().out
