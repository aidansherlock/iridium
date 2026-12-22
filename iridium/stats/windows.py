"""
The Stat Tracker: Outlier-style windows for teams, players and pitchers.

  Team     L5 / L10 / L20 / L50 / season / head-to-head records: straight up,
           against the spread (when a closing spread is known) and over/under
           with per-game bars for points, points allowed, margin and total.
  Player   for any stat (hits, total bases, points, rebounds, passing yards ...):
           hit rate over a line in each window, average, median, streak, and the
           per-game bars you see on a prop page. The line comes from the live
           prop market when one was fetched, otherwise from the player's median.
  Pitcher  rotation pattern (typical rest days, next expected start), home/away
           and day/night splits, ERA now vs season, strikeouts per start against
           a K line, and the decay-weighted history against today's opponent.

Everything reports its window size honestly: "3 of 4" is shown as 3 of 4,
not "75% hit rate" in big type: and the head-to-head window carries the same
Freshness Index the matchup engine uses.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import decay
from ..data import names as nm
from .matchup import MIN_SEASON_STARTS, PastGame, StarterLog, game_key, head_to_head, pitcher_vs_opponent
from .profile import PlayerGame, PlayerInfo, TeamProfile

# ----------------------------------------------------------------------------- stat chips per sport / role
STAT_CHIPS: Dict[str, Dict[str, List[Tuple[str, str]]]] = {
    "mlb": {
        "batter": [("H", "Hits"), ("TB", "Total bases"), ("HR", "Home runs"), ("RBI", "RBIs"), ("R", "Runs"), ("HRR", "Hits + runs + RBIs"),
                   ("1B", "Singles"), ("2B", "Doubles"), ("BB", "Walks"), ("SO", "Strikeouts"), ("SB", "Stolen bases")],
        "pitcher": [("K", "Strikeouts"), ("OUTS", "Outs recorded"), ("HA", "Hits allowed"), ("ER", "Earned runs"), ("BBA", "Walks allowed"), ("PC", "Pitch count")],
    },
    "nba": {"player": [("PTS", "Points"), ("REB", "Rebounds"), ("AST", "Assists"), ("3PM", "Threes made"), ("PRA", "Pts + reb + ast"), ("PR", "Pts + reb"),
                       ("PA", "Pts + ast"), ("RA", "Reb + ast"), ("STL", "Steals"), ("BLK", "Blocks"), ("TO", "Turnovers"), ("MIN", "Minutes")]},
    "nfl": {
        "passer": [("PASS_YDS", "Passing yards"), ("PASS_TD", "Passing TDs"), ("CMP", "Completions"), ("ATT", "Pass attempts"), ("INT", "Interceptions"), ("RUSH_YDS", "Rushing yards")],
        "rusher": [("RUSH_YDS", "Rushing yards"), ("RUSH_ATT", "Carries"), ("REC", "Receptions"), ("REC_YDS", "Receiving yards"), ("RUSH_REC_YDS", "Rush + rec yards"), ("TD", "Touchdowns"),
                   ("RUSH_TD", "Rushing TDs")],
        "receiver": [("REC", "Receptions"), ("REC_YDS", "Receiving yards"), ("TGT", "Targets"), ("TD", "Touchdowns"), ("RUSH_REC_YDS", "Rush + rec yards"), ("REC_TD", "Receiving TDs")],
    },
    "nhl": {
        "skater": [("PTS", "Points"), ("G", "Goals"), ("A", "Assists"), ("SOG", "Shots on goal"), ("BLK", "Blocked shots"), ("PPP", "Power-play points"), ("TOI", "Ice time (min)")],
        "goalie": [("SAVES", "Saves"), ("GA", "Goals against"), ("SA", "Shots against")],
    },
    "soccer": {"player": [("G", "Goals"), ("A", "Assists"), ("SHOTS", "Shots"), ("SOT", "Shots on target"), ("KP", "Key passes")], "keeper": [("SAVES", "Saves"), ("GA", "Goals against")]},
    "tennis": {"player": [("ACES", "Aces"), ("DF", "Double faults"), ("GW", "Games won"), ("TG", "Total games in match"), ("FSP", "1st-serve % (x100)"), ("BPC", "Break points converted")]},
}
STAT_CHIPS["wnba"] = STAT_CHIPS["nba"]
STAT_CHIPS["ncaamb"] = STAT_CHIPS["nba"]
STAT_CHIPS["ncaaf"] = STAT_CHIPS["nfl"]

# The Odds API player-prop market key -> our stat key. Fetched per event (opt-in: it costs credits).
PROP_MARKETS: Dict[str, Dict[str, str]] = {
    "mlb": {"batter_hits": "H", "batter_total_bases": "TB", "batter_home_runs": "HR", "batter_rbis": "RBI", "batter_runs_scored": "R",
            "batter_hits_runs_rbis": "HRR", "batter_singles": "1B", "batter_doubles": "2B", "batter_walks": "BB", "batter_strikeouts": "SO",
            "batter_stolen_bases": "SB", "pitcher_strikeouts": "K", "pitcher_outs": "OUTS", "pitcher_hits_allowed": "HA", "pitcher_earned_runs": "ER", "pitcher_walks": "BBA"},
    "nba": {"player_points": "PTS", "player_rebounds": "REB", "player_assists": "AST", "player_threes": "3PM", "player_points_rebounds_assists": "PRA",
            "player_points_rebounds": "PR", "player_points_assists": "PA", "player_rebounds_assists": "RA", "player_steals": "STL", "player_blocks": "BLK", "player_turnovers": "TO"},
    "nfl": {"player_pass_yds": "PASS_YDS", "player_pass_tds": "PASS_TD", "player_pass_completions": "CMP", "player_pass_attempts": "ATT", "player_pass_interceptions": "INT",
            "player_rush_yds": "RUSH_YDS", "player_rush_attempts": "RUSH_ATT", "player_receptions": "REC", "player_reception_yds": "REC_YDS", "player_rush_reception_yds": "RUSH_REC_YDS"},
    "nhl": {"player_points": "PTS", "player_assists": "A", "player_goals": "G", "player_shots_on_goal": "SOG", "player_blocked_shots": "BLK", "player_power_play_points": "PPP", "player_total_saves": "SAVES"},
    "soccer": {"player_shots_on_target": "SOT", "player_shots": "SHOTS", "player_assists": "A"},
    "tennis": {},
}
# Yes/No, scorer and defensive markets (Phase 4). A Yes on a counting stat means "at least one" (markets/propositions.py).
PROP_MARKETS["nfl"].update({
    "player_anytime_td": "TD", "player_tds_over": "TD", "player_1st_td": "FIRST_TD", "player_last_td": "LAST_TD", "player_rush_tds": "RUSH_TD", "player_reception_tds": "REC_TD",
    "player_pass_longest_completion": "PASS_LONG", "player_reception_longest": "REC_LONG", "player_rush_longest": "RUSH_LONG", "player_field_goals": "FG",
    "player_kicking_points": "KICK_PTS", "player_sacks": "SACKS", "player_solo_tackles": "SOLO_TKL", "player_tackles_assists": "TKL_AST", "player_defensive_interceptions": "DEF_INT"})
PROP_MARKETS["nba"].update({
    "player_double_double": "DD", "player_triple_double": "TD3", "player_first_basket": "FIRST_BASKET", "player_first_team_basket": "FIRST_TEAM_BASKET",
    "player_blocks_steals": "STOCKS", "player_frees_made": "FTM", "player_field_goals": "FGM", "player_points_q1": "PTS", "player_rebounds_q1": "REB", "player_assists_q1": "AST"})
PROP_MARKETS["nhl"].update({"player_goal_scorer_anytime": "G", "player_goal_scorer_first": "FIRST_GOAL", "player_goal_scorer_last": "LAST_GOAL"})
PROP_MARKETS["mlb"].update({"batter_first_home_run": "FIRST_HR", "batter_triples": "3B", "pitcher_record_a_win": "WIN"})
PROP_MARKETS["soccer"].update({"player_goal_scorer_anytime": "G", "player_first_goal_scorer": "FIRST_GOAL", "player_last_goal_scorer": "LAST_GOAL",
                               "player_to_receive_card": "CARD", "player_to_receive_red_card": "RED_CARD"})
# markets with one winner across the whole field (plus "no scorer"): vig is removed across the field, not per player
FIELD_STATS = {"FIRST_TD", "LAST_TD", "FIRST_GOAL", "LAST_GOAL", "FIRST_BASKET", "FIRST_TEAM_BASKET", "FIRST_HR"}
# Yes/No markets on something that happens or not: no alternate ladder exists for them
_NO_LADDER = FIELD_STATS | {"DD", "TD3", "WIN", "CARD", "RED_CARD"}
for _sport, _map in PROP_MARKETS.items():
    for _key, _stat in list(_map.items()):
        if _stat not in _NO_LADDER and _key not in ("player_anytime_td", "player_goal_scorer_anytime") and not _key.endswith(("_alternate", "_q1")):
            _map.setdefault(_key + "_alternate", _stat)          # an alternate ladder is the same stat at other lines; every rung is kept
PROP_MARKETS["wnba"] = PROP_MARKETS["nba"]
PROP_MARKETS["ncaamb"] = PROP_MARKETS["nba"]
PROP_MARKETS["ncaaf"] = PROP_MARKETS["nfl"]
# labels for stat codes that come from prop markets and have no game-log chip
PROP_STAT_LABELS: Dict[str, str] = {
    "TD": "Touchdowns", "FIRST_TD": "First touchdown", "LAST_TD": "Last touchdown", "RUSH_TD": "Rushing TDs", "REC_TD": "Receiving TDs", "PASS_LONG": "Longest completion",
    "REC_LONG": "Longest reception", "RUSH_LONG": "Longest rush", "FG": "Field goals made", "KICK_PTS": "Kicking points", "SACKS": "Sacks", "SOLO_TKL": "Solo tackles",
    "TKL_AST": "Tackles + assists", "DEF_INT": "Interceptions (defence)", "DD": "Double-double", "TD3": "Triple-double", "FIRST_BASKET": "First basket",
    "FIRST_TEAM_BASKET": "First basket for his team", "STOCKS": "Blocks + steals", "FTM": "Free throws made", "FGM": "Field goals made", "G": "Goals", "FIRST_GOAL": "First goal",
    "LAST_GOAL": "Last goal", "FIRST_HR": "First home run", "3B": "Triples", "WIN": "Pitcher records the win", "CARD": "To receive a card", "RED_CARD": "To receive a red card"}

# What a one-click "fetch props" pulls by default (kept short: each market costs a credit per region).
DEFAULT_PROP_MARKETS: Dict[str, List[str]] = {
    "mlb": ["batter_hits", "batter_total_bases", "batter_home_runs", "batter_hits_runs_rbis", "pitcher_strikeouts"],
    "nba": ["player_points", "player_rebounds", "player_assists", "player_threes", "player_points_rebounds_assists"],
    "wnba": ["player_points", "player_rebounds", "player_assists", "player_threes", "player_points_rebounds_assists"],
    "ncaamb": ["player_points", "player_rebounds", "player_assists", "player_threes"],
    "nfl": ["player_pass_yds", "player_rush_yds", "player_reception_yds", "player_receptions", "player_pass_tds"],
    "ncaaf": ["player_pass_yds", "player_rush_yds", "player_reception_yds", "player_receptions"],
    "nhl": ["player_points", "player_shots_on_goal", "player_assists", "player_goals"],
    "soccer": ["player_shots_on_target", "player_shots"],
    "tennis": [],
}

# What an automated prop sweep asks for per game (engine/propcredits.py): cost = markets x PROP_REGIONS per game.
# Override per sport with PROP_SWEEP_MARKETS_<SPORT>. Nothing is swept unless PROP_DAILY_CREDITS is set.
PROP_SWEEP_MARKETS: Dict[str, List[str]] = {
    "nfl": ["player_anytime_td", "player_pass_yds", "player_rush_yds", "player_reception_yds", "player_receptions", "player_pass_tds", "player_1st_td", "player_tds_over",
            "player_rush_attempts", "player_pass_completions"],
    "ncaaf": ["player_anytime_td", "player_pass_yds", "player_rush_yds", "player_reception_yds", "player_receptions", "player_pass_tds"],
    "nba": ["player_points", "player_rebounds", "player_assists", "player_threes", "player_points_rebounds_assists", "player_steals", "player_blocks", "player_double_double"],
    "wnba": ["player_points", "player_rebounds", "player_assists", "player_threes", "player_points_rebounds_assists"],
    "ncaamb": ["player_points", "player_rebounds", "player_assists", "player_threes"],
    "nhl": ["player_goal_scorer_anytime", "player_points", "player_assists", "player_shots_on_goal", "player_total_saves", "player_goals"],
    "mlb": ["batter_hits", "batter_total_bases", "batter_home_runs", "pitcher_strikeouts", "batter_hits_runs_rbis", "batter_rbis"],
    "soccer": ["player_goal_scorer_anytime", "player_shots_on_target", "player_shots"],
    "tennis": [],
}

SPANNING_SEASONS = {"nba", "nhl", "ncaamb", "soccer"}      # 2025-26 style labels
COUNT_STATS = {"H", "TB", "HR", "RBI", "R", "HRR", "1B", "2B", "BB", "SO", "SB", "K", "OUTS", "HA", "ER", "BBA", "PTS", "REB", "AST", "3PM", "PRA", "PR", "PA", "RA",
               "STL", "BLK", "TO", "PASS_TD", "CMP", "ATT", "INT", "RUSH_ATT", "REC", "TD", "TGT", "G", "A", "SOG", "PPP", "SAVES", "GA", "SA", "SHOTS", "SOT", "KP",
               "ACES", "DF", "GW", "TG", "BPC", "RUSH_TD", "REC_TD", "FG", "KICK_PTS", "SACKS", "SOLO_TKL", "TKL_AST", "DEF_INT", "STOCKS", "FTM", "FGM", "3B"}


def season_label(season_start: date, sport: str) -> str:
    y = season_start.year
    return f"{y}-{(y + 1) % 100:02d}" if sport in SPANNING_SEASONS else str(y)


def chips_for(sport: str, role: str) -> List[Tuple[str, str]]:
    table = STAT_CHIPS.get(sport, {})
    if role in table:
        return table[role]
    return next(iter(table.values()), []) if table else []


def stat_label(sport: str, key: str) -> str:
    for role_chips in STAT_CHIPS.get(sport, {}).values():
        for k, label in role_chips:
            if k == key:
                return label
    return PROP_STAT_LABELS.get(key, key)


# ----------------------------------------------------------------------------- small helpers
def _median(xs: Sequence[float]) -> Optional[float]:
    return float(statistics.median(xs)) if xs else None


def _mean(xs: Sequence[float]) -> Optional[float]:
    return (sum(xs) / len(xs)) if xs else None


def _same(a: Optional[str], b: Optional[str]) -> bool:
    """Two names for ONE team: equal, case, punctuation and accents aside. The rule the signals use (matchup.head_to_head);
    the data sources write this game's opponent under its own name for it. Shared words are not enough: "Kansas" is not
    "Kansas State Wildcats" and "New York" is not a team."""
    if not a or not b:
        return False
    ka = nm._key(a)
    return a == b or (bool(ka) and ka == nm._key(b))


def default_line(values: Sequence[float], stat: str) -> Optional[float]:
    """A sensible line when no prop market is loaded: the median of the last 20, put on a half so there are no pushes."""
    vals = list(values[-20:])
    if not vals:
        return None
    med = _median(vals) or 0.0
    return math.floor(med) + 0.5


def _hit(v: float, line: float) -> Optional[bool]:
    if v > line:
        return True
    if v < line:
        return False
    return None       # push


def _wilson(k: int, n: int, z: float = 1.96) -> Optional[Dict[str, float]]:
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return {"lo": round(max(0.0, centre - half), 3), "hi": round(min(1.0, centre + half), 3)}


def _window_summary(key: str, label: str, games: Sequence[Tuple[Any, float]], line: Optional[float]) -> Dict[str, Any]:
    """Summary of ONE sample. The same `games` list produces the bars, so count, hit rate, dates and bars always agree."""
    vals = [v for _, v in games]
    n = len(vals)
    hits = pushes = 0
    if line is not None:
        for v in vals:
            h = _hit(v, line)
            if h is True:
                hits += 1
            elif h is None:
                pushes += 1
    dec = n - pushes
    dates = [g.when for g, _ in games if g is not None]
    return {"key": key, "label": label, "n": n, "hits": hits, "pushes": pushes, "misses": (dec - hits) if line is not None else None,
            "pct": (hits / dec) if (line is not None and dec > 0) else None, "interval": _wilson(hits, dec) if (line is not None and dec > 0) else None,
            "avg": _mean(vals), "median": _median(vals), "date_from": (min(dates).isoformat() if dates else None), "date_to": (max(dates).isoformat() if dates else None),
            "small_sample": dec < 10}


def _streak(values: Sequence[float], line: Optional[float]) -> int:
    """+n = last n games over the line in a row, -n = under. Pushes stop the count."""
    if line is None:
        return 0
    s = 0
    for v in reversed(values):
        h = _hit(v, line)
        if h is None:
            break
        sgn = 1 if h else -1
        if s == 0 or (s > 0) == (sgn > 0):
            s += sgn
        else:
            break
    return s


WINDOW_KEYS = ("H2H", "L5", "L10", "L20", "L50", "season", "last_season", "home", "away")


def select_window(pairs: Sequence[Tuple[PlayerGame, float]], key: str, opponent: Optional[str], season_start: date) -> List[Tuple[PlayerGame, float]]:
    """THE filter: one function decides which games belong to a window. Summaries, bars, tables and exports all use it."""
    prev_start = date(season_start.year - 1, season_start.month, season_start.day)
    if key == "H2H":
        return [p for p in pairs if opponent and _same(p[0].opponent, opponent)]
    if key in ("L5", "L10", "L20", "L50"):
        return list(pairs[-int(key[1:]):])
    if key == "season":
        return [p for p in pairs if p[0].when >= season_start]
    if key == "last_season":
        return [p for p in pairs if prev_start <= p[0].when < season_start]
    if key == "home":
        return [p for p in pairs if p[0].home is True]
    if key == "away":
        return [p for p in pairs if p[0].home is False]
    return list(pairs)


def _bar(g: PlayerGame, v: float, line: Optional[float]) -> Dict[str, Any]:
    h = _hit(v, line) if line is not None else None
    return {"date": g.when.isoformat(), "opponent": g.opponent, "home": g.home, "value": v, "line": line,
            "hit": h, "push": (h is None and line is not None), "meta": g.meta}


# ----------------------------------------------------------------------------- player windows
def player_windows(logs: Sequence[PlayerGame], stat: str, line: Optional[float], opponent: Optional[str], asof: date, season_start: date,
                   sport: str, window: str = "L10", page_size: int = 50) -> Dict[str, Any]:
    """Every window summary plus the bars for the SELECTED window (same rows as its summary). Games where the stat is
    missing are excluded (never counted as zero) and reported in `excluded_missing`."""
    all_logs = sorted(logs, key=lambda g: g.when)
    logs = [g for g in all_logs if stat in g.stats and g.stats[stat] is not None]
    excluded_missing = len(all_logs) - len(logs)
    excluded = [{"date": g.when.isoformat(), "opponent": g.opponent, "home": g.home,
                 "reason": (g.meta or {}).get("excluded_reason") or f"no {stat} value in the log", "log_id": (g.meta or {}).get("log_id")}
                for g in all_logs if not (stat in g.stats and g.stats[stat] is not None)]
    pairs = [(g, float(g.stats[stat])) for g in logs]
    values = [v for _, v in pairs]
    if line is None:
        line = default_line(values, stat)
    prev_start = date(season_start.year - 1, season_start.month, season_start.day)
    labels = {"H2H": "H2H", "L5": "L5", "L10": "L10", "L20": "L20", "L50": "L50", "season": season_label(season_start, sport),
              "last_season": season_label(prev_start, sport), "home": "Home", "away": "Away"}
    samples = {k: select_window(pairs, k, opponent, season_start) for k in WINDOW_KEYS}
    windows = [_window_summary(k, labels[k], samples[k], line) for k in ("H2H", "L5", "L10", "L20", "L50", "season", "last_season")]
    splits = {"home": _window_summary("home", "Home", samples["home"], line), "away": _window_summary("away", "Away", samples["away"], line)}
    if samples["H2H"]:
        fr = decay.freshness([p[0].when for p in samples["H2H"]], asof, 30.0, season_start, 0.35)
        windows[0]["freshness"] = fr.label
        windows[0]["freshness_index"] = round(fr.index, 2)
    if window not in samples:
        window = "L10"
    sel = samples[window]
    bars_all = [_bar(g, v, line) for g, v in sel]
    bars = bars_all[-page_size:]
    return {"stat": stat, "line": line, "windows": windows, "splits": splits, "window": window, "bars": bars,
            "bars_total": len(bars_all), "bars_shown": len(bars), "n": len(pairs), "excluded_missing": excluded_missing, "excluded": excluded,
            "average": _mean(values[-20:]), "median": _median(values[-20:]), "streak": _streak(values, line),
            "sample": {"n": len(sel), "date_from": windows_by_key(windows, splits).get(window, {}).get("date_from"), "date_to": windows_by_key(windows, splits).get(window, {}).get("date_to")}}


def windows_by_key(windows: List[Dict[str, Any]], splits: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out = {w["key"]: w for w in windows}
    out.update(splits)
    return out


def player_report(prof: TeamProfile, opp: Optional[TeamProfile], player: str, stat: Optional[str] = None, line: Optional[float] = None,
                  props: Optional[Dict[str, Any]] = None, window: str = "L10") -> Optional[Dict[str, Any]]:
    """Everything the player page shows: chips, windows, bars, and the prop price BOUND to the exact line.
    If the chosen line has no quote (main or alternate), the price is None with `price_status` explaining why."""
    name = _find_player(prof, player)
    if name is None:
        return None
    logs = prof.player_logs.get(name, [])
    info = prof.player_info.get(name) or PlayerInfo(name)
    chips = chips_for(prof.sport, info.role)
    available = [k for k, _ in chips if any(k in g.stats for g in logs)]
    if not available:
        available = sorted({k for g in logs for k in g.stats})
    if stat is None or stat not in available:
        stat = available[0] if available else None
    if stat is None:
        return None
    prop = _prop_for(props, name, stat) if props else None
    line_source = "user"
    if line is None and prop and prop.get("line") is not None:
        line, line_source = float(prop["line"]), "market"
    elif line is None:
        line_source = "median"
    win = player_windows(logs, stat, line, opp.team if opp else None, prof.asof, prof.season_start, prof.sport, window)
    price = bind_prop_price(prop, win["line"])
    notes = _player_notes(win, name, stat, prof.sport, opp.team if opp else None, price)
    return {
        "player": name, "team": prof.team, "opponent": opp.team if opp else None, "sport": prof.sport, "position": info.position, "role": info.role,
        "hand": (info.meta or {}).get("bats") or (info.meta or {}).get("throws"),
        "source": prof.source, "stats": [{"key": k, "label": lbl, "available": k in available} for k, lbl in chips], "line_source": line_source,
        "prop": prop, "price": price, "notes": notes, "supporting": supporting_stats(logs, available, chips, prof, props, name), **win,
    }


def bind_prop_price(prop: Optional[Dict[str, Any]], line: Optional[float]) -> Dict[str, Any]:
    """Prices are only valid at the exact line they were quoted at. Main line -> main prices; an alternate line ->
    that alternate's prices; anything else -> no price, with a reason (never a made-up -115).
    No current market line (IRI-23): returns no_market when the viewed line is unset; a hand-picked line still lists
    quotes at that exact line with their status, never as Best Price."""
    if not prop:
        return {"status": "no_market", "line": line, "best_over": None, "best_under": None, "market_line": None}
    market_line = prop.get("line")
    line_note = prop.get("line_note")
    if market_line is None:
        if line is None:
            return {"status": "no_market", "line": line, "best_over": None, "best_under": None, "market_line": None,
                    "line_note": line_note, "best_note": prop.get("best_note") or {}}
        for a in prop.get("alts") or []:
            if a.get("line") is not None and abs(float(a["line"]) - float(line)) < 1e-9:
                over = _at_line(a.get("over") or ([a["best_over"]] if a.get("best_over") else []), line)
                under = _at_line(a.get("under") or ([a["best_under"]] if a.get("best_under") else []), line)
                return {"status": "quoted_alt", "line": line, "best_over": None, "best_under": None, "market_line": None,
                        "books": len({q.get("book") for q in over + under}), "over": over, "under": under,
                        "best_note": prop.get("best_note") or {}, "best_skipped": [], "line_note": line_note}
        over = _at_line(prop.get("over"), line)
        under = _at_line(prop.get("under"), line)
        if over or under:
            return {"status": "quoted_alt", "line": line, "best_over": None, "best_under": None, "market_line": None,
                    "books": len({q.get("book") for q in over + under}), "over": over, "under": under,
                    "best_note": prop.get("best_note") or {}, "best_skipped": [], "line_note": line_note}
        return {"status": "no_quote_at_line", "line": line, "best_over": None, "best_under": None, "market_line": None,
                "line_note": line_note, "best_note": prop.get("best_note") or {},
                "reason": f"No book quotes {line:g}. There is no current market line."}
    if line is None:
        return {"status": "no_market", "line": line, "best_over": None, "best_under": None, "market_line": market_line}
    if abs(float(line) - float(market_line)) < 1e-9:
        return {"status": "quoted", "line": line, "best_over": _best_at(prop.get("best_over"), line), "best_under": _best_at(prop.get("best_under"), line), "market_line": market_line, "books": prop.get("books"),
                "over": _at_line(prop.get("over"), line), "under": _at_line(prop.get("under"), line),
                "best_note": prop.get("best_note") or {}, "best_skipped": prop.get("best_skipped") or []}
    for a in prop.get("alts") or []:
        if a.get("line") is not None and abs(float(a["line"]) - float(line)) < 1e-9:
            over = _at_line(a.get("over") or ([a["best_over"]] if a.get("best_over") else []), line)
            under = _at_line(a.get("under") or ([a["best_under"]] if a.get("best_under") else []), line)
            return {"status": "quoted_alt", "line": line, "best_over": _best_at(a.get("best_over"), line), "best_under": _best_at(a.get("best_under"), line), "market_line": market_line,
                    "books": len({q.get("book") for q in over + under}), "over": over, "under": under,
                    "best_note": a.get("best_note") or {}, "best_skipped": a.get("best_skipped") or []}
    return {"status": "no_quote_at_line", "line": line, "best_over": None, "best_under": None, "market_line": market_line,
            "reason": f"No book quotes {line:g}; the market line is {market_line:g}. Prices at a different line do not apply."}


def _best_at(q: Optional[Dict[str, Any]], line: float) -> Optional[Dict[str, Any]]:
    """Exact-line guard on the bound Best Price: a best quoted at another line is dropped, never shown as this line's price."""
    return q if _at_line([q], line) else None


