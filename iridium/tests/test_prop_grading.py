"""Phase 6 judge: grading and settlement after a game, from a licensed stat source, by each venue's own rule.

A synthetic NFL game is served by a stand-in for the nflverse adapter in nflverse's real column names: weekly player
stats at version 1 and version 2 (a corrected reception count), play by play with the touchdown order, and snap
counts (a zero-snap row = active but did not play; no row at all = nothing is known).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.data import players as pl
from iridium.data.store import Store
from iridium.engine import propgrade as pg
from iridium.engine import proppipe as pp
from iridium.engine.settle import settle_all
from iridium.journal import Journal
from iridium.models import Event

UTC = timezone.utc
KC, BUF = "Kansas City Chiefs", "Buffalo Bills"
COMMENCE = datetime(2026, 11, 22, 18, 0, tzinfo=UTC)
GAME = "2026_12_BUF_KC"
PLAYERS = [("00-01", "Devon Ruiz", "KC", "RB", "RuizDe00"), ("00-02", "Jamal Okafor", "BUF", "RB", "OkafJa00"), ("00-03", "Andres Pena", "KC", "WR", "PenaAn00"),
           ("00-04", "Will Smith", "BUF", "WR", "SmitWi00"), ("00-05", "Marcus Hale", "KC", "QB", "HaleMa00"), ("00-06", "Tyrell Boone", "BUF", "QB", "BoonTy00"),
           ("00-07", "Kyle Vance", "KC", "WR", "VancKy00"), ("00-08", "Omar Diaz", "BUF", "TE", "DiazOm00")]
ZERO = dict.fromkeys(["completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "carries", "rushing_yards", "rushing_tds", "receptions", "targets",
                      "receiving_yards", "receiving_tds", "special_teams_tds", "def_tds", "fumble_recovery_tds"], "0")


def stat(pid, name, team, **kw):
    return {"player_id": pid, "player_display_name": name, "position": "", "position_group": "", "season": "2026", "week": "12", "season_type": "REG", "game_id": GAME, "team": team,
            "opponent_team": "BUF" if team == "KC" else "KC", **ZERO, **{k: str(v) for k, v in kw.items()}}


class StubNFL:
    """nflverse in miniature. `version` 1 or 2 switches the corrected box score."""

    def __init__(self):
        self.version, self.calls = 1, 0

    def games(self):
        self.calls += 1
        return [{"game_id": GAME, "season": "2026", "game_type": "REG", "week": "12", "gameday": "2026-11-22", "away_team": "BUF", "home_team": "KC", "away_score": "20", "home_score": "27"}]

    def week_stats(self, season):
        if season != 2026:
            return []
        return [stat("00-01", "Devon Ruiz", "KC", carries=19, rushing_yards=88, rushing_tds=2, receptions=3, receiving_yards=21),
                stat("00-02", "Jamal Okafor", "BUF", carries=14, rushing_yards=61, rushing_tds=1),
                stat("00-03", "Andres Pena", "KC", receptions=5 if self.version == 1 else 6, receiving_yards=74, receiving_tds=1, targets=8),
                stat("00-04", "Will Smith", "BUF", receptions=4, receiving_yards=40),
                stat("00-05", "Marcus Hale", "KC", completions=22, attempts=31, passing_yards=250, passing_tds=1),
                stat("00-06", "Tyrell Boone", "BUF", completions=19, attempts=33, passing_yards=231)]

    def pbp(self, season):
        tds = [("00-02", 3100), ("00-01", 2400), ("00-03", 1500), ("00-01", 300)]          # Okafor first ... Ruiz last
        return [{"game_id": GAME, "play_id": str(100 + i), "qtr": "1", "game_seconds_remaining": str(sec), "touchdown": "1", "td_player_id": pid, "td_player_name": "", "td_team": ""}
                for i, (pid, sec) in enumerate(tds)] + [{"game_id": GAME, "play_id": "50", "qtr": "1", "game_seconds_remaining": "3500", "touchdown": "0", "td_player_id": "", "td_player_name": "", "td_team": ""}]

    def snap_counts(self, season):
        snaps = {"RuizDe00": 41, "OkafJa00": 33, "PenaAn00": 52, "SmitWi00": 47, "HaleMa00": 66, "BoonTy00": 64, "VancKy00": 0}          # Vance: active, zero snaps. Diaz: no row at all.
        return [{"game_id": GAME, "pfr_player_id": k, "offense_snaps": str(v), "defense_snaps": "0", "st_snaps": "0"} for k, v in snaps.items()]

    def players(self):
        return [{"gsis_id": g, "display_name": n, "latest_team": t, "position": p, "pfr_id": pfr, "last_season": "2026"} for g, n, t, p, pfr in PLAYERS]


def ou(player, point, over, under=None):
    out = [{"name": "Over", "description": player, "price": over, "point": point}]
    return out + ([{"name": "Under", "description": player, "price": under, "point": point}] if under else [])


def yes(player, price, no=None):
    return [{"name": "Yes", "description": player, "price": price}] + ([{"name": "No", "description": player, "price": no}] if no else [])


def mk(key, *groups):
    return {"key": key, "last_update": "2026-11-22T17:30:00Z", "outcomes": [o for g in groups for o in g]}


PAYLOAD = {"id": "g1", "home_team": KC, "away_team": BUF, "commence_time": "2026-11-22T18:00:00Z", "bookmakers": [
    {"key": "draftkings", "title": "DraftKings", "markets": [
        mk("player_anytime_td", yes("Devon Ruiz", 1.8), yes("Will Smith", 3.0), yes("Kyle Vance", 6.0), yes("Omar Diaz", 7.0)),
        mk("player_1st_td", yes("Jamal Okafor", 6.0), yes("Devon Ruiz", 4.0), yes("No Touchdown", 40.0)),
        mk("player_last_td", yes("Devon Ruiz", 4.5), yes("Jamal Okafor", 6.5)),
        mk("player_tds_over", ou("Devon Ruiz", 1.5, 5.5), ou("Jamal Okafor", 1.5, 9.0)),
        mk("player_pass_yds", ou("Marcus Hale", 249.5, 1.9, 1.9), ou("Tyrell Boone", 240.5, 1.9, 1.9)),
        mk("player_pass_yds_alternate", ou("Marcus Hale", 250.0, 1.95)),
        mk("player_receptions", ou("Andres Pena", 5.5, 2.0, 1.8))]},
    {"key": "kalshi", "title": "Kalshi", "markets": [
        mk("player_anytime_td", yes("Kyle Vance", 5.5, 1.2), yes("Devon Ruiz", 1.85, 2.0)),
        mk("player_receptions_alternate", ou("Andres Pena", 5.5, 2.1, 1.75))]}]}


@pytest.fixture
def world(tmp_path):
    s = Settings(db_path=tmp_path / "g.sqlite", odds_api_key="k", license_mode="personal")
    store = Store(s.db_path)
    ev = Event("g1", "nfl", "americanfootball_nfl", KC, BUF, COMMENCE, "live")
    store.upsert_event(ev)
    nfl = StubNFL()
    pl.Crosswalk(store).seed("nfl", [{"id": g, "name": n, "team": KC if t == "KC" else BUF, "position": p, "ids": {"gsis_id": g, "pfr_id": pfr}} for g, n, t, p, pfr in PLAYERS], "nflverse")
    pp.ingest(store, s, ev, PAYLOAD, COMMENCE - timedelta(minutes=30), "close")
    j = Journal(store)
    bets = {"hale": j.add({"market": "prop", "side": "Over", "point": 249.5, "odds_decimal": 1.9, "stake": 10, "event_id": "g1", "prop_player": "Marcus Hale", "prop_stat": "PASS_YDS", "venue": "draftkings", "environment": "live"})["id"],
            "diaz": j.add({"market": "prop", "side": "Yes", "point": 0.5, "odds_decimal": 7.0, "stake": 5, "event_id": "g1", "prop_player": "Omar Diaz", "prop_stat": "TD", "venue": "draftkings", "environment": "live"})["id"],
            "vance": j.add({"market": "prop", "side": "Yes", "point": 0.5, "odds_decimal": 5.5, "stake": 5, "event_id": "g1", "prop_player": "Kyle Vance", "prop_stat": "TD", "venue": "kalshi", "environment": "live"})["id"]}
    return s, store, ev, nfl, bets


def settle(world, at):
    s, store, _ev, nfl, _bets = world
    return settle_all(store, s, "live", now=at, prop_sources={"nfl": lambda event: pg.nfl_results(event, nfl)})


def grade(store, player, stat, op, k, venue="sportsbook"):
    r = store.query("SELECT * FROM prop_grades WHERE prop_key=? AND venue=?", (f"prop|g1|nfl:{player}|{stat}|full_game|{op}|{k}", venue))
    return dict(r[0]) if r else None


T_GAME_OVER = COMMENCE + timedelta(hours=5)                       # the evening of the game: before Kalshi's expiration
T_EXPIRED = datetime(2026, 11, 23, 16, 0, tzinfo=UTC)             # 11:00 AM ET the next day: after the 10:00 AM ET expiration
T_CORRECTED = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


def test_kalshi_expiration_is_10am_eastern_the_day_after_the_game(world):
    _s, _store, ev, _nfl, _b = world
    assert pg.kalshi_expiration(ev) == datetime(2026, 11, 23, 15, 0, tzinfo=UTC)                          # EST is UTC-5 in late November
    summer = Event("x", "nfl", None, KC, BUF, datetime(2026, 9, 14, 0, 20, tzinfo=UTC), "live")           # 8:20 PM ET on 13 September
    assert pg.kalshi_expiration(summer) == datetime(2026, 9, 14, 14, 0, tzinfo=UTC)                        # EDT is UTC-4; the game date is the 13th in the East


def test_sportsbook_rows_grade_on_the_final_stat_and_kalshi_rows_wait_for_expiration(world):
    _s, store, _ev, _nfl, _bets = world
    out = settle(world, T_GAME_OVER)
    assert out["props_graded"] > 0 and out["props_pending"] > 0 and out["prop_results"] > 0
    # touchdowns: anytime, 2+, first and last scorer
    assert grade(store, "00-01", "TD", ">=", 1)["grade"] == "win" and grade(store, "00-04", "TD", ">=", 1)["grade"] == "loss"
    assert grade(store, "00-01", "TD", ">=", 2)["grade"] == "win" and grade(store, "00-02", "TD", ">=", 2)["grade"] == "loss"
    assert grade(store, "00-02", "FIRST_TD", ">=", 1)["grade"] == "win" and grade(store, "00-01", "FIRST_TD", ">=", 1)["grade"] == "loss"
    assert grade(store, "00-01", "LAST_TD", ">=", 1)["grade"] == "win" and grade(store, "00-02", "LAST_TD", ">=", 1)["grade"] == "loss"
    nt = store.query("SELECT grade FROM prop_grades WHERE prop_key LIKE 'prop|g1|no_scorer:%|FIRST_TD|%'")
    assert [r[0] for r in nt] == ["loss"]                                                                  # "No Touchdown" loses: a touchdown was scored
    # an over/under on yards, and a whole-number line that lands exactly on it
    over, under = grade(store, "00-05", "PASS_YDS", ">=", 250), grade(store, "00-05", "PASS_YDS", "<=", 249)
    assert (over["grade"], under["grade"], over["graded_value"]) == ("win", "loss", 250.0) and "book rule unverified" in over["note"]
    assert grade(store, "00-05", "PASS_YDS", "over_push", 250)["grade"] == "push"
    assert grade(store, "00-06", "PASS_YDS", ">=", 241)["grade"] == "loss" and grade(store, "00-06", "PASS_YDS", "<=", 240)["grade"] == "win"
    # every graded row names its source, its version and its rule
    assert (over["rule_id"], over["value_version"]) == ("sportsbook:any", 1) and "nflverse" in over["note"]
    # Kalshi rows are pending until 10:00 AM ET the next day
    k = grade(store, "00-01", "TD", ">=", 1, "kalshi")
    assert k["grade"] == "pending" and "expiration" in k["note"] and k["rule_id"] == "kalshi:nfl_td"


def test_zero_snaps_is_fair_price_at_kalshi_void_at_a_book_and_a_missing_player_is_pending_never_zero(world):
    _s, store, _ev, _nfl, bets = world
    settle(world, T_EXPIRED)
    vance_k, vance_b = grade(store, "00-07", "TD", ">=", 1, "kalshi"), grade(store, "00-07", "TD", ">=", 1)
    assert vance_k["grade"] == "fair_price" and "last pre-game fair price" in vance_k["note"] and vance_k["graded_value"] is None
    assert vance_b["grade"] == "void" and "book rule unverified" in vance_b["note"]
    diaz = grade(store, "00-08", "TD", ">=", 1)
    assert diaz["grade"] == "pending" and "needs review" in diaz["note"] and diaz["graded_value"] is None
    assert store.query("SELECT COUNT(*) FROM prop_results WHERE player_id='nfl:00-08'")[0][0] == 0         # no participation record: no result row, never a 0
    j = {r["id"]: r for r in Journal(store).entries(limit=10)}
    assert j[bets["hale"]]["result"] == "WIN" and j[bets["hale"]]["settled_by"] == "prop_stats" and j[bets["diaz"]]["result"] == "PENDING"
    assert j[bets["vance"]]["result"] == "FAIR_PRICE" and j[bets["vance"]]["settled_by"] == "prop_stats" and j[bets["vance"]]["profit"] == 0.0
    corr = [dict(r) for r in store.query("SELECT * FROM journal_corrections WHERE journal_id=? AND field='result'", (bets["vance"],))]
    assert corr and "last pre-game fair price" in (corr[-1].get("note") or "")
    assert grade(store, "00-01", "TD", ">=", 1, "kalshi")["grade"] == "win"                                 # after expiration the Kalshi row is graded


def test_a_correction_after_settlement_does_not_change_the_kalshi_grade_and_rerunning_is_a_no_op(world):
    _s, store, _ev, nfl, _bets = world
    settle(world, T_GAME_OVER)
    settle(world, T_EXPIRED)
    k_over, k_under = grade(store, "00-03", "REC", ">=", 6, "kalshi"), grade(store, "00-03", "REC", "<=", 5, "kalshi")
    assert (k_over["grade"], k_under["grade"], k_over["graded_value"], k_over["value_version"]) == ("loss", "win", 5.0, 1)
    nfl.version = 2                                                                                         # the league corrects 5 receptions to 6
    out = settle(world, T_CORRECTED)
    assert out["prop_results"] == 1                                                                         # exactly one new stat version
    versions = [(r["version"], r["value"]) for r in store.query("SELECT version, value FROM prop_results WHERE player_id='nfl:00-03' AND stat='REC' ORDER BY version")]
    assert versions == [(1, 5.0), (2, 6.0)]                                                                 # the old value is kept, the new one is a new version
    after = grade(store, "00-03", "REC", ">=", 6, "kalshi")
    assert (after["grade"], after["graded_value"], after["value_version"]) == ("loss", 5.0, 1)
    assert after["note"].endswith("Stat corrected to 6 after settlement; Kalshi's rule ignores corrections.")
    book = grade(store, "00-03", "REC", ">=", 6)
    assert (book["grade"], book["graded_value"], book["value_version"]) == ("win", 6.0, 2) and "book rule unverified" in book["note"]
    snapshot = [tuple(r) for r in store.query("SELECT * FROM prop_grades ORDER BY id")], [tuple(r) for r in store.query("SELECT * FROM prop_results ORDER BY id")]
    again = settle(world, T_CORRECTED + timedelta(hours=1))
    assert again["prop_results"] == 0 and again["props_changed"] == 0
    assert snapshot == ([tuple(r) for r in store.query("SELECT * FROM prop_grades ORDER BY id")], [tuple(r) for r in store.query("SELECT * FROM prop_results ORDER BY id")])
    row = store.query("SELECT props_graded, props_pending FROM settlements ORDER BY id DESC LIMIT 1")[0]
    assert row["props_graded"] == again["props_graded"] and row["props_pending"] == again["props_pending"]


def test_leagues_without_a_licensed_stat_source_stay_pending_with_the_reason(tmp_path):
    s = Settings(db_path=tmp_path / "n.sqlite", odds_api_key="k", license_mode="commercial")
    store = Store(s.db_path)
    for sport, league, want in (("nba", "basketball_nba", "no licensed stat source"), ("nhl", "icehockey_nhl", "no licensed stat source"), ("mlb", "baseball_mlb", "no licensed same-day source")):
        ev = Event(f"e-{sport}", sport, league, "Home Team", "Away Team", COMMENCE, "live")
        store.upsert_event(ev)
        key = {"nba": "player_points", "nhl": "player_points", "mlb": "batter_hits"}[sport]
        pp.ingest(store, s, ev, {"bookmakers": [{"key": "draftkings", "markets": [mk(key, ou("Sam Player", 1.5, 1.9, 1.9))]}]}, COMMENCE - timedelta(hours=1), "c")
        settle_all(store, s, "live", now=T_EXPIRED)
        g = [dict(r) for r in store.query("SELECT grade, note FROM prop_grades WHERE event_id=?", (ev.id,))]
        assert g and all(x["grade"] == "pending" and want in x["note"] for x in g), (sport, g)


def test_a_recorded_kalshi_result_must_equal_the_stat_derived_grade_and_a_mismatch_is_listed(world):
    s, store, ev, _nfl, _bets = world
    markets = [{"ticker": f"KXNFLTD-26NOV22BUFKC-KCDRUIZ-{n}", "event_ticker": "KXNFLTD-26NOV22BUFKC", "yes_sub_title": f"Devon Ruiz: {n}+", "yes_ask_dollars": "0.50", "no_ask_dollars": "0.52"} for n in (1, 2, 3)]
    pp.ingest_kalshi_props(store, s, ev, markets, COMMENCE - timedelta(minutes=20), "close")
    settle(world, T_EXPIRED)
    ok = pg.check_against_kalshi(store, {markets[0]["ticker"]: "yes", markets[1]["ticker"]: "yes", markets[2]["ticker"]: "no"})
    assert ok == {"checked": 3, "agree": 3, "mismatches": []}
    bad = pg.check_against_kalshi(store, {markets[1]["ticker"]: "no", "KXNFLTD-UNKNOWN-1": "yes"})
    assert bad["checked"] == 1 and bad["agree"] == 0 and bad["mismatches"] == [{"ticker": markets[1]["ticker"], "kalshi_result": "no", "our_grade": "win", "graded_value": 2.0,
                                                                              "note": "Kalshi settled No; the licensed stat (2 TD) grades this contract a win"}]
