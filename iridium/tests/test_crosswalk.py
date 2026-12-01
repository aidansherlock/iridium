"""The player crosswalk on a tmp database: one ID per player across feeds, an unmatched queue instead of a silent bind,
and the bind rate on the names in the recorded prop fixtures (Phase 1's baseline, re-run)."""
import json
from pathlib import Path

from iridium.data import players as pl
from iridium.data.store import SCHEMA_VERSION, Store

FIX = Path(__file__).parent / "fixtures"
KC, BUF, ARI = "Kansas City Chiefs", "Buffalo Bills", "Arizona Cardinals"


def names_in(fixture):
    d = json.loads((FIX / fixture).read_text(encoding="utf-8"))
    return d, sorted({o["description"] for bm in d["bookmakers"] for m in bm["markets"] for o in m["outcomes"] if o.get("description")})


def test_schema_has_the_crosswalk_tables(tmp_path):
    st = Store(tmp_path / "x.sqlite")
    assert st.schema_version() == SCHEMA_VERSION == 6
    tables = {r[0] for r in st.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"players", "player_aliases", "player_unmatched"} <= tables


def test_name_splitting_keeps_the_suffix_apart_and_folds_accents_and_initials():
    assert pl.split_name("Will Smith Jr.") == ("will smith", "jr") and pl.split_name("Will Smith") == ("will smith", "")
    assert pl.split_name("Ronald Acuña Jr.") == pl.split_name("Ronald Acuna Jr") == ("ronald acuna", "jr")
    assert pl.split_name("A.J. Brown") == pl.split_name("AJ Brown") == ("aj brown", "") and pl.split_name("Kenneth Walker III") == ("kenneth walker", "iii")
    assert pl.entity_kind("No Touchdown") == "no_scorer" and pl.entity_kind("Kansas City Chiefs D/ST") == "team" and pl.entity_kind("Arizona Cardinals Defense") == "team"
    assert pl.entity_kind("Justin Fields") is None and pl.entity_kind("Jalen Chatfield") is None


def test_a_first_sighting_is_a_new_player_and_a_second_game_narrows_his_team(tmp_path):
    cw = pl.Crosswalk(Store(tmp_path / "x.sqlite"))
    a = cw.resolve("Devon Ruiz", "nfl", "odds_api", [KC, BUF], "e1")
    assert a.player_id.startswith("nfl:h:") and a.confidence == "exact"
    again = cw.resolve("Devon Ruiz", "nfl", "odds_api", [KC, BUF], "e1")
    assert again.player_id == a.player_id                                            # replaying a feed changes nothing
    b = cw.resolve("Devon Ruiz", "nfl", "kalshi", [ARI, KC], "e2")                    # the next game shares only Kansas City
    assert b.player_id == a.player_id
    assert json.loads(cw.store.query("SELECT team FROM players WHERE id=?", (a.player_id,))[0][0]) == [KC]
    gone = cw.resolve("Devon Ruiz", "nfl", "odds_api", [ARI, BUF], "e3")              # neither team: a trade or a namesake, not decided silently
    assert gone.player_id is None and "trade or a namesake" in gone.reason
    assert [u["raw"] for u in cw.unmatched()] == ["Devon Ruiz"] and cw.stats()["players"] == 1


def test_suffix_pairs_stay_two_players_and_a_dropped_suffix_binds_by_context(tmp_path):
    cw = pl.Crosswalk(Store(tmp_path / "x.sqlite"))
    jr = cw.resolve("Will Smith Jr.", "nfl", "odds_api", [KC, BUF])
    plain = cw.resolve("Will Smith", "nfl", "odds_api", [KC, BUF])
    assert jr.player_id != plain.player_id and plain.confidence == "exact"
    cw2 = pl.Crosswalk(Store(tmp_path / "y.sqlite"))
    cw2.seed("nfl", [{"id": "00-0036000", "name": "Michael Pittman Jr.", "team": KC, "position": "WR", "ids": {"gsis_id": "00-0036000"}}], "nflverse")
    got = cw2.resolve("Michael Pittman", "nfl", "odds_api", [KC, BUF])                # the feed dropped "Jr.": one player on these teams fits
    assert (got.player_id, got.confidence, got.display) == ("nfl:00-0036000", "context", "Michael Pittman Jr.")
    assert cw2.resolve("Michael Pittman Sr.", "nfl", "odds_api", [KC, BUF]).player_id != "nfl:00-0036000"      # Sr. against Jr.: another person


