"""
NBA, WNBA and men's college basketball share one efficiency engine.

Basketball is the most "efficiency-driven" sport: points per 100 possessions
on offense and defense, times pace, explains most of what happens. Rest is
the biggest situational factor (back-to-backs cost ~1.5-2 points), and star
availability swings lines more than in any other sport.

Baseline model
--------------
Expected margin = (home net rating - away net rating) * pace factor + home
advantage, with rest adjustments. Margin ~ Normal(sd 12 / 10.5 / 11).
"""
from __future__ import annotations

from typing import Any, Dict, List

from .base import ModelOutput, SportSpec, StatDef, clamp, margin_to_prob, stat

COMMON: List[StatDef] = [
    # ---- team ----
    stat("ppg", "Points per game", "team", "offense", True, "pts"),
    stat("papg", "Points allowed per game", "team", "defense", False, "pts"),
    stat("ortg", "Offensive rating (pts/100 poss)", "team", "advanced", True, "", "derived"),
    stat("drtg", "Defensive rating (pts allowed/100 poss)", "team", "advanced", False, "", "derived"),
    stat("net_rtg", "Net rating", "team", "advanced", True, "", "derived"),
    stat("pace", "Pace (possessions/48)", "team", "advanced", None, "", "derived"),
    stat("efg_pct", "Effective FG%", "team", "offense", True, "%", "derived"),
    stat("ts_pct", "True shooting %", "team", "offense", True, "%", "derived"),
    stat("three_pa_rate", "3PA rate", "team", "offense", None, "%", "derived"),
    stat("three_pct", "3P%", "team", "offense", True, "%"),
    stat("three_pct_l10", "3P%, last 10 (variance check)", "team", "form", None, "%", "derived"),
    stat("ft_rate", "FT rate", "team", "offense", True, "%", "derived"),
    stat("ft_pct", "FT%", "team", "offense", True, "%"),
    stat("tov_pct", "Turnover %", "team", "offense", False, "%", "derived"),
    stat("oreb_pct", "Offensive rebound %", "team", "offense", True, "%", "derived"),
    stat("dreb_pct", "Defensive rebound %", "team", "defense", True, "%", "derived"),
    stat("ast_pct", "Assist %", "team", "offense", True, "%", "derived"),
    stat("paint_pts_pg", "Points in the paint", "team", "offense", True, "pts"),
    stat("fastbreak_pts_pg", "Fast-break points", "team", "offense", True, "pts"),
    stat("bench_pts_pg", "Bench points", "team", "offense", True, "pts"),
    stat("opp_efg_pct", "Opponent eFG%", "team", "defense", False, "%", "derived"),
    stat("opp_three_pct", "Opponent 3P%", "team", "defense", False, "%", "derived", "Mostly luck: regresses"),
    stat("blocks_pg", "Blocks per game", "team", "defense", True, ""),
    stat("steals_pg", "Steals per game", "team", "defense", True, ""),
    stat("clutch_net_rtg", "Clutch net rating", "team", "advanced", None, "", "derived", "Extreme values regress"),
    stat("home_net_rtg", "Net rating at home", "team", "advanced", True, "", "derived"),
    stat("away_net_rtg", "Net rating away", "team", "advanced", True, "", "derived"),
    stat("l10_net_rtg", "Net rating, last 10", "team", "form", True, "", "derived"),
    stat("starters_net_rtg", "Starting-five net rating", "team", "advanced", True, "", "external"),
    stat("garbage_adj_net", "Garbage-time-adjusted net rating", "team", "advanced", True, "", "external"),
    stat("win_pct", "Win %", "team", "results", True, "%"),
    stat("pythag_win_pct", "Pythagorean win %", "team", "results", True, "%", "derived"),
    stat("ats_pct", "ATS %", "team", "market", True, "%", "odds"),
    stat("over_pct", "Over %", "team", "market", None, "%", "odds"),
    stat("ats_as_dog", "ATS % as underdog", "team", "market", True, "%", "odds"),
    stat("margin_variance", "Margin variance", "team", "advanced", None, "", "derived"),
    # ---- player props ----
    stat("p_pts_pg", "Points per game", "player", "props", True, "pts"),
    stat("p_reb_pg", "Rebounds per game", "player", "props", True, ""),
    stat("p_ast_pg", "Assists per game", "player", "props", True, ""),
    stat("p_3pm_pg", "3PM per game", "player", "props", True, ""),
    stat("p_pra_pg", "Points+Rebounds+Assists", "player", "props", True, "", "derived"),
    stat("p_min_pg", "Minutes per game", "player", "props", True, "min"),
    stat("p_usage_pct", "Usage %", "player", "advanced", True, "%", "derived"),
    stat("p_pts_l10", "Points, last 10", "player", "form", True, "pts", "derived"),
    stat("p_hit_rate_vs_line", "Hit rate vs prop line", "player", "props", True, "%", "derived"),
    stat("p_opp_pos_def_rank", "Opponent defence vs position", "player", "advanced", None, "", "external"),
    stat("p_status", "Injury status", "player", "situational", None, "", "external"),
    # ---- situational ----
    stat("rest_days", "Days of rest", "context", "situational", True, "days", "derived"),
    stat("b2b", "Back-to-back", "context", "situational", False, "", "derived"),
    stat("three_in_four", "3 games in 4 nights", "context", "situational", False, "", "derived"),
    stat("travel_tz_change", "Time zones crossed", "context", "situational", False, "", "derived"),
    stat("altitude", "Altitude game (Denver/Utah)", "context", "situational", None, "", "derived"),
    stat("key_players_out", "Key players out", "context", "situational", False, "", "external"),
    stat("h2h_cover_pct_decayed", "Head-to-head cover % (decay-weighted)", "team", "advanced", True, "%", "derived"),
]

