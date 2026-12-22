"""
Stat-driven signal families: trend, matchup, model, situational.

All of them refuse to fire on stale data. A trend built on last season is
reported (so you can see it) but it does not become a signal.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..models import Event, Signal
from ..sports.base import ModelOutput, SportSpec
from ..stats import matchup as mu
from ..stats import trends
from ..stats.profile import TeamProfile
from . import tier_for

# Which stats drive each market, per sport. (key, weight, market_group)
# market_group: "side" (moneyline/spread) or "total". Sign handled by higher_is_better.
DRIVERS: Dict[str, List[Tuple[str, float, str]]] = {
    "mlb": [("runs_per_game", 1.0, "side"), ("runs_allowed_per_game", 1.0, "side"), ("ops", 0.8, "side"), ("bullpen_era", 0.7, "side"),
            ("run_diff", 0.6, "side"), ("runs_per_game", 0.8, "total"), ("runs_allowed_per_game", 0.8, "total")],
    "nfl": [("point_diff", 1.0, "side"), ("yards_per_play", 0.8, "side"), ("def_yards_per_play", 0.8, "side"), ("turnover_diff", 0.5, "side"),
            ("ppg", 0.8, "total"), ("pa_pg", 0.8, "total")],
    "ncaaf": [("point_diff", 1.0, "side"), ("yards_per_play", 0.8, "side"), ("def_yards_per_play", 0.8, "side"), ("ppg", 0.8, "total"), ("pa_pg", 0.8, "total")],
    "nba": [("net_rtg", 1.0, "side"), ("ortg", 0.7, "side"), ("drtg", 0.7, "side"), ("efg_pct", 0.5, "side"), ("pace", 0.8, "total"), ("ppg", 0.6, "total"), ("papg", 0.6, "total")],
    "wnba": [("net_rtg", 1.0, "side"), ("ortg", 0.7, "side"), ("drtg", 0.7, "side"), ("pace", 0.8, "total"), ("ppg", 0.6, "total"), ("papg", 0.6, "total")],
    "ncaamb": [("net_rtg", 1.0, "side"), ("ortg", 0.7, "side"), ("drtg", 0.7, "side"), ("pace", 0.8, "total"), ("ppg", 0.6, "total"), ("papg", 0.6, "total")],
    "nhl": [("goal_diff", 0.8, "side"), ("gf_pg", 0.8, "side"), ("ga_pg", 0.8, "side"), ("sv_pct", 0.7, "side"), ("shots_for_pg", 0.5, "side"),
            ("gf_pg", 0.8, "total"), ("ga_pg", 0.8, "total"), ("pdo", 0.4, "total")],
    "soccer": [("gf_pg", 0.8, "side"), ("ga_pg", 0.8, "side"), ("form_l5_ppg", 0.6, "side"), ("sot_pg", 0.5, "side"),
               ("gf_pg", 0.8, "total"), ("ga_pg", 0.8, "total")],
    "tennis": [("games_won_pct", 1.0, "side"), ("form_l10", 0.8, "side"), ("aces_per_match", 0.3, "side")],
}

MIN_FRESH = 0.30


def _spec_hib(spec: SportSpec, key: str) -> Optional[bool]:
    for s in spec.stats:
        if s.key == key:
            return s.higher_is_better
    return True


def _report(spec: SportSpec, prof: TeamProfile, key: str) -> Optional[trends.TrendReport]:
    obs = prof.series.get(key)
    if not obs:
        return None
    label = next((s.label for s in spec.stats if s.key == key), key)
    return trends.analyze(key, label, obs, prof.asof, spec.half_life_days, prof.season_start, spec.season_penalty, _spec_hib(spec, key))


# ---------------------------------------------------------------------------- trend family

def evaluate_trends(spec: SportSpec, event: Event, home: TeamProfile, away: TeamProfile, now: datetime) -> Tuple[List[Signal], Dict[str, Any]]:
    """Return trend signals plus a 'trend table' (every driver stat, both teams) for display."""
    out: List[Signal] = []
    table: Dict[str, Any] = {"home": {}, "away": {}, "drivers": []}
    side_score = 0.0
    side_weight = 0.0
    tot_score = 0.0
    tot_weight = 0.0
    side_lines: List[str] = []
    tot_lines: List[str] = []
    fresh_vals: List[float] = []
    for key, w, group in DRIVERS.get(spec.key, []):
        hr, ar = _report(spec, home, key), _report(spec, away, key)
        if hr:
            table["home"][key] = hr.to_dict()
        if ar:
            table["away"][key] = ar.to_dict()
        if not hr or not ar or hr.weighted_mean is None or ar.weighted_mean is None:
            continue
        hib = _spec_hib(spec, key)
        cmp = trends.compare(hr, ar, hib)
        fresh = cmp.get("freshness") or 0.0
        if fresh < MIN_FRESH:
            continue
        fresh_vals.append(fresh)
        eff = cmp.get("effect_size") or 0.0
        if group == "side":
            # positive effect favours home when higher is better
            signed = eff if hib else -eff
            side_score += w * signed * fresh
            side_weight += w
            if abs(eff) >= 0.5:
                who = home.team if signed > 0 else away.team
                side_lines.append(f"{hr.label}: {home.team} {trends.TrendReport._f(hr.weighted_mean)} vs {away.team} {trends.TrendReport._f(ar.weighted_mean)} (recent-weighted) → favours {who}")
        else:
            # totals: both teams' scoring & conceding vs their own season baseline
            for prof_r, team in ((hr, home.team), (ar, away.team)):
                if prof_r.z_recent is None:
                    continue
                z = prof_r.z_recent if hib is not False else prof_r.z_recent  # scoring up OR conceding up both push totals up
                # for 'runs_allowed'/'pa_pg'/'ga_pg' (hib False) a rising value also means more total points
                tot_score += w * z * fresh
                tot_weight += w
                if abs(z) >= 1.0:
                    tot_lines.append(f"{team} {prof_r.label} recent run is {abs(z):.1f} SD {'above' if z > 0 else 'below'} their season norm")
        table["drivers"].append({"key": key, "group": group, "home": hr.weighted_mean, "away": ar.weighted_mean, "effect": eff, "freshness": fresh, "regression_home": hr.regression_flag, "regression_away": ar.regression_flag})
    avg_fresh = (sum(fresh_vals) / len(fresh_vals)) if fresh_vals else 0.0
    if side_weight > 0:
        agg = side_score / side_weight       # in SD units, freshness-weighted
        if abs(agg) >= 0.35:
            side = home.team if agg > 0 else away.team
            score = min(85.0, 40 + (abs(agg) / 1.0) * 45)
            steps = [f"On the stats that decide {spec.name} games (recent games weighted more), the numbers lean {side}: aggregate edge {abs(agg):.2f} SD."]
            steps += side_lines[:4]
            steps.append(f"Data freshness {avg_fresh:.2f}: {'mostly this season' if avg_fresh >= 0.6 else 'mixed old and new'}.")
            out.append(Signal("trend", "stat_edge", spec.key, event.id, "h2h", side, None, min(1.0, abs(agg)), score, tier_for(score),
                              {"aggregate_effect": agg, "freshness": avg_fresh, "lines": side_lines}, steps, now, avg_fresh))
    if tot_weight > 0:
        aggt = tot_score / tot_weight
        if abs(aggt) >= 0.6:
            side = "Over" if aggt > 0 else "Under"
            score = min(75.0, 38 + (abs(aggt) / 1.5) * 37)
            steps = [f"Both teams' recent scoring trends point {side.lower()} (aggregate {aggt:+.2f} SD vs their season norms)."] + tot_lines[:4]
            out.append(Signal("trend", "totals_lean", spec.key, event.id, "totals", side, None, min(1.0, abs(aggt) / 2), score, tier_for(score),
                              {"aggregate_z": aggt, "freshness": avg_fresh, "lines": tot_lines}, steps, now, avg_fresh))
    # regression fades: luck stats running hot => fade that team / lean under
    for prof, opp in ((home, away), (away, home)):
        for key in ("babip", "lob_pct", "three_pct", "sh_pct", "pdo", "shot_conversion", "one_run_win_pct"):
            r = _report(spec, prof, key)
            if r and r.regression_flag and r.freshness >= MIN_FRESH and r.z_recent is not None:
                hot = r.z_recent > 0
                side = opp.team if hot else prof.team
                score = 48.0
                steps = [f"{prof.team}'s {r.label} has been {'unusually high' if hot else 'unusually low'} lately ({abs(r.z_recent):.1f} SD). That stat is mostly luck and tends to snap back, which favours {side}."]
                out.append(Signal("trend", "regression_fade", spec.key, event.id, "h2h", side, None, 0.45, score, "WEAK", {"stat": key, "z": r.z_recent}, steps, now, r.freshness))
    return out, table


# ---------------------------------------------------------------------------- matchup family

def evaluate_matchups(spec: SportSpec, event: Event, home: TeamProfile, away: TeamProfile, now: datetime) -> Tuple[List[Signal], Dict[str, Any]]:
    out: List[Signal] = []
    info: Dict[str, Any] = {}
    games = list({(str(g.when)[:10], g.home, g.away): g for g in home.games + away.games}.values())   # same game from both schedules counts once
    h2h = mu.head_to_head(home.team, away.team, games, home.asof, spec.half_life_days, home.season_start, spec.season_penalty)
    info["h2h"] = {"summary": h2h.summary(), "n": h2h.n, "effective_n": h2h.effective_n, "freshness": h2h.freshness, "label": h2h.freshness_label,
                   "win_pct_raw": h2h.win_pct_raw, "win_pct_decayed": h2h.win_pct_decayed, "usable": h2h.usable, "games": h2h.games, "notes": h2h.notes}
    # each side's OWN share of the games played: a draw is a game neither won, so the away share is not "1 - home share"
    theirs = mu.head_to_head(away.team, home.team, games, home.asof, spec.half_life_days, home.season_start, spec.season_penalty).win_pct_decayed
    shares = [(t, w) for t, w in ((home.team, h2h.win_pct_decayed), (away.team, theirs)) if w is not None and w - 0.5 >= 0.12]
    if h2h.usable and shares:
        side, wp = shares[0]
        score = min(70.0, 40 + (wp - 0.5) * 100) * (0.6 + 0.4 * h2h.freshness)
        steps = [f"Head-to-head (decay-weighted, this season counts most): {side} has won {100*wp:.0f}% of {h2h.n} games, effective sample {h2h.effective_n:.1f}, {h2h.freshness_label}.",
                 "Old games were down-weighted; this is a modest signal at best and never enough on its own. L5, L10 and L20 overlap, so agreement between them is not independent evidence."]
        out.append(Signal("matchup", "h2h_edge", spec.key, event.id, "h2h", side, None, min(1.0, (wp - 0.5) * 3), score, tier_for(score),
                          {"win_pct_decayed": wp, "effective_n": h2h.effective_n, "freshness": h2h.freshness}, steps, now, h2h.freshness))
    elif h2h.n:
        info["h2h"]["note"] = "Shown for reference only: too stale or thin to be a signal."
    # starting pitchers (MLB) / starters with logs
    for prof, opp in ((home, away), (away, home)):
        if not prof.starter or not prof.starter_logs:
            continue
        rep = mu.pitcher_vs_opponent(prof.starter, opp.team, prof.starter_logs, prof.asof, max(spec.half_life_days, 45), prof.season_start, spec.season_penalty)
        info[f"starter_{'home' if prof is home else 'away'}"] = {"summary": rep.summary(), **{k: v for k, v in rep.__dict__.items() if k != "notes"}, "notes": rep.notes}
        won = rep.team_win_pct_in_starts
        if rep.form == "HOT" and won is not None and won >= 0.55:
            score = 58.0
            steps = [f"{prof.starter} is HOT: ERA {rep.era_l5:.2f} over his last 5 starts (season {rep.era_season:.2f}); {prof.team} win {100*won:.0f}% of his starts."]
            out.append(Signal("matchup", "pitcher_form", spec.key, event.id, "h2h", prof.team, None, 0.6, score, tier_for(score), {"era_l5": rep.era_l5, "team_win_pct": rep.team_win_pct_in_starts}, steps, now, 0.9))
            out.append(Signal("matchup", "pitcher_form_total", spec.key, event.id, "totals", "Under", None, 0.4, 45.0, "WEAK", {"era_l5": rep.era_l5}, [f"{prof.starter} in hot form leans the total under."], now, 0.9))
        elif rep.form == "COLD":
            score = 52.0
            steps = [f"{prof.starter} is COLD: ERA {rep.era_l5:.2f} over his last 5 starts (season {rep.era_season:.2f}), which favours {opp.team} and the Over."]
            out.append(Signal("matchup", "pitcher_cold", spec.key, event.id, "h2h", opp.team, None, 0.5, score, tier_for(score), {"era_l5": rep.era_l5}, steps, now, 0.9))
            out.append(Signal("matchup", "pitcher_cold_total", spec.key, event.id, "totals", "Over", None, 0.4, 45.0, "WEAK", {"era_l5": rep.era_l5}, [f"{prof.starter} in cold form leans the total over."], now, 0.9))
        if rep.usable_vs_opp and rep.era_vs_opp_decayed is not None:
            won_vs = rep.team_win_pct_vs_opp_decayed
            if rep.era_vs_opp_decayed <= 3.0 and won_vs is not None and won_vs >= 0.6:
                score = 55.0 * (0.6 + 0.4 * rep.freshness_vs_opp)
                steps = [f"{prof.starter} vs {opp.team}: {rep.starts_vs_opp} starts, decay-weighted ERA {rep.era_vs_opp_decayed:.2f}, team won {100*won_vs:.0f}% ({rep.freshness_label}).",
                         "This is your 'pitcher vs opponent' step, with old starts down-weighted so it can't fool you."]
                out.append(Signal("matchup", "pitcher_vs_opp", spec.key, event.id, "h2h", prof.team, None, 0.55, score, tier_for(score), {"era_vs_opp": rep.era_vs_opp_decayed, "starts": rep.starts_vs_opp, "freshness": rep.freshness_vs_opp}, steps, now, rep.freshness_vs_opp))
            elif rep.era_vs_opp_decayed >= 5.5:
                score = 48.0 * (0.6 + 0.4 * rep.freshness_vs_opp)
                steps = [f"{prof.starter} has struggled vs {opp.team}: decay-weighted ERA {rep.era_vs_opp_decayed:.2f} over {rep.starts_vs_opp} starts ({rep.freshness_label})."]
                out.append(Signal("matchup", "pitcher_vs_opp", spec.key, event.id, "h2h", opp.team, None, 0.45, score, tier_for(score), {"era_vs_opp": rep.era_vs_opp_decayed, "starts": rep.starts_vs_opp}, steps, now, rep.freshness_vs_opp))
    return out, info


# ---------------------------------------------------------------------------- model family

def evaluate_model(spec: SportSpec, event: Event, home: TeamProfile, away: TeamProfile, fair: Dict[str, Dict[str, float]],
                   lines: Dict[str, Optional[float]], now: datetime, min_confidence: float = 0.5) -> Tuple[List[Signal], Optional[ModelOutput]]:
    """fair: {market: {side: pinnacle_fair}}; lines: {'spread_home': x, 'total_line': y}.

    Every side gets its OWN leg of the model's win/loss/push triple (Under is never 1 - Over; the away spread is never
    the home spread). A model with missing required inputs (confidence below `min_confidence`) is still reported for
    research, but it emits no signal and is flagged `watch_data`."""
    ctx: Dict[str, Any] = {k: v for k, v in lines.items() if v is not None}
    try:
        mo = spec.model(home.model_inputs(), away.model_inputs(), ctx)
    except Exception as e:  # a model must never crash a scan
        return [], None
    out: List[Signal] = []
    if mo.confidence < min_confidence or mo.missing_inputs:
        mo.notes.append(f"Model inputs incomplete ({', '.join(mo.missing_inputs) or 'low confidence'}): reported for research, no model signal.")
        return out, mo
    spread_home = lines.get("spread_home")
    total_line = lines.get("total_line")
    checks: List[Tuple[str, str, float, Optional[float]]] = []
    h2h = fair.get("h2h", {})
    if home.team in h2h:
        checks.append(("h2h", home.team, mo.home_prob, None))
    if away.team in h2h:
        checks.append(("h2h", away.team, mo.away_prob, None))
    if spec.three_way and "Draw" in h2h:
        checks.append(("h2h", "Draw", mo.draw_prob, None))
    # Spread and total legs are compared on the SAME definition as the sportsbook reference: P(win | decided). The
    # devigged two-way price is conditional on the bet being decided (a push refunds), so the model's unconditional
    # P(win) would be too low on every integer line by exactly the push mass. The full triple stays in the evidence.
    sp = fair.get("spreads", {})
    if mo.cover_triple is not None and spread_home is not None:
        ct = mo.cover_triple
        if home.team in sp and ct.win_given_decided is not None:
            checks.append(("spreads", home.team, ct.win_given_decided, spread_home))
        if away.team in sp and ct.win_given_decided is not None:
            checks.append(("spreads", away.team, 1.0 - ct.win_given_decided, -spread_home))     # the away side's OWN signed line
    to = fair.get("totals", {})
    if mo.over_triple is not None and total_line is not None:
        ot = mo.over_triple
        if "Over" in to and ot.win_given_decided is not None:
            checks.append(("totals", "Over", ot.win_given_decided, total_line))
        if "Under" in to and ot.win_given_decided is not None:
            checks.append(("totals", "Under", 1.0 - ot.win_given_decided, total_line))         # explicit under leg (push excluded)
    for market, side, p_model, point in checks:
        p_fair = fair[market][side]
        diff = p_model - p_fair
        if diff >= 0.03:
            score = min(80.0, 35 + (diff / 0.10) * 45) * (0.5 + 0.5 * mo.confidence)
            steps = [f"Iridium's {spec.name} baseline model makes {side} {100*p_model:.1f}% vs Pinnacle's fair {100*p_fair:.1f}% ({100*diff:+.1f} pts). The model is experimental and not validated against results yet.",
                     "Model inputs: " + ", ".join(f"{k}={v:.2f}" for k, v in list(mo.inputs_used.items())[:6]) + (f". Confidence {mo.confidence:.0%}." if mo.confidence < 1 else ".")]
            steps += mo.notes[:3]
            triple = (mo.cover_triple if market == "spreads" else (mo.over_triple if market == "totals" else None))
            out.append(Signal("model", "model_edge", spec.key, event.id, market, side, point,
                              min(1.0, diff / 0.10), score, tier_for(score), {"model_prob": p_model, "definition": "P(win | decided)" if market != "h2h" else "P(win)", "fair": p_fair, "diff": diff, "confidence": mo.confidence,
                                                                             "expected_total": mo.expected_total, "expected_margin": mo.expected_margin, "status": mo.status, "triple": (triple.as_dict() if triple else None)}, steps, now))
    return out, mo


# ---------------------------------------------------------------------------- situational family

def evaluate_situational(spec: SportSpec, event: Event, home: TeamProfile, away: TeamProfile, now: datetime) -> List[Signal]:
    out: List[Signal] = []

    def sig(side: str, type_: str, score: float, text: str, market: str = "h2h"):
        out.append(Signal("situational", type_, spec.key, event.id, market, side, None, min(1.0, score / 60), score, tier_for(score), {}, [text], now, 1.0))

    hc, ac = home.context, away.context
    hr, ar = hc.get("rest_days"), ac.get("rest_days")
    if hr is not None and ar is not None and spec.key in ("nba", "wnba", "nhl", "ncaamb"):
        if hr - ar >= 2:
            sig(home.team, "rest_edge", 45, f"{home.team} has {hr:.0f} days of rest vs {ar:.0f} for {away.team}.")
        elif ar - hr >= 2:
            sig(away.team, "rest_edge", 45, f"{away.team} has {ar:.0f} days of rest vs {hr:.0f} for {home.team}.")
    for prof, opp in ((home, away), (away, home)):
        c = prof.context
        if c.get("b2b", 0) >= 1 and spec.key in ("nba", "wnba", "nhl"):
            sig(opp.team, "back_to_back", 50, f"{prof.team} is on the second night of a back-to-back, historically worth about 1.5-2 points to the opponent.")
        if c.get("three_in_four", 0) >= 1 and spec.key in ("nba", "wnba", "nhl"):
            sig(opp.team, "schedule_fatigue", 42, f"{prof.team} is playing its 3rd game in 4 nights.")
        if c.get("travel_tz_change", 0) >= 2:
            sig(opp.team, "travel", 40, f"{prof.team} crossed {c['travel_tz_change']:.0f} time zones to get here.")
        if spec.key in ("nfl", "ncaaf"):
            if c.get("short_week", 0) >= 1:
                sig(opp.team, "short_week", 42, f"{prof.team} is on a short week.")
            if c.get("off_bye", 0) >= 1:
                sig(prof.team, "off_bye", 42, f"{prof.team} is coming off a bye (extra prep and rest).")
            if c.get("qb_is_backup", 0) >= 1:
                sig(opp.team, "backup_qb", 60, f"{prof.team} is starting a backup quarterback.")
        if spec.key == "mlb" and c.get("bullpen_ip_l3", 0) >= 12:
            sig(opp.team, "bullpen_fatigue", 45, f"{prof.team}'s bullpen has thrown {c['bullpen_ip_l3']:.0f} innings in the last 3 days: tired arms.")
            sig("Over", "bullpen_fatigue_total", 42, f"{prof.team}'s tired bullpen leans the total over.", "totals")
        if spec.key == "soccer" and c.get("fixture_congestion", 0) >= 4:
            sig(opp.team, "congestion", 42, f"{prof.team} has played {c['fixture_congestion']:.0f} matches in 14 days.")
        if c.get("key_players_out", 0) >= 1:
            sig(opp.team, "key_absence", 50 + 5 * min(3, c["key_players_out"]), f"{prof.team} is missing {c['key_players_out']:.0f} key player(s).")
    return out