def _at_line(quotes, line: float) -> List[Dict[str, Any]]:
    """Only quotes at exactly `line`, best price first: the per-book comparison for one selection."""
    out = [q for q in (quotes or []) if q and q.get("line") is not None and abs(float(q["line"]) - float(line)) < 1e-9]
    return sorted(out, key=lambda q: -float(q.get("decimal") or 0))


def supporting_stats(logs, available, chips, prof: TeamProfile, props, name) -> List[Dict[str, Any]]:
    """One row per stat the player has: averages by window, median, season high, and the hit rate over the market line
    (or the median line) in the last 10, with the price BOUND to that line: the 'supporting stats' table on a player page."""
    labels = dict(chips)
    logs = sorted(logs, key=lambda g: g.when)
    cur = [g for g in logs if g.when >= prof.season_start]
    out = []
    for k in available:
        vals = [float(g.stats[k]) for g in logs if k in g.stats and g.stats[k] is not None]
        cvals = [float(g.stats[k]) for g in cur if k in g.stats and g.stats[k] is not None]
        if not vals:
            continue
        prop = _prop_for(props, name, k) if props else None
        has_market = bool(prop and prop.get("line") is not None)
        line = float(prop["line"]) if prop and prop.get("line") is not None else default_line(vals, k)
        l10 = vals[-10:]
        dec = [v for v in l10 if line is None or v != line]
        hits = sum(1 for v in dec if line is not None and v > line)
        price = bind_prop_price(prop, line)
        out.append({"key": k, "label": labels.get(k, k), "l5": _mean(vals[-5:]), "l10": _mean(l10), "season": _mean(cvals) if cvals else _mean(vals), "median": _median(l10),
                    "high": max(vals[-25:]), "line": line, "line_source": "market" if has_market else "median", "l10_hits": hits, "l10_n": len(dec),
                    "l10_pct": (hits / len(dec)) if dec else None, "l10_interval": _wilson(hits, len(dec)) if dec else None,
                    "best_over": price.get("best_over"), "best_under": price.get("best_under"), "price_status": price.get("status"), "n": len(vals),
                    "unit": "per game", "definition": f"{labels.get(k, k)} per game from the game log; L5/L10 = last 5/10 games with a value"})
    return out


