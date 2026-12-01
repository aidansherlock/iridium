"""
NFL and college football share one engine; the college spec widens the
variance, changes the key numbers, and adds talent/tempo stats.

Key numbers
-----------
Football games are decided by 3 and 7 far more than any other margins, so a
line moving from -2.5 to -3.5 is a much bigger deal than -4.5 to -5.5.
Iridium treats a Pinnacle move *through* a key number as extra evidence.

Baseline model
--------------
A team's rating is its (regressed) point differential per game, adjusted
by EPA/play when available. Expected margin = rating gap + home advantage.
Margin is treated as Normal with SD 13.5 (NFL) / 16.5 (college).
"""
from __future__ import annotations

from typing import Any, Dict, List

from .base import ModelOutput, SportSpec, StatDef, clamp, margin_to_prob, stat

COMMON: List[StatDef] = [
    # ---- team offense ----
    stat("ppg", "Points per game", "team", "offense", True, "pts"),
    stat("ypg", "Yards per game", "team", "offense", True, "yds"),
    stat("yards_per_play", "Yards per play", "team", "offense", True, "yds"),
    stat("pass_ypa", "Yards per pass attempt", "team", "offense", True, "yds"),
    stat("rush_ypc", "Yards per carry", "team", "offense", True, "yds"),
    stat("epa_per_play_off", "EPA per play (offense)", "team", "advanced", True, "", "external"),
    stat("success_rate_off", "Success rate (offense)", "team", "advanced", True, "%", "external"),
    stat("pass_epa", "Pass EPA per dropback", "team", "advanced", True, "", "external"),
    stat("rush_epa", "Rush EPA per carry", "team", "advanced", True, "", "external"),
    stat("pass_rate", "Pass rate", "team", "offense", None, "%", "derived"),
    stat("pass_rate_over_expected", "Pass rate over expected", "team", "advanced", None, "%", "external"),
    stat("pace_sec_per_play", "Seconds per play", "team", "offense", None, "s", "derived"),
    stat("plays_per_game", "Plays per game", "team", "offense", None, "", "derived"),
    stat("third_down_pct", "3rd-down conversion %", "team", "offense", True, "%"),
    stat("red_zone_td_pct", "Red-zone TD %", "team", "offense", True, "%"),
    stat("explosive_play_rate", "Explosive play rate (20+ yds)", "team", "advanced", True, "%", "external"),
    stat("giveaways_pg", "Giveaways per game", "team", "offense", False, ""),
    stat("sack_rate_off", "Sack rate allowed", "team", "offense", False, "%", "derived"),
    stat("penalty_yds_pg", "Penalty yards per game", "team", "offense", False, "yds"),
    # ---- team defense ----
    stat("pa_pg", "Points allowed per game", "team", "defense", False, "pts"),
    stat("yds_allowed_pg", "Yards allowed per game", "team", "defense", False, "yds"),
    stat("def_yards_per_play", "Yards per play allowed", "team", "defense", False, "yds"),
    stat("def_pass_ypa", "Pass YPA allowed", "team", "defense", False, "yds"),
    stat("def_rush_ypc", "Rush YPC allowed", "team", "defense", False, "yds"),
    stat("epa_per_play_def", "EPA per play (defense)", "team", "advanced", False, "", "external"),
    stat("success_rate_def", "Success rate allowed", "team", "advanced", False, "%", "external"),
    stat("third_down_def_pct", "3rd-down % allowed", "team", "defense", False, "%"),
    stat("red_zone_def_pct", "Red-zone TD % allowed", "team", "defense", False, "%"),
    stat("takeaways_pg", "Takeaways per game", "team", "defense", True, ""),
    stat("sack_rate_def", "Sack rate (defense)", "team", "defense", True, "%", "derived"),
    stat("pressure_rate", "Pressure rate", "team", "advanced", True, "%", "external"),
    # ---- results / market ----
    stat("point_diff", "Point differential per game", "team", "results", True, "pts", "derived"),
    stat("turnover_diff", "Turnover differential", "team", "results", True, "", "derived"),
    stat("win_pct", "Win %", "team", "results", True, "%"),
    stat("pythag_win_pct", "Pythagorean win %", "team", "results", True, "%", "derived"),
    stat("ats_pct", "Against-the-spread %", "team", "market", True, "%", "odds"),
    stat("ats_home", "ATS % at home", "team", "market", True, "%", "odds"),
    stat("ats_away", "ATS % away", "team", "market", True, "%", "odds"),
    stat("ats_as_fav", "ATS % as favourite", "team", "market", True, "%", "odds"),
    stat("ats_as_dog", "ATS % as underdog", "team", "market", True, "%", "odds"),
    stat("over_pct", "Over %", "team", "market", None, "%", "odds"),
    stat("l3_point_diff", "Point diff, last 3", "team", "form", True, "pts", "derived"),
    stat("margin_variance", "Margin variance", "team", "advanced", None, "", "derived"),
    stat("dvoa", "DVOA (total)", "team", "advanced", True, "%", "external"),
    # ---- quarterback ----
    stat("qb_epa_per_dropback", "QB EPA per dropback", "qb", "advanced", True, "", "external"),
    stat("qb_cpoe", "QB completion % over expected", "qb", "advanced", True, "%", "external"),
    stat("qb_ypa", "QB yards per attempt", "qb", "offense", True, "yds"),
    stat("qb_td_int_ratio", "QB TD:INT", "qb", "offense", True, ""),
    stat("qb_sack_pct", "QB sack %", "qb", "offense", False, "%", "derived"),
    stat("qb_passer_rating", "Passer rating", "qb", "offense", True, ""),
    stat("qb_qbr", "QBR", "qb", "advanced", True, ""),
    stat("qb_rush_ypg", "QB rushing yards per game", "qb", "offense", True, "yds"),
    stat("qb_starts", "QB starts this season", "qb", "situational", None, ""),
    stat("qb_is_backup", "Backup QB starting", "qb", "situational", False, "", "external"),
    # ---- skill props ----
    stat("rb_ypc", "RB yards per carry", "player", "props", True, "yds"),
    stat("rb_carries_pg", "RB carries per game", "player", "props", True, ""),
    stat("rb_rush_ypg", "RB rushing yards per game", "player", "props", True, "yds"),
    stat("wr_targets_pg", "WR targets per game", "player", "props", True, ""),
    stat("wr_rec_ypg", "WR receiving yards per game", "player", "props", True, "yds"),
    stat("wr_target_share", "Target share", "player", "props", True, "%", "derived"),
    stat("wr_yprr", "Yards per route run", "player", "advanced", True, "yds", "external"),
    stat("te_rec_ypg", "TE receiving yards per game", "player", "props", True, "yds"),
    stat("k_fg_pct", "Kicker FG %", "player", "props", True, "%"),
    # ---- situational ----
    stat("rest_days", "Days of rest", "context", "situational", True, "days", "derived"),
    stat("short_week", "Short week (Thu game)", "context", "situational", False, "", "derived"),
    stat("off_bye", "Coming off bye", "context", "situational", True, "", "derived"),
    stat("travel_tz_change", "Time zones crossed", "context", "situational", False, "", "derived"),
    stat("division_game", "Division game", "context", "situational", None, "", "derived"),
    stat("primetime", "Primetime game", "context", "situational", None, "", "derived"),
    stat("lookahead_spot", "Look-ahead spot (big game next)", "context", "situational", False, "", "derived"),
    stat("letdown_spot", "Letdown spot (big win last week)", "context", "situational", False, "", "derived"),
    stat("weather_wind_mph", "Wind", "context", "situational", False, "mph", "external"),
    stat("weather_temp", "Temperature", "context", "situational", None, "F", "external"),
    stat("key_injuries_out", "Key starters out", "context", "situational", False, "", "external"),
    stat("h2h_cover_pct_decayed", "Head-to-head cover % (decay-weighted)", "team", "advanced", True, "%", "derived"),
]

