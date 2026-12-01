"""
Tennis: head-to-head matches, game spreads and game totals.

Tennis is priced per tournament on The Odds API (tennis_atp_us_open,
tennis_wta_wimbledon, ...), so the live provider discovers whichever
tennis keys are active today instead of hard-coding them.

Baseline model
--------------
Each player gets a rating from what we know: season win rate, recent form,
surface win rate, and serve/return quality (hold % plus break %). The
rating gap becomes a win probability on a logistic curve. Games handicap and
totals come from the expected match length.
"""
from __future__ import annotations

from typing import Any, Dict

from .base import ModelOutput, SportSpec, clamp, inv_logit, stat

STATS = [
    stat("win_pct", "Win % (season)", "player", "results", True, "%", "external"),
    stat("form_l10", "Win %, last 10 matches", "player", "form", True, "%", "derived"),
    stat("surface_win_pct", "Win % on this surface", "player", "results", True, "%", "external"),
    stat("hold_pct", "Service games held %", "player", "advanced", True, "%", "external"),
    stat("break_pct", "Return games won %", "player", "advanced", True, "%", "external"),
    stat("first_serve_pct", "First serves in %", "player", "advanced", True, "%", "external"),
    stat("first_serve_won_pct", "First-serve points won %", "player", "advanced", True, "%", "external"),
    stat("second_serve_won_pct", "Second-serve points won %", "player", "advanced", True, "%", "external"),
    stat("aces_per_match", "Aces per match", "player", "props", True, "", "external"),
    stat("double_faults_per_match", "Double faults per match", "player", "props", False, "", "external"),
    stat("bp_saved_pct", "Break points saved %", "player", "advanced", True, "%", "external"),
    stat("bp_converted_pct", "Break points converted %", "player", "advanced", True, "%", "external"),
    stat("games_won_pct", "Games won %", "player", "advanced", True, "%", "derived"),
    stat("tiebreak_win_pct", "Tiebreak win %", "player", "advanced", True, "%", "external"),
    stat("deciding_set_win_pct", "Deciding-set win %", "player", "results", True, "%", "external"),
    stat("ranking", "World ranking", "player", "results", False, "", "external"),
    stat("elo", "Elo rating (surface-adjusted)", "player", "advanced", True, "", "external"),
    stat("h2h_win_pct_decayed", "Head-to-head win % (decay-weighted)", "player", "advanced", True, "%", "derived"),
    stat("sets_played_l14d", "Sets played, last 14 days (fatigue)", "player", "situational", False, "", "derived"),
    stat("days_since_match", "Days since last match", "player", "situational", None, "days", "derived"),
    stat("retirements_season", "Retirements this season", "player", "situational", False, "", "external"),
    stat("surface", "Surface (hard/clay/grass)", "context", "situational", None, "", "odds"),
    stat("best_of", "Best of 3 / 5", "context", "situational", None, "", "odds"),
    stat("indoor", "Indoor", "context", "situational", None, "", "external"),
    stat("games_total_avg", "Total games per match (avg)", "player", "props", None, "", "derived"),
]


def _g(d: Dict[str, float], key: str, default: float) -> float:
    v = d.get(key)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def model(home: Dict[str, float], away: Dict[str, float], ctx: Dict[str, Any]) -> ModelOutput:
    """'home' is simply the first-listed player."""
    used, notes = {}, []

    def rating(p: Dict[str, float], label: str) -> float:
        wp = _g(p, "win_pct", 0.5)
        form = _g(p, "form_l10", wp)
        surf = _g(p, "surface_win_pct", wp)
        # serve/return strength: holding your own serve AND breaking the opponent's are both good, so they ADD
        # (hold 0.78 + break 0.22 = 1.00 for an average player). The old formula subtracted break %, which made a
        # better returner look worse.
        serve = _g(p, "hold_pct", 0.78) + _g(p, "break_pct", 0.22)
        r = 0.35 * wp + 0.25 * form + 0.2 * surf + 0.2 * (0.5 + (serve - 1.00) * 1.5)
        if p.get("elo") is not None:
            r = 0.5 * r + 0.5 * (0.5 + (float(p["elo"]) - 1800.0) / 800.0)
        used[f"{label}_rating"] = r
        return r

    gap = rating(home, "p1") - rating(away, "p2")
    p1 = clamp(inv_logit(gap * 6.0), 0.05, 0.95)
    fatigue = _g(home, "sets_played_l14d", 0) - _g(away, "sets_played_l14d", 0)
    if abs(fatigue) >= 6:
        p1 = clamp(p1 - 0.02 * (1 if fatigue > 0 else -1), 0.05, 0.95)
        notes.append("Fatigue difference (sets played in the last 14 days) applied")
    best_of = float(ctx.get("best_of") or 3)
    base_games = 22.5 if best_of == 3 else 36.0
    total = base_games - abs(p1 - 0.5) * 8.0            # lopsided matches are shorter
    margin = (p1 - 0.5) * 12.0                           # expected games margin for player 1
    out = ModelOutput(p1, 1 - p1, 0.0, total, margin, notes=notes, inputs_used=used)
    line = ctx.get("total_line")
    if isinstance(line, (int, float)):
        out.set_total(total, SPEC.total_sd, float(line))
    spread = ctx.get("spread_home")
    if isinstance(spread, (int, float)):
        out.set_spread(margin, SPEC.margin_sd, float(spread))
    have = [k for k in ("win_pct", "form_l10", "hold_pct") if k in home and k in away]
    out.missing_inputs = [k for k in ("win_pct", "form_l10", "hold_pct") if k not in have]
    out.confidence = 0.35 + 0.2 * len(have)
    return out


SPEC = SportSpec(
    key="tennis", name="Tennis",
    odds_api_keys=["tennis_*"],          # discovered live: every active tennis_* key
    espn_paths=["tennis/atp", "tennis/wta"],
    markets=["h2h", "spreads", "totals"], three_way=False,
    key_numbers_spread=[], key_numbers_total=[],
    half_life_days=30, season_penalty=0.35, season_start_md=(1, 1),
    big_move_h2h=0.03, big_move_spread=1.5, big_move_total=1.5,
    margin_sd=5.0, total_sd=4.5, home_adv=0.0, stats=STATS, model=model,
    tags=["individual", "tournament", "surface-dependent"],
)