def _find_player(prof: TeamProfile, player: str) -> Optional[str]:
    if player in prof.player_logs:
        return player
    from ..data.players import match_player
    return match_player(player, prof.player_logs.keys())[0]      # exact, same name and suffix, or the one subset match on this team; never a near spelling


def _prop_for(props: Dict[str, Any], player: str, stat: str) -> Optional[Dict[str, Any]]:
    """props = {market_key: [{player, line, over: [...], under: [...]}]} from the props fetch."""
    from ..data.players import match_player
    rows = [r for rs in (props or {}).values() for r in rs if r.get("stat") == stat and r.get("player")]
    name, _how = match_player(player, [r["player"] for r in rows])     # the game's quoted players are the roster; an ambiguous name binds nothing
    return next((r for r in rows if r["player"] == name), None) if name else None


def _player_notes(win: Dict[str, Any], name: str, stat: str, sport: str, opponent: Optional[str], price: Optional[Dict[str, Any]]) -> List[str]:
    notes: List[str] = []
    wl = {w["key"]: w for w in win["windows"]}
    label = stat_label(sport, stat).lower()
    line = win.get("line")
    l10 = wl.get("L10", {})
    if line is not None and l10.get("n"):
        iv = l10.get("interval")
        notes.append(f"{name} has gone over {line:g} {label} in {l10['hits']} of the last {l10['n']} games logged (average {l10['avg']:.1f})"
                     + (f"; with this sample the true rate could be anywhere from {100*iv['lo']:.0f}% to {100*iv['hi']:.0f}%." if iv else "."))
        notes.append("The line is today's selected line applied to past games, not each game's own betting line. A past hit rate is not tonight's probability.")
    h2h = wl.get("H2H", {})
    if opponent and h2h.get("n"):
        fresh = h2h.get("freshness", "")
        notes.append(f"Against {opponent}: {h2h['hits']} of {h2h['n']} over the line" + (f" ({fresh.lower()} data)" if fresh else "") + ".")
    elif opponent:
        notes.append(f"No games against {opponent} in the log: the H2H window is empty, which is more honest than a made-up one.")
    s = win.get("streak", 0)
    if abs(s) >= 3:
        notes.append(f"Streak: {abs(s)} straight {'overs' if s > 0 else 'unders'}. Streaks end; the average is the better guide.")
    if price and (price.get("best_over") or price.get("best_under") or price.get("best_note")):
        bo, bu, bn = price.get("best_over"), price.get("best_under"), price.get("best_note") or {}
        parts = [f"Best over price at {price.get('line'):g}: {bo['name']} {bo['american']:+d}" if bo else bn.get("over", ""),
                 (f"best under: {bu['name']} {bu['american']:+d}" if bu else bn.get("under", ""))]
        if not bo and not bu:
            parts = [f"No current price at {price.get('line'):g} on either side (no fresh quote), so no Best Price is shown"]
        txt = "; ".join(x.rstrip(".") for x in parts if x)
        if txt:
            notes.append(txt + ".")
    elif price and price.get("status") == "no_quote_at_line":
        notes.append(price.get("reason", "No quote at this line."))
    if win.get("n", 0) < 10:
        notes.append("Fewer than 10 games logged: treat every percentage here as a small sample.")
    if win.get("excluded_missing"):
        notes.append(f"{win['excluded_missing']} game(s) had no value for this stat and were left out (never counted as zero).")
    return notes


