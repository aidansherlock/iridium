"""
Soccer: three-way markets and Poisson goals.

Soccer has a third outcome (the draw), which most bettors under-price and
most books over-price. Expected goals (xG) is the stat that matters; actual
goals are noisy. Iridium models each side's goals as Poisson with a
Dixon-Coles correction for the 0-0 / 1-0 / 0-1 / 1-1 scores, which plain
Poisson gets wrong.

Covers: EPL, MLS, La Liga, Bundesliga, Serie A, Champions League (configurable).
"""
from __future__ import annotations

from typing import Any, Dict

from .base import ModelOutput, SportSpec, clamp, matrix_cover_triple, matrix_outcomes, matrix_over_triple, poisson_matrix, stat

LEAGUE_GPG_HOME = 1.55
LEAGUE_GPG_AWAY = 1.25

STATS = [
    stat("gf_pg", "Goals for per game", "team", "offense", True, "g"),
    stat("ga_pg", "Goals against per game", "team", "defense", False, "g"),
    stat("xg_for_pg", "xG for per game", "team", "advanced", True, "xg", "external"),
    stat("xg_against_pg", "xG against per game", "team", "advanced", False, "xg", "external"),
    stat("npxg_diff", "Non-penalty xG difference", "team", "advanced", True, "xg", "external"),
    stat("shots_pg", "Shots per game", "team", "offense", True, ""),
    stat("sot_pg", "Shots on target per game", "team", "offense", True, ""),
    stat("shots_against_pg", "Shots against per game", "team", "defense", False, ""),
    stat("shot_conversion", "Shot conversion %", "team", "offense", None, "%", "derived", "Extreme values regress"),
    stat("possession_pct", "Possession %", "team", "advanced", None, "%"),
    stat("ppda", "PPDA (pressing intensity)", "team", "advanced", False, "", "external"),
    stat("set_piece_goal_pct", "Share of goals from set pieces", "team", "advanced", None, "%", "external"),
    stat("clean_sheet_pct", "Clean-sheet %", "team", "defense", True, "%", "derived"),
    stat("btts_pct", "Both teams scored %", "team", "market", None, "%", "derived"),
    stat("over25_pct", "Over 2.5 %", "team", "market", None, "%", "derived"),
    stat("first_half_goal_pct", "Games with a 1st-half goal %", "team", "market", None, "%", "derived"),
    stat("corners_pg", "Corners per game", "team", "props", True, ""),
    stat("cards_pg", "Cards per game", "team", "props", None, ""),
    stat("penalties_won_pg", "Penalties won per game", "team", "advanced", True, "", "derived"),
    stat("home_ppg", "Points per game at home", "team", "results", True, "", "derived"),
    stat("away_ppg", "Points per game away", "team", "results", True, "", "derived"),
    stat("form_l5_ppg", "Points per game, last 5", "team", "form", True, "", "derived"),
    stat("xg_form_l5", "xG difference, last 5", "team", "form", True, "xg", "external"),
    stat("league_position", "League position", "team", "results", False, ""),
    stat("elo", "Elo rating", "team", "advanced", True, "", "external"),
    stat("win_pct", "Win %", "team", "results", True, "%"),
    stat("draw_pct", "Draw %", "team", "results", None, "%", "derived"),
    stat("goal_diff", "Goal difference", "team", "results", True, "g"),
    # players
    stat("p_goals_pg", "Goals per game", "player", "props", True, "", "external"),
    stat("p_xg_pg", "xG per game", "player", "props", True, "", "external"),
    stat("p_shots_pg", "Shots per game", "player", "props", True, "", "external"),
    stat("p_sot_pg", "Shots on target per game", "player", "props", True, "", "external"),
    stat("p_assists_pg", "Assists per game", "player", "props", True, "", "external"),
    stat("p_minutes_l5", "Minutes, last 5", "player", "situational", True, "min", "external"),
    stat("gk_save_pct", "Goalkeeper save %", "goalie", "defense", True, "%", "external"),
    stat("gk_psxg_diff", "GK post-shot xG minus goals", "goalie", "advanced", True, "", "external"),
    # situational
    stat("rest_days", "Days of rest", "context", "situational", True, "days", "derived"),
    stat("fixture_congestion", "Matches in last 14 days", "context", "situational", False, "", "derived"),
    stat("midweek_europe", "Played in Europe midweek", "context", "situational", False, "", "derived"),
    stat("manager_change_recent", "New manager (last 30 days)", "context", "situational", None, "", "external"),
    stat("key_players_out", "Key players out / suspended", "context", "situational", False, "", "external"),
    stat("travel_km", "Travel distance", "context", "situational", False, "km", "derived"),
    stat("motivation", "Stakes (title/relegation/dead rubber)", "context", "situational", None, "", "external"),
    stat("h2h_win_pct_decayed", "Head-to-head win % (decay-weighted)", "team", "advanced", True, "%", "derived"),
]


