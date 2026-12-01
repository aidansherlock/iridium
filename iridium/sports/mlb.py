"""
MLB: pitcher-centric.

Your own process was: (1) head-to-head history, (2) the starting pitcher's
history against this opponent and his win rate, (3) the Pinnacle signal.
This module keeps all three, but fixes the weakness you noticed in step 1:
old head-to-head games are decay-weighted and stamped with a Freshness Index,
so a record built on 2025 games can't masquerade as a 2026 trend.

Baseline model
--------------
Expected runs for each side come from three ingredients:
    team offense  (runs per game vs league average)
  x opposing starter quality (FIP-based; ~60% of the game's outs)
  x opposing bullpen quality (ERA/FIP; the other ~40%)
  x park factor
Win probability then comes from the Pythagenpat formula with a home-field
nudge (MLB home teams win ~53-54%).
"""
from __future__ import annotations

from typing import Any, Dict

from .base import (ModelOutput, SportSpec, clamp, inv_logit, logit, normal_cdf, pythagorean, stat)

LEAGUE_RPG = 4.45
LEAGUE_ERA = 4.05
LEAGUE_FIP = 4.05
SP_SHARE = 0.60     # share of innings covered by the starter, on average

STATS = [
    # ---- team offense ----
    stat("runs_per_game", "Runs per game", "team", "offense", True, "runs", "mlb_statsapi"),
    stat("hits_per_game", "Hits per game", "team", "offense", True, "hits", "mlb_statsapi"),
    stat("hr_per_game", "Home runs per game", "team", "offense", True, "hr", "mlb_statsapi"),
    stat("avg", "Batting average", "team", "offense", True, "", "mlb_statsapi"),
    stat("obp", "On-base %", "team", "offense", True, "", "mlb_statsapi"),
    stat("slg", "Slugging %", "team", "offense", True, "", "mlb_statsapi"),
    stat("ops", "OPS", "team", "offense", True, "", "mlb_statsapi"),
    stat("iso", "Isolated power (SLG-AVG)", "team", "offense", True, "", "derived"),
    stat("babip", "BABIP (luck check)", "team", "offense", None, "", "mlb_statsapi", "Far above .300 usually regresses down"),
    stat("k_pct", "Strikeout % (hitting)", "team", "offense", False, "%", "derived"),
    stat("bb_pct", "Walk % (hitting)", "team", "offense", True, "%", "derived"),
    stat("woba", "wOBA", "team", "offense", True, "", "derived"),
    stat("wrc_plus", "wRC+", "team", "offense", True, "", "external"),
    stat("sb_per_game", "Stolen bases per game", "team", "offense", True, "", "mlb_statsapi"),
    stat("ops_vs_lhp", "OPS vs LHP", "team", "offense", True, "", "mlb_statsapi"),
    stat("ops_vs_rhp", "OPS vs RHP", "team", "offense", True, "", "mlb_statsapi"),
    stat("ops_home", "OPS at home", "team", "offense", True, "", "mlb_statsapi"),
    stat("ops_away", "OPS on the road", "team", "offense", True, "", "mlb_statsapi"),
    stat("runs_l10", "Runs per game, last 10", "team", "form", True, "runs", "derived"),
    stat("ops_l15", "OPS, last 15 games", "team", "form", True, "", "derived"),
    stat("first_inning_run_pct", "Games scoring in the 1st inning %", "team", "offense", True, "%", "derived", "YRFI/NRFI"),
    # ---- team pitching / defense ----
    stat("runs_allowed_per_game", "Runs allowed per game", "team", "defense", False, "runs", "mlb_statsapi"),
    stat("era", "Team ERA", "team", "pitching", False, "", "mlb_statsapi"),
    stat("fip", "Team FIP", "team", "pitching", False, "", "derived"),
    stat("xfip", "Team xFIP", "team", "pitching", False, "", "external"),
    stat("whip", "Team WHIP", "team", "pitching", False, "", "mlb_statsapi"),
    stat("k9", "K per 9 (pitching)", "team", "pitching", True, "", "mlb_statsapi"),
    stat("bb9", "BB per 9 (pitching)", "team", "pitching", False, "", "mlb_statsapi"),
    stat("hr9", "HR per 9 (pitching)", "team", "pitching", False, "", "mlb_statsapi"),
    stat("gb_pct", "Ground-ball %", "team", "pitching", None, "%", "external"),
    stat("lob_pct", "Strand rate (LOB%)", "team", "pitching", None, "%", "derived", "Far above 75% usually regresses"),
    stat("babip_against", "BABIP against", "team", "pitching", None, "", "mlb_statsapi"),
    stat("bullpen_era", "Bullpen ERA", "team", "pitching", False, "", "derived"),
    stat("bullpen_fip", "Bullpen FIP", "team", "pitching", False, "", "derived"),
    stat("bullpen_whip", "Bullpen WHIP", "team", "pitching", False, "", "derived"),
    stat("bullpen_k9", "Bullpen K/9", "team", "pitching", True, "", "derived"),
    stat("bullpen_ip_l3", "Bullpen innings, last 3 days (fatigue)", "team", "situational", False, "ip", "derived"),
    stat("save_pct", "Save conversion %", "team", "pitching", True, "%", "mlb_statsapi"),
    stat("defensive_efficiency", "Defensive efficiency", "team", "defense", True, "", "derived"),
    stat("errors_per_game", "Errors per game", "team", "defense", False, "", "mlb_statsapi"),
    stat("drs", "Defensive runs saved", "team", "defense", True, "runs", "external"),
    # ---- results / market ----
    stat("win_pct", "Win %", "team", "results", True, "%", "mlb_statsapi"),
    stat("run_diff", "Run differential", "team", "results", True, "runs", "mlb_statsapi"),
    stat("pythag_win_pct", "Pythagorean win %", "team", "results", True, "%", "derived", "What the record *should* be"),
    stat("home_win_pct", "Home win %", "team", "results", True, "%", "mlb_statsapi"),
    stat("away_win_pct", "Road win %", "team", "results", True, "%", "mlb_statsapi"),
    stat("l10_win_pct", "Win %, last 10", "team", "form", True, "%", "derived"),
    stat("one_run_win_pct", "One-run game win %", "team", "results", None, "%", "derived", "Extreme values regress"),
    stat("as_favorite_win_pct", "Win % as favourite", "team", "market", True, "%", "odds"),
    stat("as_underdog_win_pct", "Win % as underdog", "team", "market", True, "%", "odds"),
    stat("run_line_cover_pct", "Run-line cover %", "team", "market", True, "%", "odds"),
    stat("over_pct", "Over %", "team", "market", None, "%", "odds"),
    # ---- starting pitcher ----
    stat("sp_era", "Starter ERA", "pitcher", "pitching", False, "", "mlb_statsapi"),
    stat("sp_fip", "Starter FIP (13HR+3(BB+HBP)-2K)/IP + constant", "pitcher", "pitching", False, "", "derived"),
    stat("sp_kbb_proxy", "Starter K/BB proxy (not FIP)", "pitcher", "pitching", False, "", "derived", "Used only when HR/HBP per start are unavailable"),
    stat("sp_xfip", "Starter xFIP", "pitcher", "pitching", False, "", "external"),
    stat("sp_whip", "Starter WHIP", "pitcher", "pitching", False, "", "mlb_statsapi"),
    stat("sp_k9", "Starter K/9", "pitcher", "pitching", True, "", "mlb_statsapi"),
    stat("sp_bb9", "Starter BB/9", "pitcher", "pitching", False, "", "mlb_statsapi"),
    stat("sp_hr9", "Starter HR/9", "pitcher", "pitching", False, "", "mlb_statsapi"),
    stat("sp_k_pct", "Starter K%", "pitcher", "pitching", True, "%", "derived"),
    stat("sp_bb_pct", "Starter BB%", "pitcher", "pitching", False, "%", "derived"),
    stat("sp_gb_pct", "Starter GB%", "pitcher", "pitching", None, "%", "external"),
    stat("sp_ip_per_start", "Innings per start", "pitcher", "pitching", True, "ip", "derived"),
    stat("sp_pitch_count_avg", "Average pitch count", "pitcher", "pitching", None, "", "derived"),
    stat("sp_days_rest", "Days of rest", "pitcher", "situational", None, "days", "mlb_statsapi"),
    stat("sp_win_pct", "Starter's personal win %", "pitcher", "results", True, "%", "mlb_statsapi"),
    stat("sp_team_win_pct_in_starts", "Team win % in his starts", "pitcher", "results", True, "%", "derived", "Your 'pitcher win %' step: the team version is the one that pays"),
    stat("sp_quality_start_pct", "Quality start %", "pitcher", "pitching", True, "%", "derived"),
    stat("sp_era_l5", "ERA, last 5 starts", "pitcher", "form", False, "", "derived"),
    stat("sp_fip_l5", "FIP, last 5 starts", "pitcher", "form", False, "", "derived"),
    stat("sp_vs_opp_starts", "Career starts vs this opponent", "pitcher", "advanced", None, "", "derived", "Your step 2"),
    stat("sp_vs_opp_era", "ERA vs this opponent (decay-weighted)", "pitcher", "advanced", False, "", "derived"),
    stat("sp_vs_opp_team_win_pct", "Team win % in his starts vs this opponent", "pitcher", "advanced", True, "%", "derived"),
    stat("sp_home_era", "ERA at home", "pitcher", "pitching", False, "", "derived"),
    stat("sp_away_era", "ERA on the road", "pitcher", "pitching", False, "", "derived"),
    stat("sp_day_era", "ERA in day games", "pitcher", "pitching", False, "", "derived"),
    stat("sp_night_era", "ERA at night", "pitcher", "pitching", False, "", "derived"),
    stat("sp_babip", "Starter BABIP", "pitcher", "pitching", None, "", "derived", "Luck check"),
    stat("sp_lob_pct", "Starter strand rate", "pitcher", "pitching", None, "%", "derived", "Luck check"),
    stat("sp_first_inning_era", "First-inning ERA", "pitcher", "pitching", False, "", "derived", "NRFI/YRFI"),
    stat("sp_velo_trend", "Fastball velocity trend", "pitcher", "advanced", True, "mph", "external"),
    stat("sp_hand", "Throwing hand", "pitcher", "situational", None, "", "mlb_statsapi"),
    # ---- batter props ----
    stat("b_avg", "AVG", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_obp", "OBP", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_slg", "SLG", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_ops", "OPS", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_iso", "ISO", "batter", "props", True, "", "derived"),
    stat("b_k_pct", "K%", "batter", "props", False, "%", "derived"),
    stat("b_bb_pct", "BB%", "batter", "props", True, "%", "derived"),
    stat("b_hr_per_pa", "HR per PA", "batter", "props", True, "", "derived"),
    stat("b_hits_per_game", "Hits per game", "batter", "props", True, "", "derived"),
    stat("b_tb_per_game", "Total bases per game", "batter", "props", True, "", "derived"),
    stat("b_rbi_per_game", "RBI per game", "batter", "props", True, "", "derived"),
    stat("b_runs_per_game", "Runs per game", "batter", "props", True, "", "derived"),
    stat("b_ops_vs_lhp", "OPS vs LHP", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_ops_vs_rhp", "OPS vs RHP", "batter", "props", True, "", "mlb_statsapi"),
    stat("b_ops_l7", "OPS, last 7", "batter", "form", True, "", "derived"),
    stat("b_hard_hit_pct", "Hard-hit %", "batter", "advanced", True, "%", "external"),
    stat("b_barrel_pct", "Barrel %", "batter", "advanced", True, "%", "external"),
    stat("b_lineup_slot", "Lineup slot", "batter", "situational", False, "", "mlb_statsapi"),
    # ---- context ----
    stat("park_factor_runs", "Park factor (runs)", "context", "situational", None, "", "derived"),
    stat("park_factor_hr", "Park factor (HR)", "context", "situational", None, "", "external"),
    stat("weather_temp", "Temperature", "context", "situational", None, "F", "external"),
    stat("wind_out_mph", "Wind blowing out", "context", "situational", None, "mph", "external"),
    stat("umpire_k_pct", "Umpire strike-zone K%", "context", "situational", None, "%", "external"),
    stat("day_game", "Day game", "context", "situational", None, "", "mlb_statsapi"),
    stat("travel_tz_change", "Time zones crossed", "context", "situational", False, "", "derived"),
    stat("h2h_win_pct_decayed", "Head-to-head win % (decay-weighted)", "team", "advanced", True, "%", "derived", "Your step 1, done properly"),
    stat("h2h_freshness", "Head-to-head Freshness Index", "team", "advanced", True, "", "derived"),
]


def _g(d: Dict[str, float], key: str, default: float) -> float:
    v = d.get(key)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def model(home: Dict[str, float], away: Dict[str, float], ctx: Dict[str, Any]) -> ModelOutput:
    """Expected runs -> Pythagenpat win probability, with starting pitchers."""
    used: Dict[str, float] = {}
    notes = []
    park = _g(home, "park_factor_runs", 1.0)

    def exp_runs(off: Dict[str, float], dfn: Dict[str, float], label: str) -> float:
        rpg = _g(off, "runs_per_game", LEAGUE_RPG)
        sp = _g(dfn, "sp_fip", _g(dfn, "sp_kbb_proxy", _g(dfn, "sp_era", LEAGUE_FIP)))
        bp = _g(dfn, "bullpen_fip", _g(dfn, "bullpen_era", LEAGUE_ERA))
        pitch_factor = SP_SHARE * (sp / LEAGUE_FIP) + (1 - SP_SHARE) * (bp / LEAGUE_ERA)
        off_factor = rpg / LEAGUE_RPG
        runs = LEAGUE_RPG * off_factor * pitch_factor * park
        used[f"{label}_rpg"] = rpg
        used[f"{label}_opp_sp_fip"] = sp
        used[f"{label}_opp_bullpen"] = bp
        return runs

    h_runs = exp_runs(home, away, "home")
    a_runs = exp_runs(away, home, "away")
    exponent = ((h_runs + a_runs) ** 0.287) if (h_runs + a_runs) > 0 else 1.83
    p_home = pythagorean(h_runs, a_runs, exponent)
    # home-field nudge (~+0.16 on the logit scale ≈ 54/46 for even teams)
    p_home = inv_logit(logit(p_home) + 0.16)
    # blend a little toward the teams' Pythagorean records to stabilise
    hp = _g(home, "pythag_win_pct", _g(home, "win_pct", 0.5))
    ap = _g(away, "pythag_win_pct", _g(away, "win_pct", 0.5))
    from .base import log5
    p_rec = log5(hp, ap)
    p_home = clamp(0.75 * p_home + 0.25 * p_rec, 0.05, 0.95)
    total = h_runs + a_runs
    out = ModelOutput(p_home, 1 - p_home, 0.0, total, h_runs - a_runs, notes=notes, inputs_used=used)
    line = ctx.get("total_line")
    if isinstance(line, (int, float)):
        out.set_total(total, SPEC.total_sd, float(line))          # integer totals (8, 9) keep their push mass
    spread = ctx.get("spread_home")
    if isinstance(spread, (int, float)):
        # run line: margin ~ approx normal with sd 3.2 but skewed; fine for a baseline
        out.set_spread(h_runs - a_runs, SPEC.margin_sd, float(spread))
    missing = [k for k in ("runs_per_game", "sp_fip", "bullpen_fip") if k not in home or k not in away]
    out.missing_inputs = missing
    out.confidence = 1.0 - 0.25 * len(missing)
    if missing:
        notes.append(f"Baseline used league averages for: {', '.join(missing)}")
    return out


SPEC = SportSpec(
    key="mlb",
    name="MLB",
    odds_api_keys=["baseball_mlb"],
    espn_paths=["baseball/mlb"],
    markets=["h2h", "spreads", "totals"],
    three_way=False,
    key_numbers_spread=[1.5],
    key_numbers_total=[7.0, 7.5, 8.0, 8.5, 9.0],
    half_life_days=25,
    season_penalty=0.35,
    season_start_md=(3, 25),
    big_move_h2h=0.025,
    big_move_spread=0.5,
    big_move_total=0.5,
    margin_sd=3.2,
    total_sd=3.6,
    home_adv=0.15,
    stats=STATS,
    model=model,
    tags=["daily", "pitcher-driven", "low-scoring"],
)