# ----------------------------------------------------------------------------- team windows
def _team_games(prof: TeamProfile) -> List[Dict[str, Any]]:
    rows = []
    seen = set()
    for g in sorted(prof.games, key=lambda x: _dt(x.when)):
        key = game_key(g)
        if key in seen or prof.team not in (g.home, g.away):
            continue
        seen.add(key)
        is_home = g.home == prof.team
        pf, pa = (g.home_score, g.away_score) if is_home else (g.away_score, g.home_score)
        opp = g.away if is_home else g.home
        spread = g.spread_home if is_home else (-g.spread_home if g.spread_home is not None else None)
        margin = pf - pa
        covered = None if spread is None else (True if margin + spread > 0 else (False if margin + spread < 0 else None))
        total = pf + pa
        over = None if g.total_line is None else (True if total > g.total_line else (False if total < g.total_line else None))
        rows.append({"date": str(g.when)[:10], "opponent": opp, "home": is_home, "for": pf, "against": pa, "margin": margin, "total": total,
                     "won": (True if margin > 0 else (False if margin < 0 else None)), "spread": spread, "covered": covered, "total_line": g.total_line, "over": over,
                     "starter": (g.home_starter if is_home else g.away_starter)})
    return rows


def _record(rows: Sequence[Dict[str, Any]], key: str, label: str) -> Dict[str, Any]:
    w = sum(1 for r in rows if r["won"] is True)
    l = sum(1 for r in rows if r["won"] is False)
    t = sum(1 for r in rows if r["won"] is None)
    aw = sum(1 for r in rows if r["covered"] is True)
    al = sum(1 for r in rows if r["covered"] is False)
    ap = sum(1 for r in rows if r["spread"] is not None and r["covered"] is None)
    oo = sum(1 for r in rows if r["over"] is True)
    ou = sum(1 for r in rows if r["over"] is False)
    op = sum(1 for r in rows if r["total_line"] is not None and r["over"] is None)
    return {"key": key, "label": label, "n": len(rows), "w": w, "l": l, "t": t, "pct": (w / (w + l)) if (w + l) else None,
            "ats_w": aw, "ats_l": al, "ats_p": ap, "ats_pct": (aw / (aw + al)) if (aw + al) else None,
            "ou_o": oo, "ou_u": ou, "ou_p": op, "over_pct": (oo / (oo + ou)) if (oo + ou) else None,
            "avg_for": _mean([r["for"] for r in rows]), "avg_against": _mean([r["against"] for r in rows]),
            "avg_margin": _mean([r["margin"] for r in rows]), "avg_total": _mean([r["total"] for r in rows])}


