"""The adapters whose terms allow a paid product, each against a recorded or documented-shape payload. No network:
the Http stand-in serves fixture bytes and records every address asked for.

nflverse: REAL files cut down to two teams (iridium/tests/fixtures/nflverse, column names as published 2026-11-20).
Retrosheet, National Weather Service: synthetic payloads in the published layouts.
CollegeFootballData / CollegeBasketballData: synthetic payloads in the DOCUMENTED shape (no key was available to record one).
"""
import io
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

from iridium.data import cbbd, cfbd, lahman, licensed, nflverse, nws, retrosheet
from iridium.data.sources import RETROSHEET_NOTICE
from iridium.models import Event
from iridium.stats.profile import TeamProfile

FIX = Path(__file__).parent / "fixtures"
UTC = timezone.utc


class StubHttp:
    def __init__(self, files=None, pages=None):
        self.files, self.pages, self.asked = files or {}, pages or {}, []

    def request(self, url, params=None, headers=None, method="GET", data=None, accept=""):
        self.asked.append(url)
        for suffix, body in self.files.items():
            if url.endswith(suffix):
                return 200, {}, body
        return 404, {}, b""

    def get_json(self, url, params=None, cache_key=None, max_age=None, headers=None):
        self.asked.append(url)
        for part, data in self.pages.items():
            if part in url:
                return data(params or {}) if callable(data) else data
        return None


def profiles(sport, home, away, when):
    start = date(when.year if when.month >= 7 else when.year - 1, 8, 1)
    ev = Event("ev1", sport, None, home, away, when)
    return ev, TeamProfile(sport, home, when.date(), start, source="live"), TeamProfile(sport, away, when.date(), start, source="live")


# ------------------------------------------------------------------ nflverse (real files)
def test_nflverse_fills_records_lines_and_player_logs_from_the_real_files(tmp_path):
    files = {n: (FIX / "nflverse" / n).read_bytes() for n in ("games.csv.gz", "stats_player_week_2026.csv.gz", "players.csv.gz")}
    http = StubHttp(files)
    ev, home, away = profiles("nfl", "Kansas City Chiefs", "Arizona Cardinals", datetime(2026, 11, 22, 18, 0, tzinfo=UTC))
    nflverse.NFLVerse(http=http, cache_dir=tmp_path).enrich(ev, home, away)
    assert home.source == "nflverse" and away.source == "nflverse"
    jets = next(g for g in home.games if g.away == "New York Jets" and g.home == "Kansas City Chiefs")
    assert (jets.home_score, jets.away_score) == (35.0, 12.0)
    assert jets.spread_home == -9.5 and jets.total_line == 47.5          # nflverse spread_line +9.5 = home favoured by 9.5 = a betting line of -9.5
    den = next(g for g in home.games if g.home == "Denver Broncos")
    assert (den.home_score, den.away_score) == (28.0, 24.0)               # game id 2026_08_KC_DEN is away_home
    mahomes = next(g for g in home.player_logs["Patrick Mahomes"] if g.opponent == "New York Jets")
    assert mahomes.home is True and mahomes.when == jets.when
    assert {k: mahomes.stats[k] for k in ("PASS_YDS", "PASS_TD", "CMP", "ATT", "RUSH_YDS")} == {"PASS_YDS": 242.0, "PASS_TD": 2.0, "CMP": 23.0, "ATT": 31.0, "RUSH_YDS": 8.0}
    info = home.player_info["Patrick Mahomes"]
    assert info.role == "passer" and info.meta["gsis_id"].startswith("00-") and info.meta["source"] == "nflverse"
    assert home.stats["games"] >= 3 and 0.0 <= home.stats["win_pct"] <= 1.0 and home.context["rest_days"] >= 1
    assert all(u.startswith("https://github.com/nflverse/nflverse-data/releases/download/") for u in http.asked)
    # last season's weekly file is absent here (404): the adapter carries on, and a second read comes from disk
    n = len(http.asked)
    nflverse.NFLVerse(http=http, cache_dir=tmp_path).games()
    assert len(http.asked) == n