def test_surname_only_binds_when_unique_and_queues_when_not(tmp_path):
    cw = pl.Crosswalk(Store(tmp_path / "x.sqlite"))
    cw.seed("nfl", [{"id": "1", "name": "Patrick Mahomes", "team": KC}, {"id": "2", "name": "Josh Allen", "team": BUF}, {"id": "3", "name": "Keon Allen", "team": KC},
                    {"id": "4", "name": "Josh Allen", "team": "Jacksonville Jaguars"}], "nflverse")
    assert cw.resolve("P. Mahomes", "nfl", "kalshi", [KC, BUF]).player_id == "nfl:1"
    assert cw.resolve("Mahomes", "nfl", "kalshi", [KC, BUF]).confidence == "context"
    amb = cw.resolve("Allen", "nfl", "kalshi", [KC, BUF])
    assert amb.player_id is None and "more than one player" in amb.reason
    assert cw.resolve("Josh Allen", "nfl", "odds_api", [KC, BUF]).player_id == "nfl:2"       # the namesake in Jacksonville is not on these teams
    assert cw.resolve("Josh Allen", "nfl", "odds_api", ["Jacksonville Jaguars", "Tennessee Titans"]).player_id == "nfl:4"
    assert cw.resolve("Connor Murphy", "nhl", "kalshi", ["Edmonton Oilers", "Carolina Hurricanes"], create=False).player_id is None      # never a near spelling of Connor McDavid
    assert {u["raw"] for u in cw.unmatched()} == {"Allen", "Connor Murphy"}


def test_a_manual_link_wins_and_clears_the_queue(tmp_path):
    cw = pl.Crosswalk(Store(tmp_path / "x.sqlite"))
    cw.seed("nfl", [{"id": "2", "name": "Josh Allen", "team": BUF}, {"id": "3", "name": "Keon Allen", "team": KC}], "nflverse")
    assert cw.resolve("Allen", "nfl", "kalshi", [KC, BUF]).player_id is None and len(cw.unmatched()) == 1
    cw.link("Allen", "nfl", "nfl:2", teams=[KC, BUF])
    got = cw.resolve("Allen", "nfl", "kalshi", [KC, BUF])
    assert (got.player_id, got.confidence) == ("nfl:2", "manual") and cw.unmatched() == []


def test_recorded_fixture_names_bind_at_98_percent_or_better_with_no_wrong_bind(tmp_path):
    """The Phase 0 baseline bound 22 of 80 real names to a log and bound one WRONG (Connor Murphy -> Connor McDavid)."""
    cw = pl.Crosswalk(Store(tmp_path / "x.sqlite"))
    total = bound = 0
    report = {}
    for league, fixture in (("nfl", "recorded_nfl_event_props.json"), ("nba", "recorded_nba_event_props.json"), ("nhl", "recorded_nhl_event_props.json")):
        d, names = names_in(fixture)
        teams = [d["home_team"], d["away_team"]]
        players = [n for n in names if pl.entity_kind(n, teams) is None]
        res = {n: cw.resolve(n, league, "odds_api", teams, d["id"]) for n in players}
        ids = [r.player_id for r in res.values() if r.player_id]
        assert len(ids) == len(set(ids)), "two different names bound to one player"
        for n, r in res.items():                                                      # a bind is only ever to the same full name
            if r.player_id:
                assert pl.split_name(r.display)[0] == pl.split_name(n)[0], (n, r.display)
        total, bound = total + len(players), bound + len(ids)
        report[league] = (len(ids), len(players), len(names) - len(players))
    assert report == {"nfl": (30, 30, 6), "nba": (14, 14, 0), "nhl": (36, 36, 0)}, report
    assert bound / total >= 0.98 and cw.unmatched() == []
    murphy = cw.resolve("Connor Murphy", "nhl", "odds_api", ["Edmonton Oilers", "Carolina Hurricanes"])
    mcdavid = cw.resolve("Connor McDavid", "nhl", "odds_api", ["Edmonton Oilers", "Carolina Hurricanes"])
    assert murphy.player_id and mcdavid.player_id and murphy.player_id != mcdavid.player_id


def test_the_unmatched_queue_and_the_manual_link_over_the_api(tmp_path):
    from iridium.config import Settings
    from iridium.dashboard.server import create_app
    app = create_app(Settings(db_path=tmp_path / "api.sqlite", odds_api_key=""))
    cw = pl.Crosswalk(app.store)
    cw.seed("nfl", [{"id": "2", "name": "Josh Allen", "team": BUF}, {"id": "3", "name": "Keon Allen", "team": KC}], "nflverse")
    cw.resolve("Allen", "nfl", "kalshi", [KC, BUF], "e1")
    c = app.client()
    q = c.get("/api/players/unmatched").json()
    assert q["n"] == 1 and q["unmatched"][0]["raw"] == "Allen" and "more than one player" in q["unmatched"][0]["reason"]
    assert [p["id"] for p in c.get("/api/players/search?league=nfl&q=allen").json()["players"]] == ["nfl:2", "nfl:3"]
    assert c.post("/api/players/link", json={"raw": "Allen", "league": "nfl", "player_id": "nfl:404"}).status_code == 404
    r = c.post("/api/players/link", json={"raw": "Allen", "league": "nfl", "player_id": "nfl:2", "teams": [KC, BUF]})
    assert r.status_code == 200 and r.json()["confidence"] == "manual"
    assert c.get("/api/players/unmatched").json()["n"] == 0 and cw.resolve("Allen", "nfl", "kalshi", [KC, BUF]).player_id == "nfl:2"