def select_team_window(rows: Sequence[Dict[str, Any]], key: str, opponent: Optional[str], season_start: date) -> List[Dict[str, Any]]:
    """THE filter for team game logs (same rule set as the player windows)."""
    prev_start = date(season_start.year - 1, season_start.month, season_start.day)
    if key == "H2H":
        return [r for r in rows if opponent and _same(r["opponent"], opponent)]
    if key in ("L5", "L10", "L20", "L50"):
        return list(rows[-int(key[1:]):])
    if key == "season":
        return [r for r in rows if date.fromisoformat(r["date"]) >= season_start]
    if key == "last_season":
        return [r for r in rows if prev_start <= date.fromisoformat(r["date"]) < season_start]
    if key == "home":
        return [r for r in rows if r["home"]]
    if key == "away":
        return [r for r in rows if not r["home"]]
    return list(rows)


def team_windows(prof: TeamProfile, opponent: Optional[str], window: str = "L25", page_size: int = 50) -> Dict[str, Any]:
    rows = _team_games(prof)
    prev_start = date(prof.season_start.year - 1, prof.season_start.month, prof.season_start.day)
    labels = {"H2H": "H2H", "L5": "L5", "L10": "L10", "L20": "L20", "L50": "L50", "season": season_label(prof.season_start, prof.sport),
              "last_season": season_label(prev_start, prof.sport), "home": "Home", "away": "Away"}
    samples = {k: select_team_window(rows, k, opponent, prof.season_start) for k in labels}
    records = [_record(samples[k], k, labels[k]) for k in ("H2H", "L5", "L10", "L20", "L50", "season", "last_season", "home", "away")]
    for r in records:
        sub = samples[r["key"]]
        r["date_from"] = min(x["date"] for x in sub) if sub else None
        r["date_to"] = max(x["date"] for x in sub) if sub else None
        r["interval"] = _wilson(r["w"], r["w"] + r["l"]) if (r["w"] + r["l"]) else None
    if samples["H2H"]:
        fr = decay.freshness([date.fromisoformat(r["date"]) for r in samples["H2H"]], prof.asof, 30.0, prof.season_start, 0.35)
        records[0]["freshness"] = fr.label
    if window == "L25":
        sel = rows[-25:]
    else:
        sel = samples.get(window, rows[-25:])
    cur = samples["season"]
    season_rec = {"w": sum(1 for r in cur if r["won"] is True), "l": sum(1 for r in cur if r["won"] is False), "t": sum(1 for r in cur if r["won"] is None)}
    return {"records": records, "window": window, "bars": sel[-page_size:], "bars_total": len(sel), "bars_shown": min(len(sel), page_size), "n": len(rows),
            "season_record": season_rec, "record_text": f"{season_rec['w']}-{season_rec['l']}" + (f"-{season_rec['t']}" if season_rec["t"] else ""),
            "has_spreads": any(r["spread"] is not None for r in rows), "has_totals": any(r["total_line"] is not None for r in rows)}