def test_cached_file_keeps_the_last_good_copy_when_a_fetch_fails(tmp_path):
    good, bad = StubHttp({"x.bin": b"abc"}), StubHttp({})
    p = tmp_path / "x.bin"
    assert licensed.cached_file(good, "https://github.com/x.bin", p, 3600) == b"abc"
    assert licensed.cached_file(bad, "https://github.com/x.bin", p, 0) == b"abc" and bad.asked     # too old, fetch failed: the older copy, never nothing
    assert licensed.cached_file(bad, "https://github.com/y.bin", tmp_path / "y.bin", 0) is None


# ------------------------------------------------------------------ Retrosheet (published layout, synthetic rows)
def gl_row(day, vis, home, vs, hs, vsp, hsp, num="0"):
    f = [""] * 161
    f[0], f[1], f[3], f[6], f[9], f[10], f[102], f[104] = day, num, vis, home, str(vs), str(hs), vsp, hsp
    return ",".join(f'"{x}"' if not x.isdigit() else x for x in f)


def test_retrosheet_is_history_only_and_carries_its_notice(tmp_path):
    def season(rows):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("gl.txt", "\n".join(rows) + "\n")
        return buf.getvalue()
    http = StubHttp({"gl2025.zip": season([gl_row("20250704", "NYA", "BOS", 3, 5, "Gerrit Cole", "Brayan Bello"), gl_row("20250705", "NYA", "BOS", 7, 2, "Max Fried", "Tanner Houck"),
                                           gl_row("20250801", "BOS", "LAN", 1, 4, "Brayan Bello", "Tyler Glasnow")])})
    ev, home, away = profiles("mlb", "Boston Red Sox", "New York Yankees", datetime(2026, 6, 1, 23, 0, tzinfo=UTC))
    retrosheet.Retrosheet(http=http, cache_dir=tmp_path).enrich(ev, home, away)
    assert [(g.home, g.away, g.home_score, g.away_score) for g in home.games] == [("Boston Red Sox", "New York Yankees", 5.0, 3.0), ("Boston Red Sox", "New York Yankees", 2.0, 7.0),
                                                                                  ("Los Angeles Dodgers", "Boston Red Sox", 4.0, 1.0)]
    assert home.games[0].home_starter == "Brayan Bello" and home.games[0].away_starter == "Gerrit Cole" and len(away.games) == 2
    assert home.source == "retrosheet" and "win_pct" not in home.stats and "rest_days" not in home.context      # past seasons: no current-season figure is invented
    assert RETROSHEET_NOTICE in home.notes and any("past seasons only" in n for n in home.notes)
    assert sorted(u.rsplit("/", 1)[1] for u in http.asked) == ["gl2024.zip", "gl2025.zip"]


def test_lahman_reads_a_folder_you_supply_and_nothing_without_one(tmp_path):
    (tmp_path / "Teams.csv").write_text("yearID,teamID,name,G,W,L,R,RA\n2024,BOS,Boston Red Sox,162,81,81,751,747\n2025,BOS,Boston Red Sox,162,89,73,786,676\n", encoding="utf-8")
    ev, home, away = profiles("mlb", "Boston Red Sox", "New York Yankees", datetime(2026, 6, 1, 23, 0, tzinfo=UTC))
    lahman.Lahman("").enrich(ev, home, away)
    assert home.notes == [] and home.stats == {}
    lahman.Lahman(str(tmp_path)).enrich(ev, home, away)
    assert round(home.stats["prev_win_pct"], 4) == round(89 / 162, 4) and "2025 season: 89-73" in home.notes[0] and "CC BY-SA 3.0" in home.notes[0] and away.notes == []