NCAAMB_EXTRA: List[StatDef] = [
    stat("adj_o", "Adjusted offensive efficiency", "team", "advanced", True, "", "external"),
    stat("adj_d", "Adjusted defensive efficiency", "team", "advanced", False, "", "external"),
    stat("adj_em", "Adjusted efficiency margin", "team", "advanced", True, "", "external"),
    stat("adj_tempo", "Adjusted tempo", "team", "advanced", None, "", "external"),
    stat("luck", "Luck rating", "team", "advanced", None, "", "external", "High luck regresses"),
    stat("sos", "Strength of schedule", "team", "advanced", True, "", "external"),
    stat("experience", "Roster experience (yrs)", "team", "advanced", True, "yrs", "external"),
    stat("bench_minutes_pct", "Bench minutes %", "team", "advanced", None, "%", "external"),
    stat("three_pt_reliance", "3-point reliance", "team", "offense", None, "%", "derived", "High reliance = high variance"),
    stat("home_court_rating", "Venue home-court strength", "context", "situational", True, "", "external"),
    stat("conference_game", "Conference game", "context", "situational", None, "", "derived"),
    stat("neutral_site", "Neutral site", "context", "situational", None, "", "derived"),
    stat("ap_rank", "AP rank", "team", "results", True, ""),
    stat("net_rank", "NET rank", "team", "results", True, "", "external"),
]

WNBA_EXTRA: List[StatDef] = [
    stat("pace_40", "Pace (possessions/40)", "team", "advanced", None, "", "derived"),
    stat("commissioners_cup", "Commissioner's Cup game", "context", "situational", None, "", "derived"),
    stat("post_break", "First game after All-Star/Olympic break", "context", "situational", None, "", "derived"),
]