# ----------------------------------------------------------------------------- pitcher patterns
def pitcher_patterns(prof: TeamProfile, opponent: Optional[str], k_line: Optional[float] = None) -> Optional[Dict[str, Any]]:
    logs = sorted(prof.starter_logs, key=lambda l: _dt(l.when))
    if not prof.starter or not logs:
        return None
    cur = [l for l in logs if _to_date(l.when) >= prof.season_start]
    gaps = [(_to_date(b.when) - _to_date(a.when)).days for a, b in zip(logs[:-1], logs[1:]) if 0 < (_to_date(b.when) - _to_date(a.when)).days <= 12]
    typical = Counter(gaps).most_common(1)[0][0] if gaps else None
    last = _to_date(logs[-1].when)
    nxt = (last + timedelta(days=typical)) if typical else None
    rest_now = (prof.asof - last).days

    def split(sub: Sequence[StarterLog], label: str) -> Dict[str, Any]:
        ip = sum(l.innings for l in sub)
        tw = [l for l in sub if l.team_won is not None]
        return {"label": label, "starts": len(sub), "era": (9 * sum(l.earned_runs for l in sub) / ip) if ip else None,
                "k_per_start": _mean([l.strikeouts for l in sub]), "ip_per_start": (ip / len(sub)) if sub else None,
                "team_win_pct": (sum(1 for l in tw if l.team_won) / len(tw)) if tw else None}

    splits = {"home": split([l for l in logs if l.home is True], "Home"), "away": split([l for l in logs if l.home is False], "Away")}
    if any(l.day_night for l in logs):
        splits["day"] = split([l for l in logs if l.day_night == "D"], "Day")
        splits["night"] = split([l for l in logs if l.day_night == "N"], "Night")
    rest_splits = {}
    for a, b in zip(logs[:-1], logs[1:]):
        d = (_to_date(b.when) - _to_date(a.when)).days
        bucket = "4 days" if d <= 4 else ("5 days" if d == 5 else "6+ days")
        rest_splits.setdefault(bucket, []).append(b)
    splits.update({f"rest_{k.split()[0]}": split(v, f"On {k} rest") for k, v in rest_splits.items()})
    ks = [float(l.strikeouts) for l in logs]
    if k_line is None:
        k_line = default_line(ks, "K")
    k_windows = [_window_summary(k, k, [(None, v) for v in ks[-n:]], k_line) for k, n in (("L5", 5), ("L10", 10), ("L20", 20))]
    k_windows.append(_window_summary("season", season_label(prof.season_start, prof.sport), [(None, float(l.strikeouts)) for l in cur], k_line))
    vs = pitcher_vs_opponent(prof.starter, opponent or "", logs, prof.asof, 45, prof.season_start, 0.35) if opponent else None
    bars = [{"date": _to_date(l.when).isoformat(), "opponent": l.opponent, "home": l.home, "ip": l.innings, "er": l.earned_runs, "k": l.strikeouts,
             "hits": l.hits, "walks": l.walks, "pitches": l.pitches, "day_night": l.day_night, "team_won": l.team_won, "decision": l.pitcher_decision,
             "value": float(l.strikeouts), "line": k_line, "hit": _hit(float(l.strikeouts), k_line) if k_line is not None else None} for l in logs[-20:]]
    notes: List[str] = []
    if typical:
        notes.append(f"{prof.starter} usually pitches every {typical} days" + (f"; last start {last.isoformat()}, so today is on {rest_now} days rest." if rest_now >= 0 else "."))
    if "day" in splits and splits["day"]["starts"] >= 3 and splits["night"]["starts"] >= 3 and splits["day"]["era"] is not None and splits["night"]["era"] is not None:
        d, n = splits["day"]["era"], splits["night"]["era"]
        if abs(d - n) >= 1.0:
            notes.append(f"Day/night split is real this year: ERA {d:.2f} in day games vs {n:.2f} at night.")
    if splits["home"]["starts"] >= 3 and splits["away"]["starts"] >= 3 and splits["home"]["era"] is not None and splits["away"]["era"] is not None:
        h, a = splits["home"]["era"], splits["away"]["era"]
        if abs(h - a) >= 1.0:
            notes.append(f"Home/away: ERA {h:.2f} at home vs {a:.2f} on the road.")
    if vs:
        notes.append(vs.summary())
    return {
        "name": prof.starter, "starts": len(logs), "starts_this_season": len(cur), "last_start": last.isoformat(), "typical_rest_days": typical,
        "next_expected": nxt.isoformat() if nxt else None, "rest_now": rest_now, "era_season": _era(cur) if len(cur) >= MIN_SEASON_STARTS else None, "era_l5": _era(cur[-5:]) if len(cur) >= MIN_SEASON_STARTS else None,      # this season's, or not stated
        "k_line": k_line, "k_windows": k_windows, "splits": splits, "vs_opponent": (vs.__dict__ if vs else None), "bars": bars, "notes": notes,
        "avg_pitches": _mean([l.pitches for l in logs[-10:] if l.pitches is not None]) or None,
    }