NCAAF_EXTRA: List[StatDef] = [
    stat("sp_plus", "SP+ rating", "team", "advanced", True, "", "external"),
    stat("fpi", "ESPN FPI", "team", "advanced", True, ""),
    stat("talent_composite", "Recruiting talent composite", "team", "advanced", True, "", "external"),
    stat("returning_production", "Returning production", "team", "advanced", True, "%", "external"),
    stat("havoc_rate", "Havoc rate (defense)", "team", "advanced", True, "%", "external"),
    stat("tempo_plays_pg", "Tempo (plays per game)", "team", "offense", None, "", "derived"),
    stat("power_conference", "Power conference", "team", "situational", True, "", "derived"),
    stat("conference_game", "Conference game", "context", "situational", None, "", "derived"),
    stat("rivalry", "Rivalry game", "context", "situational", None, "", "external"),
    stat("blowout_rate", "Games decided by 21+", "team", "advanced", None, "%", "derived"),
    stat("coach_first_year", "First-year head coach", "team", "situational", None, "", "external"),
    stat("ap_rank", "AP rank", "team", "results", True, ""),
]


def _g(d: Dict[str, float], key: str, default: float) -> float:
    v = d.get(key)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def make_model(spec_key: str):
    def model(home: Dict[str, float], away: Dict[str, float], ctx: Dict[str, Any]) -> ModelOutput:
        spec = SPEC_NFL if spec_key == "nfl" else SPEC_NCAAF
        used = {}
        notes = []

        def rating(t: Dict[str, float], label: str) -> float:
            pd = _g(t, "point_diff", _g(t, "ppg", 22.0) - _g(t, "pa_pg", 22.0))
            games = _g(t, "games", 8.0)
            # regress toward zero: few games => trust less
            shrink = games / (games + (6.0 if spec_key == "nfl" else 4.0))
            r = pd * shrink
            epa_o, epa_d = t.get("epa_per_play_off"), t.get("epa_per_play_def")
            if epa_o is not None and epa_d is not None:
                # ~ 1 EPA/play of net efficiency ≈ 60 points/game; blend 50/50
                epa_rating = (float(epa_o) - float(epa_d)) * 60.0
                r = 0.5 * r + 0.5 * epa_rating
                used[f"{label}_epa_net"] = float(epa_o) - float(epa_d)
            used[f"{label}_rating"] = r
            return r

        margin = rating(home, "home") - rating(away, "away") + spec.home_adv
        # rest / situational nudges
        margin += 0.5 * (_g(home, "rest_days", 7) - _g(away, "rest_days", 7)) / 7.0
        if _g(home, "qb_is_backup", 0) >= 1:
            margin -= 4.0
            notes.append("Home team starting a backup QB (-4)")
        if _g(away, "qb_is_backup", 0) >= 1:
            margin += 4.0
            notes.append("Away team starting a backup QB (+4)")
        p_home = clamp(margin_to_prob(margin, spec.margin_sd), 0.03, 0.97)
        h_pts = (_g(home, "ppg", 22.0) + _g(away, "pa_pg", 22.0)) / 2.0
        a_pts = (_g(away, "ppg", 22.0) + _g(home, "pa_pg", 22.0)) / 2.0
        total = h_pts + a_pts
        out = ModelOutput(p_home, 1 - p_home, 0.0, total, margin, notes=notes, inputs_used=used)
        line = ctx.get("total_line")
        if isinstance(line, (int, float)):
            out.set_total(total, spec.total_sd, float(line))
        spread = ctx.get("spread_home")
        if isinstance(spread, (int, float)):
            out.set_spread(margin, spec.margin_sd, float(spread))
        missing = [k for k in ("point_diff", "ppg", "pa_pg") if k not in home or k not in away]
        out.missing_inputs = missing
        out.confidence = 1.0 - 0.3 * len(missing)
        return out
    return model