# ------------------------------------------------------------------ National Weather Service (published layout, synthetic values)
def test_nws_forecast_only_for_an_open_air_home_venue():
    hourly = {"properties": {"periods": [
        {"startTime": "2026-11-22T12:00:00-06:00", "endTime": "2026-11-22T13:00:00-06:00", "temperature": 41, "temperatureUnit": "F", "windSpeed": "10 to 15 mph",
         "probabilityOfPrecipitation": {"value": 20}, "shortForecast": "Partly Sunny"},
        {"startTime": "2026-11-22T13:00:00-06:00", "endTime": "2026-11-22T14:00:00-06:00", "temperature": 43, "temperatureUnit": "F", "windSpeed": "5 mph", "probabilityOfPrecipitation": {"value": None}, "shortForecast": "Sunny"}]}}
    http = StubHttp(pages={"/points/": {"properties": {"forecastHourly": "https://api.weather.gov/gridpoints/EAX/53,35/forecast/hourly"}}, "/gridpoints/": hourly})
    ev, home, away = profiles("nfl", "Kansas City Chiefs", "Buffalo Bills", datetime(2026, 11, 22, 18, 0, tzinfo=UTC))
    nws.NWS(http=http).enrich(ev, home, away)
    assert home.context["weather_temp"] == 41.0 and home.context["weather_wind_mph"] == 15.0 and away.context["weather_temp"] == 41.0
    assert "41°F, wind 15 mph, 20% chance of precipitation" in home.notes[0] and "National Weather Service" in home.notes[0]
    dome = StubHttp(pages={})
    ev2, h2, a2 = profiles("nfl", "Detroit Lions", "Buffalo Bills", datetime(2026, 11, 22, 18, 0, tzinfo=UTC))
    nws.NWS(http=dome).enrich(ev2, h2, a2)
    assert dome.asked == [] and h2.notes == [] and "weather_temp" not in h2.context                 # a roof: no request, nothing guessed


# ------------------------------------------------------------------ the college sources (documented shape)
def test_cfbd_maps_a_team_to_its_school_and_reads_games_and_player_stats():
    games = [{"id": 11, "startDate": "2026-09-05T19:00:00.000Z", "homeTeam": "Ohio State", "homePoints": 34, "awayTeam": "Texas", "awayPoints": 20},
             {"id": 12, "startDate": "2026-09-12T19:00:00.000Z", "homeTeam": "Ohio", "homePoints": 10, "awayTeam": "Ohio State", "awayPoints": 41},
             {"id": 13, "startDate": "2026-11-28T17:00:00.000Z", "homeTeam": "Michigan", "homePoints": None, "awayTeam": "Ohio State", "awayPoints": None}]
    players = [{"id": 11, "teams": [{"team": "Ohio State", "homeAway": "home", "categories": [
        {"name": "passing", "types": [{"name": "C/ATT", "athletes": [{"id": "1", "name": "Sam Rivers", "stat": "22/30"}]}, {"name": "YDS", "athletes": [{"id": "1", "name": "Sam Rivers", "stat": "287"}]},
                                      {"name": "TD", "athletes": [{"id": "1", "name": "Sam Rivers", "stat": "3"}]}]},
        {"name": "rushing", "types": [{"name": "CAR", "athletes": [{"id": "2", "name": "Dee Hall", "stat": "18"}, {"id": "0", "name": " Team", "stat": "1"}]}, {"name": "YDS", "athletes": [{"id": "2", "name": "Dee Hall", "stat": "104"}]}]}]}]}]
    http = StubHttp(pages={"/teams": [{"school": "Ohio"}, {"school": "Ohio State"}, {"school": "Michigan"}, {"school": "Texas"}],
                           "/games/players": lambda p: players if p.get("team") == "Ohio State" and p.get("year") == 2026 else [],
                           "/games": lambda p: [g for g in games if p.get("team") in (g["homeTeam"], g["awayTeam"])] if p.get("year") == 2026 else []})
    ev, home, away = profiles("ncaaf", "Michigan Wolverines", "Ohio State Buckeyes", datetime(2026, 11, 28, 17, 0, tzinfo=UTC))
    api = cfbd.CollegeData("k", http=http)
    assert api.school("Ohio State Buckeyes") == "Ohio State" and api.school("Ohio Bobcats") == "Ohio" and api.school("Nowhere Tech") is None
    api.enrich(ev, home, away)
    assert [(g.home, g.away, g.home_score, g.away_score) for g in away.games] == [("Ohio State Buckeyes", "Texas", 34.0, 20.0), ("Ohio", "Ohio State Buckeyes", 10.0, 41.0)]
    qb = away.player_logs["Sam Rivers"][0]
    assert qb.stats["PASS_YDS"] == 287.0 and qb.stats["CMP"] == 22.0 and qb.stats["ATT"] == 30.0 and qb.home is True and away.player_info["Sam Rivers"].role == "passer"
    assert away.player_logs["Dee Hall"][0].stats["RUSH_YDS"] == 104.0 and " Team" not in away.player_logs and "Team" not in away.player_logs
    assert away.source == "cfbd" and "win_pct" not in away.stats and home.games == []           # Michigan has no finished game in the stub: left empty, not padded


