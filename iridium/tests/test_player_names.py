"""Player names on the player page and on a prop price: the same name, or the one player on the list the words can mean.
A similar name is never accepted. The other half of audit finding 6 (docs/audit/PHASE0-2026-11-30.md); the rule is the
one the props line uses (iridium/data/players.py)."""
from datetime import date

from iridium.data import players as pl
from iridium.stats import windows as win
from iridium.stats.profile import PlayerGame, PlayerInfo, TeamProfile


def team(*names, sport="nba"):
    prof = TeamProfile(sport, "Team", date(2026, 11, 30), date(2026, 10, 1))
    for n in names:
        prof.add_player_game(n, PlayerGame(date(2026, 11, 20), "Opponent", True, {"PTS": 20.0}), PlayerInfo(n))
    return prof


def rows(*names):
    return {"player_points": [{"player": n, "stat": "PTS", "line": 20.5 + i, "over": [], "under": []} for i, n in enumerate(names)]}


# ---------------------------------------------------------------- the rule
def test_a_similar_name_is_not_this_player():
    # the old matcher paired each of these: a shared surname was enough
    assert win._find_player(team("Jaylin Williams", "Chet Holmgren"), "Jalen Williams") is None
    assert win._find_player(team("Stephen Curry", "Draymond Green"), "Seth Curry") is None
    assert win._find_player(team("Connor McDavid", "Leon Draisaitl", sport="nhl"), "Connor Murphy") is None


def test_the_same_name_matches_whatever_the_case_accents_or_dots():
    assert win._find_player(team("Nikola Jokić"), "nikola jokic") == "Nikola Jokić"
    assert win._find_player(team("A.J. Brown", sport="nfl"), "AJ Brown") == "A.J. Brown"
    assert win._find_player(team("Tim Hardaway Jr."), "Tim Hardaway Jr") == "Tim Hardaway Jr."
    assert win._find_player(team("De'Aaron Fox"), "DeAaron Fox") == win._find_player(team("De'Aaron Fox"), "De’Aaron Fox") == "De'Aaron Fox"


def test_a_suffix_is_kept_apart_from_the_name():
    assert pl.split_name("Will Smith Jr.") == ("will smith", "jr") and pl.split_name("Will Smith") == ("will smith", "")
    assert pl.split_name("Ronald Acuña Jr.") == pl.split_name("Ronald Acuna Jr") == ("ronald acuna", "jr")
    assert pl.split_name("Kenneth Walker III") == ("kenneth walker", "iii")
    assert pl.split_name("A.J. Brown") == pl.split_name("AJ Brown") == ("aj brown", "")          # dotted initials are one word


def test_a_dropped_suffix_matches_when_one_player_fits_and_two_suffixes_are_two_people():
    assert win._find_player(team("Tim Hardaway Jr.", "Luka Doncic"), "Tim Hardaway") == "Tim Hardaway Jr."
    assert win._find_player(team("Tim Hardaway", "Luka Doncic"), "Tim Hardaway Jr.") == "Tim Hardaway"
    assert win._find_player(team("Tim Hardaway Sr."), "Tim Hardaway Jr.") is None


def test_a_surname_or_an_initial_matches_only_when_one_player_fits():
    assert win._find_player(team("Connor McDavid", "Leon Draisaitl", sport="nhl"), "McDavid") == "Connor McDavid"
    assert win._find_player(team("Patrick Mahomes", "Travis Kelce", sport="nfl"), "P. Mahomes") == "Patrick Mahomes"
    assert win._find_player(team("Jalen Williams", "Jaylin Williams"), "Williams") is None
    assert win._find_player(team("Jalen Williams", "Jaylin Williams"), "J. Williams") is None


def test_how_a_name_matched_is_reported():
    roster = ["Jalen Williams", "Jaylin Williams", "Chet Holmgren"]
    assert pl.match_player("Jalen Williams", roster) == ("Jalen Williams", "exact")
    assert pl.match_player("jalen williams", roster) == ("Jalen Williams", "normalised")
    assert pl.match_player("Holmgren", roster) == ("Chet Holmgren", "context")
    assert pl.match_player("Williams", roster) == (None, "ambiguous")
    assert pl.match_player("Jalyn Williams", roster) == (None, "unmatched")       # a near spelling of two of them
    assert pl.match_player("AJ Brown", ["A.J. Brown"]) == ("A.J. Brown", "normalised")
    assert pl.match_player("tim hardaway jr", ["Tim Hardaway Jr", "Tim Hardaway Jr."]) == (None, "ambiguous")     # two entries under one name
    assert pl.match_player("J.", ["Jalen Williams"]) == (None, "unmatched")       # an initial alone names nobody


# ---------------------------------------------------------------- the player page
def test_the_player_page_does_not_show_a_namesakes_numbers():
    prof = team("Stephen Curry", "Draymond Green")
    assert win.player_report(prof, None, "Seth Curry") is None
    assert win.player_report(prof, None, "stephen curry")["player"] == "Stephen Curry"


# ---------------------------------------------------------------- the prop price
def test_a_price_is_bound_to_its_own_player_not_the_first_name_that_fits():
    props = rows("Michael Carter", "Michael Carter II")              # two players, one game
    assert win._prop_for(props, "Michael Carter II", "PTS")["line"] == 21.5
    assert win._prop_for(props, "Michael Carter", "PTS")["line"] == 20.5


def test_a_price_binds_across_accents_and_a_dropped_suffix():
    assert win._prop_for(rows("Nikola Jokic"), "Nikola Jokić", "PTS")["line"] == 20.5
    assert win._prop_for(rows("Jaren Jackson Jr"), "Jaren Jackson Jr.", "PTS")["line"] == 20.5
    assert win._prop_for(rows("Jaren Jackson"), "Jaren Jackson Jr.", "PTS")["line"] == 20.5


def test_a_price_for_a_similar_or_an_unclear_name_binds_nothing():
    assert win._prop_for(rows("Jaylin Williams"), "Jalen Williams", "PTS") is None
    assert win._prop_for(rows("Jalen Williams", "Jaylin Williams"), "Williams", "PTS") is None
    assert win._prop_for(rows("Jalen Williams"), "Jalen Williams", "REB") is None                 # another stat's price is not this one