def _era(logs: Sequence[StarterLog]) -> Optional[float]:
    ip = sum(l.innings for l in logs)
    return (9.0 * sum(l.earned_runs for l in logs) / ip) if ip > 0 else None


# ----------------------------------------------------------------------------- reports
def players_summary(prof: TeamProfile) -> List[Dict[str, Any]]:
    out = []
    for name, logs in prof.player_logs.items():
        info = prof.player_info.get(name) or PlayerInfo(name)
        chips = chips_for(prof.sport, info.role)
        last10 = sorted(logs, key=lambda g: g.when)[-10:]
        avgs = {}
        for k, _ in chips:
            vals = [g.stats[k] for g in last10 if k in g.stats]
            if vals:
                avgs[k] = round(sum(vals) / len(vals), 2)
        out.append({"name": name, "position": info.position, "role": info.role, "order": info.order, "games": len(logs), "l10": avgs,
                    "last": (max(g.when for g in logs).isoformat() if logs else None)})
    out.sort(key=lambda p: ((p["order"] if p["order"] is not None else 99), p["name"]))
    return out


def team_report(prof: TeamProfile, opp: Optional[TeamProfile], window: str = "L25") -> Dict[str, Any]:
    opp_name = opp.team if opp else None
    h2h = None
    if opp_name:
        games = list({game_key(g): g for g in prof.games + (opp.games if opp else [])}.values())
        rep = head_to_head(prof.team, opp_name, games, prof.asof, 30.0, prof.season_start, 0.35)
        h2h = {"summary": rep.summary(), "n": rep.n, "effective_n": rep.effective_n, "freshness": rep.freshness_label, "win_pct_raw": rep.win_pct_raw,
               "win_pct_decayed": rep.win_pct_decayed, "avg_margin": rep.avg_margin_decayed, "usable": rep.usable, "games": rep.games, "notes": rep.notes}
    return {
        "team": prof.team, "opponent": opp_name, "sport": prof.sport, "source": prof.source, "asof": prof.asof.isoformat(), "season": season_label(prof.season_start, prof.sport),
        "stats": prof.stats, "context": prof.context, "windows": team_windows(prof, opp_name, window), "h2h": h2h,
        "logo": __import__("iridium.data.logos", fromlist=["team_logo"]).team_logo(prof.sport, prof.team, prof.logo_url, getattr(prof, "logo_url_dark", None)),
        "logos": __import__("iridium.data.logos", fromlist=["team_logo_candidates"]).team_logo_candidates(prof.sport, prof.team, prof.logo_url, getattr(prof, "logo_url_dark", None)), "event_id_cached": prof.event_id,
        "starter": pitcher_patterns(prof, opp_name) if prof.sport == "mlb" else ({"name": prof.starter} if prof.starter else None),
        "players": players_summary(prof), "chips": {role: [{"key": k, "label": l} for k, l in chips] for role, chips in STAT_CHIPS.get(prof.sport, {}).items()},
        "notes": prof.notes,
    }