def _g(d: Dict[str, float], key: str, default: float) -> float:
    v = d.get(key)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def make_model(spec_key: str):
    def model(home: Dict[str, float], away: Dict[str, float], ctx: Dict[str, Any]) -> ModelOutput:
        spec = {"nba": SPEC_NBA, "wnba": SPEC_WNBA, "ncaamb": SPEC_NCAAMB}[spec_key]
        used, notes = {}, []
        league_pace = {"nba": 99.0, "wnba": 96.0, "ncaamb": 68.0}[spec_key]
        league_ortg = {"nba": 114.0, "wnba": 102.0, "ncaamb": 105.0}[spec_key]

        def net(t: Dict[str, float], label: str) -> float:
            n = t.get("adj_em") if spec_key == "ncaamb" else None
            if n is None:
                n = t.get("net_rtg")
            if n is None:
                n = (_g(t, "ppg", league_ortg) - _g(t, "papg", league_ortg)) * (100.0 / league_pace)
            games = _g(t, "games", 20.0)
            shrink = games / (games + 8.0)
            used[f"{label}_net"] = float(n)
            return float(n) * shrink

        pace = (_g(home, "pace", league_pace) + _g(away, "pace", league_pace)) / 2.0
        margin = (net(home, "home") - net(away, "away")) * (pace / 100.0) + spec.home_adv
        if _g(home, "neutral_site", 0) >= 1:
            margin -= spec.home_adv
            notes.append("Neutral site: home advantage removed")
        # rest
        if _g(home, "b2b", 0) >= 1:
            margin -= 1.5
            notes.append("Home on a back-to-back (-1.5)")
        if _g(away, "b2b", 0) >= 1:
            margin += 1.5
            notes.append("Away on a back-to-back (+1.5)")
        margin -= 1.0 * _g(home, "key_players_out", 0) * 2.0
        margin += 1.0 * _g(away, "key_players_out", 0) * 2.0
        p_home = clamp(margin_to_prob(margin, spec.margin_sd), 0.02, 0.98)
        h_ortg = _g(home, "ortg", league_ortg)
        a_ortg = _g(away, "ortg", league_ortg)
        h_drtg = _g(home, "drtg", league_ortg)
        a_drtg = _g(away, "drtg", league_ortg)
        total = ((h_ortg + a_drtg) / 2.0 + (a_ortg + h_drtg) / 2.0) * pace / 100.0
        out = ModelOutput(p_home, 1 - p_home, 0.0, total, margin, notes=notes, inputs_used=used)
        line = ctx.get("total_line")
        if isinstance(line, (int, float)):
            out.set_total(total, spec.total_sd, float(line))
        spread = ctx.get("spread_home")
        if isinstance(spread, (int, float)):
            out.set_spread(margin, spec.margin_sd, float(spread))
        keys = ("net_rtg", "ortg", "drtg", "pace")
        out.missing_inputs = [k for k in keys if k not in home or k not in away]
        out.confidence = 0.4 + 0.15 * (len(keys) - len(out.missing_inputs))
        return out
    return model


SPEC_NBA = SportSpec(
    key="nba", name="NBA", odds_api_keys=["basketball_nba"], espn_paths=["basketball/nba"],
    markets=["h2h", "spreads", "totals"], three_way=False,
    key_numbers_spread=[], key_numbers_total=[],
    half_life_days=20, season_penalty=0.30, season_start_md=(10, 21),
    big_move_h2h=0.03, big_move_spread=1.5, big_move_total=2.0,
    margin_sd=12.0, total_sd=18.0, home_adv=2.3, stats=COMMON, model=make_model("nba"),
    tags=["daily", "rest-sensitive", "star-driven"],
)

SPEC_WNBA = SportSpec(
    key="wnba", name="WNBA", odds_api_keys=["basketball_wnba"], espn_paths=["basketball/wnba"],
    markets=["h2h", "spreads", "totals"], three_way=False,
    key_numbers_spread=[], key_numbers_total=[],
    half_life_days=18, season_penalty=0.30, season_start_md=(5, 15),
    big_move_h2h=0.03, big_move_spread=1.5, big_move_total=2.0,
    margin_sd=10.5, total_sd=14.0, home_adv=2.0, stats=COMMON + WNBA_EXTRA, model=make_model("wnba"),
    tags=["daily", "rest-sensitive", "small-league"],
)

SPEC_NCAAMB = SportSpec(
    key="ncaamb", name="College Basketball", odds_api_keys=["basketball_ncaab"], espn_paths=["basketball/mens-college-basketball"],
    markets=["h2h", "spreads", "totals"], three_way=False,
    key_numbers_spread=[], key_numbers_total=[],
    half_life_days=25, season_penalty=0.20, season_start_md=(11, 4),
    big_move_h2h=0.03, big_move_spread=1.5, big_move_total=2.0,
    margin_sd=11.0, total_sd=13.5, home_adv=3.5, stats=COMMON + NCAAMB_EXTRA, model=make_model("ncaamb"),
    tags=["daily", "home-court-heavy", "high-variance"],
)
