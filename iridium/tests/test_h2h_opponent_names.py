"""The head-to-head split on the player and team pages counts a game only when its opponent IS the opponent: the same
name, case, punctuation and accents aside. That is the rule the signals already use (stats/matchup.py head_to_head), and
the data sources write this game's opponent under its own name for it. A name that merely shares words is another team."""
from datetime import date

from iridium.stats import windows as win
from iridium.stats.profile import PlayerGame

SEASON = date(2026, 10, 1)


def games(*opponents):
    return [(PlayerGame(date(2026, 11, 1 + i), o, True, {"PTS": 20.0}), 20.0) for i, o in enumerate(opponents)]


def h2h(opponents, opponent):
    return [p[0].opponent for p in win.select_window(games(*opponents), "H2H", opponent, SEASON)]


def test_a_school_is_not_the_school_that_shares_its_name():
    # college sources name the other opponents by school; the old check counted any name whose words all appeared
    assert h2h(["Kansas", "Kansas State Wildcats", "Baylor"], "Kansas State Wildcats") == ["Kansas State Wildcats"]
    assert h2h(["Ohio", "Ohio State Buckeyes"], "Ohio State Buckeyes") == ["Ohio State Buckeyes"]
    assert h2h(["Michigan", "Michigan State"], "Central Michigan Chippewas") == []
    assert h2h(["Miami", "Miami (OH) RedHawks"], "Miami (OH) RedHawks") == ["Miami (OH) RedHawks"]


def test_a_city_two_teams_share_is_not_either_team():
    assert h2h(["New York", "New York Rangers", "New York Islanders"], "New York Rangers") == ["New York Rangers"]
    assert h2h(["Los Angeles"], "Los Angeles Kings") == []


def test_a_mascot_several_schools_share_is_not_any_one_of_them():
    assert h2h(["Wildcats", "Kansas State Wildcats"], "Kansas State Wildcats") == ["Kansas State Wildcats"]
    assert h2h(["Kentucky Wildcats"], "Kansas State Wildcats") == []


def test_the_same_name_counts_whatever_the_case_accents_or_dots():
    assert h2h(["Montréal Canadiens", "Ottawa Senators"], "Montreal Canadiens") == ["Montréal Canadiens"]
    assert h2h(["St. Louis Blues"], "st louis blues") == ["St. Louis Blues"]
    assert h2h(["Texas A&M Aggies", "Texas Longhorns"], "Texas A&M Aggies") == ["Texas A&M Aggies"]


def test_no_opponent_means_no_head_to_head():
    assert h2h(["Boston Bruins"], None) == []
    assert h2h(["?"], "") == []
    assert h2h(["?"], "-") == []                           # two names with no letters are not one team


def test_the_team_page_split_uses_the_same_rule():
    rows = [{"opponent": o, "date": f"2026-11-{i + 1:02d}"} for i, o in enumerate(["Kansas", "Kansas State Wildcats", "kansas state wildcats"])]
    got = win.select_team_window(rows, "H2H", "Kansas State Wildcats", SEASON)
    assert [r["opponent"] for r in got] == ["Kansas State Wildcats", "kansas state wildcats"]


def test_the_player_page_reports_only_the_real_head_to_head_games():
    logs = [p[0] for p in games("Kansas", "Kansas", "Kansas State Wildcats")]
    out = win.player_windows(logs, "PTS", 19.5, "Kansas State Wildcats", date(2026, 11, 30), SEASON, "ncaamb", "H2H")
    assert {w["key"]: w["n"] for w in out["windows"]}["H2H"] == 1