def event_windows_summary(home: TeamProfile, away: TeamProfile) -> Dict[str, Any]:
    """Small block for game cards: season record, L10 record / ATS / O-U for both teams, player counts, starter rest."""
    from ..data import logos

    def brief(p: TeamProfile, opp: str) -> Dict[str, Any]:
        tw = team_windows(p, opp)
        rec = {r["key"]: r for r in tw["records"]}
        l10, h2h = rec.get("L10", {}), rec.get("H2H", {})
        last10 = tw["bars"][-10:]
        seq = lambda key, yes, no: ["-" if r[key] is None else (yes if r[key] else no) for r in last10]   # oldest -> newest
        return {"team": p.team, "record": tw["record_text"], "logo": logos.team_logo(p.sport, p.team, p.logo_url, getattr(p, "logo_url_dark", None)), "logos": logos.team_logo_candidates(p.sport, p.team, p.logo_url, getattr(p, "logo_url_dark", None)),
                "l10": f"{l10.get('w', 0)}-{l10.get('l', 0)}", "l10_ats": (f"{l10.get('ats_w', 0)}-{l10.get('ats_l', 0)}" if tw["has_spreads"] else None),
                "l10_ou": (f"{l10.get('ou_o', 0)}-{l10.get('ou_u', 0)}" if tw["has_totals"] else None), "h2h": f"{h2h.get('w', 0)}-{h2h.get('l', 0)}", "h2h_fresh": h2h.get("freshness"),
                "h2h_n": h2h.get("n", 0), "h2h_pct": h2h.get("pct"), "h2h_ats_pct": h2h.get("ats_pct"), "h2h_over_pct": h2h.get("over_pct"),
                "ml_pct": l10.get("pct"), "ats_pct": l10.get("ats_pct"), "over_pct": l10.get("over_pct"),
                "seq_ml": seq("won", "W", "L"), "seq_ats": seq("covered", "W", "L") if tw["has_spreads"] else [], "seq_ou": seq("over", "O", "U") if tw["has_totals"] else [],
                "avg_for_l10": l10.get("avg_for"), "avg_against_l10": l10.get("avg_against"), "players": len(p.player_logs), "starter": p.starter, "games_logged": tw["n"],
                "source": p.source}
    return {"home": brief(home, away.team), "away": brief(away, home.team)}


# ----------------------------------------------------------------------------- profile cache (store)
def cache_key(sport: str, team: str, event_id: Optional[str] = None) -> str:
    base = f"profile:{sport}:{nm.normalize(team)}"
    return f"{base}:{event_id}" if event_id else base


def cache_profiles(store, event, home: TeamProfile, away: TeamProfile) -> None:
    """Profiles are cached per EVENT (a doubleheader keeps two identities) and the team key points at the latest event."""
    for prof, opp in ((home, away), (away, home)):
        payload = {"profile": prof.to_dict(), "opponent": opp.team, "event_id": event.id, "label": event.label(), "commence": event.commence.isoformat(),
                   "observed": prof.asof.isoformat()}
        store.cache_put(cache_key(event.sport, prof.team, event.id), payload, observed=prof.asof.isoformat())
        store.cache_put(cache_key(event.sport, prof.team), {"event_id": event.id, "label": event.label(), "commence": event.commence.isoformat()}, observed=prof.asof.isoformat())


def profile_lookup(store, settings, last_scan, sport: str, team: str, event_id: Optional[str] = None) -> Tuple[Optional[TeamProfile], Optional[TeamProfile], Optional[str]]:
    """Find a team's profile for a specific event (or its latest event). A partial name ('Yankees') finds the one team it can mean."""
    key_team = None
    ptr = store.cache_get(cache_key(sport, team))
    if ptr is None:
        rows = store.query("SELECT key FROM stats_cache WHERE key LIKE ? AND key NOT LIKE ?", (f"profile:{sport}:%", f"profile:{sport}:%:%"))
        cands = {r[0]: r[0][len(f"profile:{sport}:"):] for r in rows}
        m = nm.partial(team, cands.values())
        if m:
            key_team = m
            ptr = store.cache_get(f"profile:{sport}:{m}")
    else:
        key_team = nm.normalize(team)
    if ptr is None:
        return None, None, None
    eid = event_id or ptr.get("event_id")
    raw = store.cache_get(f"profile:{sport}:{key_team}:{eid}") if key_team else None
    if raw is None and "profile" in ptr:      # pre-event-key cache rows
        raw = ptr
    if raw is None:
        return None, None, None
    prof = TeamProfile.from_dict(raw["profile"])
    opp_raw = store.cache_get(cache_key(sport, raw.get("opponent", ""), eid)) or store.cache_get(cache_key(sport, raw.get("opponent", "")))
    opp = TeamProfile.from_dict(opp_raw["profile"]) if opp_raw and "profile" in opp_raw else None
    return prof, opp, raw.get("event_id")


def _dt(d) -> datetime:
    return d if isinstance(d, datetime) else datetime.combine(d, datetime.min.time())


def _to_date(d) -> date:
    return d.date() if isinstance(d, datetime) else d