def _g(d: Dict[str, float], key: str, default: float) -> float:
    v = d.get(key)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def model(home: Dict[str, float], away: Dict[str, float], ctx: Dict[str, Any]) -> ModelOutput:
    used, notes = {}, []
    lg = (LEAGUE_GPG_HOME + LEAGUE_GPG_AWAY) / 2.0
    h_att = _g(home, "xg_for_pg", _g(home, "gf_pg", lg)) / lg
    h_def = _g(home, "xg_against_pg", _g(home, "ga_pg", lg)) / lg
    a_att = _g(away, "xg_for_pg", _g(away, "gf_pg", lg)) / lg
    a_def = _g(away, "xg_against_pg", _g(away, "ga_pg", lg)) / lg
    lam_h = clamp(LEAGUE_GPG_HOME * h_att * a_def, 0.3, 4.5)
    lam_a = clamp(LEAGUE_GPG_AWAY * a_att * h_def, 0.3, 4.5)
    if _g(home, "fixture_congestion", 0) >= 4:
        lam_h *= 0.95
        notes.append("Home side congested (-5% attack)")
    if _g(away, "fixture_congestion", 0) >= 4:
        lam_a *= 0.95
        notes.append("Away side congested (-5% attack)")
    used.update({"lambda_home": lam_h, "lambda_away": lam_a})
    m = poisson_matrix(lam_h, lam_a, 10, rho=-0.13)
    oc = matrix_outcomes(m)
    out = ModelOutput(oc["home"], oc["away"], oc["draw"], lam_h + lam_a, lam_h - lam_a, notes=notes, inputs_used=used)
    line = ctx.get("total_line")
    if isinstance(line, (int, float)):
        out.over_triple = matrix_over_triple(m, float(line))
        out.over_prob = out.over_triple.win
    spread = ctx.get("spread_home")
    if isinstance(spread, (int, float)):
        out.cover_triple = matrix_cover_triple(m, float(spread))
        out.home_cover_prob = out.cover_triple.win
    keys = ("gf_pg", "ga_pg", "xg_for_pg", "xg_against_pg")
    out.missing_inputs = [k for k in keys if k not in home or k not in away]
    out.confidence = 0.35 + 0.15 * (len(keys) - len(out.missing_inputs))
    return out


SPEC = SportSpec(
    key="soccer", name="Soccer",
    odds_api_keys=["soccer_epl", "soccer_usa_mls", "soccer_spain_la_liga", "soccer_germany_bundesliga", "soccer_italy_serie_a", "soccer_uefa_champs_league"],
    espn_paths=["soccer/eng.1", "soccer/usa.1", "soccer/esp.1", "soccer/ger.1", "soccer/ita.1", "soccer/uefa.champions"],
    markets=["h2h", "spreads", "totals"], three_way=True,
    key_numbers_spread=[0.5, 1.0, 1.5], key_numbers_total=[2.5, 3.5],
    half_life_days=35, season_penalty=0.30, season_start_md=(8, 10),
    big_move_h2h=0.03, big_move_spread=0.25, big_move_total=0.25,
    margin_sd=1.6, total_sd=1.7, home_adv=0.3, stats=STATS, model=model,
    tags=["three-way", "xg-driven", "draw-heavy"],
)