SPEC_NFL = SportSpec(
    key="nfl",
    name="NFL",
    odds_api_keys=["americanfootball_nfl"],
    espn_paths=["football/nfl"],
    markets=["h2h", "spreads", "totals"],
    three_way=False,
    key_numbers_spread=[3.0, 7.0, 10.0, 6.0, 4.0, 14.0],
    key_numbers_total=[41.0, 44.0, 47.0, 51.0, 37.0],
    half_life_days=45,        # weekly sport: ~6 games
    season_penalty=0.30,
    season_start_md=(9, 4),
    big_move_h2h=0.03,
    big_move_spread=1.0,
    big_move_total=1.0,
    margin_sd=13.5,
    total_sd=10.0,
    home_adv=1.5,
    stats=COMMON,
    model=make_model("nfl"),
    tags=["weekly", "key-numbers"],
)

SPEC_NCAAF = SportSpec(
    key="ncaaf",
    name="College Football",
    odds_api_keys=["americanfootball_ncaaf"],
    espn_paths=["football/college-football"],
    markets=["h2h", "spreads", "totals"],
    three_way=False,
    key_numbers_spread=[3.0, 7.0, 10.0, 14.0, 17.0, 21.0],
    key_numbers_total=[45.0, 51.0, 55.0, 59.0, 65.0],
    half_life_days=40,
    season_penalty=0.25,      # rosters churn more (portal) => old data worth less
    season_start_md=(8, 24),
    big_move_h2h=0.03,
    big_move_spread=1.5,
    big_move_total=1.5,
    margin_sd=16.5,
    total_sd=13.0,
    home_adv=2.5,
    stats=COMMON + NCAAF_EXTRA,
    model=make_model("ncaaf"),
    tags=["weekly", "key-numbers", "high-variance"],
)
