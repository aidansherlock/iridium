"""
NHL: goalie-and-luck aware.

Hockey is low-scoring and heavily influenced by the goaltender and by plain
randomness (a team shooting 12% for a month will not keep doing it). The
stats that predict the future are shot-quality stats (xG, high-danger
chances), not goals. PDO (shooting% + save%) is the classic "luck detector":
far above 100 comes back down, far below comes back up.

Baseline model
--------------
Expected goals per side from goals-for / goals-against (xG when available)
and the starting goalie's save%. Poisson score grid -> P(home), P(away), and
regulation ties split with a slight lean to the better team (OT/SO).
"""
from __future__ import annotations

from typing import Any, Dict

from .base import ModelOutput, SportSpec, clamp, matrix_cover_triple, matrix_outcomes, matrix_over_triple, poisson_matrix, stat

LEAGUE_GPG = 3.05
LEAGUE_SV = 0.905

STATS = [
    stat("gf_pg", "Goals for per game", "team", "offense", True, "g", "nhl_api"),
    stat("ga_pg", "Goals against per game", "team", "defense", False, "g", "nhl_api"),
    stat("goal_diff", "Goal differential", "team", "results", True, "g", "nhl_api"),
    stat("xgf_pg", "Expected goals for per game", "team", "advanced", True, "xg", "external"),
    stat("xga_pg", "Expected goals against per game", "team", "advanced", False, "xg", "external"),
    stat("xgf_pct", "xG share (5v5)", "team", "advanced", True, "%", "external"),
    stat("cf_pct", "Corsi share (5v5)", "team", "advanced", True, "%", "external"),
    stat("hdcf_pct", "High-danger chance share", "team", "advanced", True, "%", "external"),
    stat("sh_pct", "Shooting %", "team", "offense", None, "%", "nhl_api", "Luck: regresses to ~10%"),
    stat("sv_pct", "Team save %", "team", "defense", True, "%", "nhl_api"),
    stat("pdo", "PDO (SH% + SV%)", "team", "advanced", None, "", "derived", "Luck detector: regresses to 100"),
    stat("pp_pct", "Power-play %", "team", "offense", True, "%", "nhl_api"),
    stat("pk_pct", "Penalty-kill %", "team", "defense", True, "%", "nhl_api"),
    stat("shots_for_pg", "Shots for per game", "team", "offense", True, "", "nhl_api"),
    stat("shots_against_pg", "Shots against per game", "team", "defense", False, "", "nhl_api"),
    stat("faceoff_pct", "Faceoff %", "team", "advanced", True, "%", "nhl_api"),
    stat("pim_pg", "Penalty minutes per game", "team", "advanced", False, "", "nhl_api"),
    stat("hits_pg", "Hits per game", "team", "advanced", None, "", "nhl_api"),
    stat("blocks_pg", "Blocked shots per game", "team", "defense", None, "", "nhl_api"),
    stat("giveaways_pg", "Giveaways per game", "team", "advanced", False, "", "nhl_api"),
    stat("first_period_gf_pct", "Share of games scoring first", "team", "advanced", True, "%", "derived"),
    stat("empty_net_gf", "Empty-net goals for", "team", "advanced", None, "", "derived", "Inflates goal diff / totals"),
    stat("reg_win_pct", "Regulation win %", "team", "results", True, "%", "derived"),
    stat("ot_game_pct", "Share of games going to OT", "team", "results", None, "%", "derived"),
    stat("win_pct", "Points %", "team", "results", True, "%", "nhl_api"),
    stat("pythag_win_pct", "Pythagorean win %", "team", "results", True, "%", "derived"),
    stat("l10_goal_diff", "Goal diff, last 10", "team", "form", True, "g", "derived"),
    stat("puckline_cover_pct", "Puck-line cover %", "team", "market", True, "%", "odds"),
    stat("over_pct", "Over %", "team", "market", None, "%", "odds"),
    # goalie
    stat("g_sv_pct", "Starting goalie save %", "goalie", "defense", True, "%", "nhl_api"),
    stat("g_gaa", "Starting goalie GAA", "goalie", "defense", False, "", "nhl_api"),
    stat("g_gsax", "Goals saved above expected", "goalie", "advanced", True, "", "external"),
    stat("g_quality_start_pct", "Quality start %", "goalie", "defense", True, "%", "derived"),
    stat("g_starts_l7", "Starts in last 7 days (fatigue)", "goalie", "situational", False, "", "derived"),
    stat("g_confirmed", "Starter confirmed", "goalie", "situational", None, "", "external"),
    stat("g_is_backup", "Backup goalie starting", "goalie", "situational", False, "", "external"),
    # skaters (props)
    stat("s_sog_pg", "Shots on goal per game", "skater", "props", True, "", "nhl_api"),
    stat("s_pts_pg", "Points per game", "skater", "props", True, "", "nhl_api"),
    stat("s_toi", "Time on ice", "skater", "props", True, "min", "nhl_api"),
    stat("s_pp_toi", "Power-play TOI", "skater", "props", True, "min", "nhl_api"),
    stat("s_ixg", "Individual expected goals", "skater", "advanced", True, "", "external"),
    # situational
    stat("rest_days", "Days of rest", "context", "situational", True, "days", "derived"),
    stat("b2b", "Back-to-back", "context", "situational", False, "", "derived"),
    stat("three_in_four", "3 games in 4 nights", "context", "situational", False, "", "derived"),
    stat("travel_tz_change", "Time zones crossed", "context", "situational", False, "", "derived"),
    stat("key_players_out", "Key players out", "context", "situational", False, "", "external"),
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

    def lam(off: Dict[str, float], dfn: Dict[str, float], label: str, home_side: bool) -> float:
        gf = _g(off, "xgf_pg", _g(off, "gf_pg", LEAGUE_GPG))
        ga = _g(dfn, "xga_pg", _g(dfn, "ga_pg", LEAGUE_GPG))
        base = (gf / LEAGUE_GPG) * (ga / LEAGUE_GPG) * LEAGUE_GPG
        # goalie adjustment: each .010 of save% ≈ 0.3 goals on ~30 shots
        sv = _g(dfn, "g_sv_pct", _g(dfn, "sv_pct", LEAGUE_SV))
        base *= (1 - sv) / (1 - LEAGUE_SV)
        if home_side:
            base *= 1.04
        if _g(off, "b2b", 0) >= 1:
            base *= 0.95
            notes.append(f"{label} on a back-to-back (-5% scoring)")
        used[f"{label}_lambda"] = base
        return clamp(base, 1.2, 5.5)

    lh = lam(home, away, "home", True)
    la = lam(away, home, "away", False)
    m = poisson_matrix(lh, la, 10)
    oc = matrix_outcomes(m)
    # regulation tie -> OT/SO: near coin flip, slight lean to better team
    lean = clamp(0.5 + (oc["home"] - oc["away"]) * 0.15, 0.4, 0.6)
    p_home = oc["home"] + oc["draw"] * lean
    p_home = clamp(p_home, 0.1, 0.9)
    total = lh + la
    out = ModelOutput(p_home, 1 - p_home, 0.0, total, lh - la, notes=notes, inputs_used=used)
    line = ctx.get("total_line")
    if isinstance(line, (int, float)):
        out.over_triple = matrix_over_triple(m, float(line))
        out.over_prob = out.over_triple.win
    spread = ctx.get("spread_home")
    if isinstance(spread, (int, float)):
        out.cover_triple = matrix_cover_triple(m, float(spread))
        out.home_cover_prob = out.cover_triple.win
    keys = ("gf_pg", "ga_pg", "g_sv_pct")
    out.missing_inputs = [k for k in keys if k not in home or k not in away]
    out.confidence = 0.4 + 0.2 * (len(keys) - len(out.missing_inputs))
    return out


SPEC = SportSpec(
    key="nhl", name="NHL", odds_api_keys=["icehockey_nhl"], espn_paths=["hockey/nhl"],
    markets=["h2h", "spreads", "totals"], three_way=False,
    key_numbers_spread=[1.5], key_numbers_total=[5.5, 6.0, 6.5],
    half_life_days=22, season_penalty=0.30, season_start_md=(10, 7),
    big_move_h2h=0.03, big_move_spread=0.5, big_move_total=0.5,
    margin_sd=2.3, total_sd=2.4, home_adv=0.12, stats=STATS, model=model,
    tags=["daily", "goalie-driven", "high-luck"],
)