def test_a_college_source_without_a_key_makes_no_request_and_says_how_to_connect_it():
    http = StubHttp()
    ev, home, away = profiles("ncaamb", "Duke Blue Devils", "Kansas Jayhawks", datetime(2026, 12, 1, 0, 0, tzinfo=UTC))
    cbbd.CollegeBasketballData("", http=http).enrich(ev, home, away)
    assert http.asked == [] and "CBBD_API_KEY" in home.notes[0] and home.source == "live"


def test_cbbd_reads_games_and_player_lines_and_never_counts_a_dnp_as_zero():
    games = [{"id": 5, "startDate": "2026-11-20T00:00:00.000Z", "homeTeam": "Duke", "homePoints": 80, "awayTeam": "Kansas", "awayPoints": 72}]
    players = [{"gameId": 5, "team": "Duke", "players": [{"athleteId": 9, "name": "Ty Brooks", "minutes": 31, "points": 22, "assists": 4, "rebounds": {"total": 7}, "threePointFieldGoals": {"made": 3}},
                                                         {"athleteId": 10, "name": "Al Reed", "minutes": 0, "points": 0}]}]
    http = StubHttp(pages={"/teams": [{"school": "Duke"}, {"school": "Kansas"}], "/games/players": lambda p: players if p.get("team") == "Duke" and p.get("season") == 2027 else [],
                           "/games": lambda p: games if p.get("season") == 2027 else []})
    ev, home, away = profiles("ncaamb", "Duke Blue Devils", "Kansas Jayhawks", datetime(2026, 12, 1, 0, 0, tzinfo=UTC))
    cbbd.CollegeBasketballData("k", http=http).enrich(ev, home, away)
    line = home.player_logs["Ty Brooks"][0].stats
    assert (line["PTS"], line["REB"], line["AST"], line["3PM"], line["PRA"]) == (22.0, 7.0, 4.0, 3.0, 33.0) and "Al Reed" not in home.player_logs
    assert home.games[0].home == "Duke Blue Devils" and home.games[0].away == "Kansas Jayhawks" and "win_pct" not in home.stats and "win_pct" not in away.stats      # one game is not a season figure (three are needed)


def test_a_body_that_is_not_the_named_file_type_is_never_cached_or_served(tmp_path):
    """Found on the first live sweep: a JSON answer had been saved as players.csv.gz and was served for days, so no NFL player got a league ID."""
    import gzip
    from iridium.data import licensed

    class Fake:
        def __init__(self, body):
            self.body, self.calls = body, 0

        def request(self, url, accept="*/*"):
            self.calls += 1
            return 200, {}, self.body

    path = tmp_path / "players.csv.gz"
    assert licensed.cached_file(Fake(b'{"message": "not a file"}'), "https://github.com/x", path, 3600) is None and not path.exists()
    path.write_bytes(b"[]")                                                      # a poisoned cache from an older build
    good = gzip.compress(b"gsis_id,display_name\n00-1,A Player\n")
    http = Fake(good)
    assert licensed.cached_file(http, "https://github.com/x", path, 3600) == good and http.calls == 1 and path.read_bytes() == good
    assert licensed.cached_file(Fake(b"<html>busy</html>"), "https://github.com/x", path, 0) == good      # a bad refresh keeps the good copy
    assert licensed.cache_dir() == tmp_path / "sources"                           # and tests never use the real data folder

