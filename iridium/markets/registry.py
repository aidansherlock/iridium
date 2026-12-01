"""
The market-type registry: for each market family at each venue, WHAT settles it and HOW.

Two prices are only comparable when they are the same proposition (markets/propositions.py) AND they settle by the
same rules. A Kalshi touchdown contract on a player who is active but never takes a snap settles at the exchange's
last pre-game fair price; a sportsbook usually voids the bet. That difference is exactly what breaks a "sure" cross-
venue comparison, so it is written down here and shown next to the price.

Every field of every entry is either filled from a document that was READ, or is the literal string "unknown".
Unknown means unknown: a rule read for one contract file (football) is never assumed for another (basketball).
`source_note` says where each entry's facts came from and when they were read.

Facts are from: Kalshi's public series listing, the FOOTBALLENTITYSTAT contract terms, the NFLENTITYSTATCOVERED filing
and Kalshi's help centre, and Polymarket's documentation, all read 2026-11-21. Contract PDFs live at
https://assets.kalshi.com/regulatory/product-certifications/<FILE>.pdf . NOT read: BASKETBALLENTITYSTAT,
BASEBALLENTITYSTAT, HOCKEYENTITYSTAT, the GAMEWIN files, the scalar ("escalator") contracts, the Polymarket US rulebook.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

UNKNOWN = "unknown"
READ = "2026-11-21"
FIELDS = ("venue", "family", "sport", "odds_api_keys", "kalshi_series", "polymarket_type", "stat", "comparator", "contract_file", "terms_url", "settlement_sources",
          "stat_version_rule", "dnp_rule", "early_exit_rule", "ot_counts", "expiration_rule", "protected", "fee_model", "source_note")
CONFIRMED, INFERRED, NOT_SEEN, ARCHIVED = "confirmed", "inferred-verify-live", "not-seen", "archived"
# series that were looked for and do not exist (October 2026): never fetched, never mapped
DOES_NOT_EXIST = {"KXNBAPR", "KXNBAPA", "KXNBARA", "KXNHLSOG", "KXNHLSHOTS", "KXNHLBLK"}
PDF = "https://assets.kalshi.com/regulatory/product-certifications/{}.pdf"

# ---- rule sets, by the contract file that was (or was not) read
_FOOTBALL = {
    "settlement_sources": ["governing league", "ESPN", "Fox Sports", "NFL.com", "NCAA.com", "official broadcaster"],
    "stat_version_rule": "the official attribution of the stat as of expiration (10:00 AM ET, no later than the 15th day after the game); official stat corrections made by the league after the game do not change the value",
    "dnp_rule": "at least one play: settles on actual stats despite any injury, ejection or removal; active but zero plays: settles at the exchange's last pre-game fair price; never void",
    "early_exit_rule": "none",
    "ot_counts": "yes, unless the period says otherwise",
    "expiration_rule": "expiration and last trading 10:00 AM ET; latest expiration the 15th day after the game; settlement no later than the day after expiration unless under review; a game delayed 48 hours or less keeps its markets open, longer delays and some cancellations resolve to the last fair price",
}
_COVERED = dict(_FOOTBALL, **{
    "settlement_sources": ["ESPN", "NFL"],
    "early_exit_rule": "Covered: plays in the first half but not after it (overtime included) and has not yet reached the target -> Yes settles at the last fair price before kickoff, set by the exchange in its sole discretion; a target already reached pays normally; No holders get $1 minus the fair price; applies to Yes on 'at least' / 'above' strikes only",
    "dnp_rule": "never plays: settles at the exchange's last pre-game fair price; otherwise as the standard contract",
})
_UNREAD = {"stat_version_rule": UNKNOWN, "dnp_rule": UNKNOWN, "early_exit_rule": UNKNOWN, "ot_counts": UNKNOWN, "expiration_rule": UNKNOWN}
_API_SOURCES = {"nfl": ["ESPN", "Fox Sports", "governing league"], "ncaaf": ["ESPN", "Kalshi using information originating from the NCAA"], "nba": ["NBA", "ESPN"], "wnba": ["WNBA", "ESPN"],
                "ncaamb": ["ESPN", "Kalshi using information originating from the NCAA"], "nhl": ["NHL", "ESPN"], "mlb": ["mlb.com"], "soccer": [UNKNOWN]}
KALSHI_FEE = "kalshi_quadratic: 7% x P x (1 - P) per contract, rounded up to the cent once per order, times the series fee multiplier when published (multiplier 1 for the sports series)"

# ---- Kalshi families: (family, sport, stat, comparator, contract file, protected, odds api keys, polymarket type, [(series, status)])
_K = [
    # NFL player stats (FOOTBALLENTITYSTAT was read)
    ("nfl_td", "nfl", "TD", "threshold", "FOOTBALLENTITYSTAT", False, ["player_anytime_td", "player_tds_over"], "anytime_touchdowns", [("KXNFLTD", CONFIRMED), ("KXNFLANYTD", ARCHIVED)]),
    ("nfl_td_protected", "nfl", "TD", "threshold", "NFLENTITYSTATCOVERED", True, ["player_anytime_td", "player_tds_over"], UNKNOWN, [("KXNFLTDPROT", CONFIRMED)]),
    ("nfl_first_td", "nfl", "FIRST_TD", "first", "FOOTBALLENTITYSTAT", False, ["player_1st_td"], "first_touchdowns", [("KXNFLFIRSTTD", INFERRED)]),
    ("nfl_first_td_team", "nfl", "FIRST_TD_TEAM", "first", "FOOTBALLWHOSTAT", False, [], UNKNOWN, [("KXNFLFIRSTTDTEAM", CONFIRMED)]),
    ("nfl_total_td", "nfl", "GAME_TD", "threshold", UNKNOWN, False, [], UNKNOWN, [("KXNFLTOTALTD", CONFIRMED)]),
    ("nfl_pass_yds", "nfl", "PASS_YDS", "threshold", "FOOTBALLENTITYSTAT", False, ["player_pass_yds", "player_pass_yds_alternate"], "passing_yards", [("KXNFLPASSYDS", INFERRED)]),
    ("nfl_pass_tds", "nfl", "PASS_TD", "threshold", "FOOTBALLENTITYSTAT", False, ["player_pass_tds", "player_pass_tds_alternate"], "passing_touchdowns", [("KXNFLPASSTDS", INFERRED)]),
    ("nfl_pass_int", "nfl", "INT", "threshold", "FOOTBALLENTITYSTAT", False, ["player_pass_interceptions", "player_pass_interceptions_alternate"], UNKNOWN, [("KXNFLPASSINT", INFERRED)]),
    ("nfl_pass_att", "nfl", "ATT", "threshold", "FOOTBALLENTITYSTAT", False, ["player_pass_attempts", "player_pass_attempts_alternate"], "passing_attempts", [("KXNFLPASSATT", CONFIRMED)]),
    ("nfl_pass_cmp", "nfl", "CMP", "threshold", "FOOTBALLENTITYSTAT", False, ["player_pass_completions", "player_pass_completions_alternate"], "passing_completions", [("KXNFLPASSCOMP", CONFIRMED)]),
    ("nfl_rush_yds", "nfl", "RUSH_YDS", "threshold", "FOOTBALLENTITYSTAT", False, ["player_rush_yds", "player_rush_yds_alternate"], "rushing_yards", [("KXNFLRSHYDS", CONFIRMED)]),
    ("nfl_rush_att", "nfl", "RUSH_ATT", "threshold", "FOOTBALLENTITYSTAT", False, ["player_rush_attempts", "player_rush_attempts_alternate"], UNKNOWN, [("KXNFLRSHATT", CONFIRMED)]),
    ("nfl_rec_yds", "nfl", "REC_YDS", "threshold", "FOOTBALLENTITYSTAT", False, ["player_reception_yds", "player_reception_yds_alternate"], "receiving_yards", [("KXNFLRECYDS", INFERRED)]),
    ("nfl_rec_yds_precise", "nfl", "REC_YDS", "band", UNKNOWN, False, [], UNKNOWN, [("KXNFLRECYDSPRECISE", CONFIRMED)]),
    ("nfl_rec", "nfl", "REC", "threshold", "FOOTBALLENTITYSTAT", False, ["player_receptions", "player_receptions_alternate"], "receptions", [("KXNFLREC", CONFIRMED)]),
    ("nfl_rush_yds_escalator", "nfl", "RUSH_YDS", "scalar", "FOOTBALLENTITYSCALARSTAT", False, [], UNKNOWN, [("KXNFLESCALATORRSHYDS", CONFIRMED)]),
    ("nfl_rush_yds_h2h", "nfl", "RUSH_YDS", "head_to_head", "FOOTBALLH2HSTAT", False, [], UNKNOWN, [("KXNFLRSHYDSH2H", CONFIRMED)]),
    ("nfl_sacks", "nfl", "SACKS", "threshold", UNKNOWN, False, ["player_sacks"], UNKNOWN, [("KXNFLSACK", CONFIRMED)]),
    ("nfl_tackles", "nfl", "TKL_AST", "threshold", UNKNOWN, False, ["player_tackles_assists"], UNKNOWN, [("KXNFLTKL", CONFIRMED)]),
    ("nfl_def_int", "nfl", "DEF_INT", "threshold", UNKNOWN, False, ["player_defensive_interceptions"], UNKNOWN, [("KXNFLINT", CONFIRMED)]),
    ("nfl_game_sacks", "nfl", "GAME_SACKS", "threshold", UNKNOWN, False, [], UNKNOWN, [("KXNFLGAMESACK", CONFIRMED)]),
    ("nfl_q1", "nfl", "GAME", "period_line", UNKNOWN, False, ["h2h_q1", "spreads_q1", "totals_q1"], UNKNOWN, [("KXNFL1Q", CONFIRMED)]),
    ("nfl_h1", "nfl", "GAME", "period_line", UNKNOWN, False, ["h2h_h1", "spreads_h1", "totals_h1"], UNKNOWN, [("KXNFL1H", CONFIRMED)]),
    ("nfl_overtime", "nfl", "GAME_OT", "yes_no", UNKNOWN, False, [], UNKNOWN, [("KXNFLOT", CONFIRMED)]),
    ("nfl_game", "nfl", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXNFLGAME", INFERRED)]),
    ("ncaaf_game", "ncaaf", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXNCAAFGAME", INFERRED)]),
    # NBA / WNBA / NCAAB (BASKETBALLENTITYSTAT was NOT read)
    ("nba_pts", "nba", "PTS", "threshold", "BASKETBALLENTITYSTAT", False, ["player_points", "player_points_alternate"], "points", [("KXNBAPTS", INFERRED)]),
    ("nba_pts_escalator", "nba", "PTS", "scalar", "NBAENTITYSCALARSTAT", False, [], UNKNOWN, [("KXNBAESCALATORPTS", CONFIRMED)]),
    ("nba_reb", "nba", "REB", "threshold", "BASKETBALLENTITYSTAT", False, ["player_rebounds", "player_rebounds_alternate"], "rebounds", [("KXNBAREB", INFERRED)]),
    ("nba_ast", "nba", "AST", "threshold", "BASKETBALLENTITYSTAT", False, ["player_assists", "player_assists_alternate"], "assists", [("KXNBAAST", INFERRED)]),
    ("nba_3pt", "nba", "3PM", "threshold", "BASKETBALLENTITYSTAT", False, ["player_threes", "player_threes_alternate"], "threes", [("KXNBA3PT", INFERRED)]),
    ("nba_stl", "nba", "STL", "threshold", "BASKETBALLENTITYSTAT", False, ["player_steals", "player_steals_alternate"], "steals", [("KXNBASTL", INFERRED)]),
    ("nba_blk", "nba", "BLK", "threshold", "BASKETBALLENTITYSTAT", False, ["player_blocks", "player_blocks_alternate"], "blocks", [("KXNBABLK", INFERRED)]),
    ("nba_pra", "nba", "PRA", "threshold", "BASKETBALLENTITYSTAT", False, ["player_points_rebounds_assists", "player_points_rebounds_assists_alternate"], "assists_points_rebounds", [("KXNBAPRA", CONFIRMED)]),
    ("nba_ftm", "nba", "FTM", "threshold", "BASKETBALLENTITYSTAT", False, ["player_frees_made"], UNKNOWN, [("KXNBAFTM", CONFIRMED)]),
    ("nba_bench_pts", "nba", "BENCH_PTS", "threshold", UNKNOWN, False, [], UNKNOWN, [("KXNBABENCHPTS", CONFIRMED)]),
    ("nba_first_basket", "nba", "FIRST_BASKET", "first", "NBAFIRSTBASKET", False, ["player_first_basket"], UNKNOWN, [("KXNBAFIRSTBASKET", CONFIRMED)]),
    ("nba_triple_double_protected", "nba", "TD3", "threshold", "NBAENTITYSTATCOVERED", True, ["player_triple_double"], UNKNOWN, [("KXNBA3DPROT", CONFIRMED)]),
    ("nba_game", "nba", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXNBAGAME", INFERRED)]),
    ("nba_spread", "nba", "GAME", "spread", UNKNOWN, False, ["spreads"], "spreads", [("KXNBASPREAD", INFERRED)]),
    ("nba_total", "nba", "GAME", "total", UNKNOWN, False, ["totals"], "totals", [("KXNBATOTAL", INFERRED)]),
    ("wnba_game", "wnba", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXWNBAGAME", CONFIRMED)]),
    ("wnba_pts", "wnba", "PTS", "threshold", "BASKETBALLENTITYSTAT", False, ["player_points", "player_points_alternate"], "points", [("KXWNBAPTS", CONFIRMED)]),
    ("ncaamb_game", "ncaamb", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXNCAABGAME", INFERRED)]),
    # NHL (HOCKEYENTITYSTAT was NOT read; no protected markets)
    ("nhl_game", "nhl", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXNHLGAME", CONFIRMED)]),
    ("nhl_spread", "nhl", "GAME", "spread", UNKNOWN, False, ["spreads"], "spreads", [("KXNHLSPREAD", CONFIRMED)]),
    ("nhl_total", "nhl", "GAME", "total", UNKNOWN, False, ["totals"], "totals", [("KXNHLTOTAL", CONFIRMED)]),
    ("nhl_team_total", "nhl", "GAME", "team_total", UNKNOWN, False, ["team_totals"], "team_totals", [("KXNHLTEAMTOTAL", CONFIRMED)]),
    ("nhl_periods", "nhl", "GAME", "period_line", UNKNOWN, False, ["h2h_p1", "h2h_p2", "h2h_p3", "totals_p1"], UNKNOWN, [("KXNHL1P", CONFIRMED), ("KXNHL2P", CONFIRMED), ("KXNHL3P", CONFIRMED), ("KXNHL1PTOTAL", CONFIRMED)]),
    ("nhl_first_goal", "nhl", "FIRST_GOAL", "first", "NHLFIRSTGOAL", False, ["player_goal_scorer_first"], "first_goalscorer", [("KXNHLFIRSTGOAL", CONFIRMED)]),
    ("nhl_goal", "nhl", "G", "threshold", "HOCKEYENTITYSTAT", False, ["player_goal_scorer_anytime", "player_goals", "player_goals_alternate"], "hockey_player_anytime_goalscorer", [("KXNHLGOAL", CONFIRMED)]),
    ("nhl_ast", "nhl", "A", "threshold", "HOCKEYENTITYSTAT", False, ["player_assists", "player_assists_alternate"], "assists", [("KXNHLAST", CONFIRMED)]),
    ("nhl_pts", "nhl", "PTS", "threshold", "HOCKEYENTITYSTAT", False, ["player_points", "player_points_alternate"], "points", [("KXNHLPTS", CONFIRMED)]),
    ("nhl_save", "nhl", "SAVES", "threshold", "HOCKEYENTITYSTAT", False, ["player_total_saves", "player_total_saves_alternate"], "saves", [("KXNHLSAVE", CONFIRMED)]),
    # MLB (BASEBALLENTITYSTAT was NOT read; no protected markets)
    ("mlb_hit", "mlb", "H", "threshold", "BASEBALLENTITYSTAT", False, ["batter_hits", "batter_hits_alternate"], "baseball_player_hits", [("KXMLBHIT", CONFIRMED)]),
    ("mlb_tb", "mlb", "TB", "threshold", "BASEBALLENTITYSTAT", False, ["batter_total_bases", "batter_total_bases_alternate"], "total_bases", [("KXMLBTB", CONFIRMED)]),
    ("mlb_hr", "mlb", "HR", "threshold", "BASEBALLENTITYSTAT", False, ["batter_home_runs", "batter_home_runs_alternate"], "home_runs", [("KXMLBHR", INFERRED)]),
    ("mlb_ks", "mlb", "K", "threshold", "BASEBALLENTITYSTAT", False, ["pitcher_strikeouts", "pitcher_strikeouts_alternate"], "strikeouts", [("KXMLBKS", INFERRED)]),
    ("mlb_spread", "mlb", "GAME", "spread", UNKNOWN, False, ["spreads"], "spreads", [("KXMLBSPREAD", CONFIRMED)]),
    ("mlb_f7", "mlb", "GAME", "period_line", UNKNOWN, False, [], UNKNOWN, [("KXMLBF7", CONFIRMED)]),
    ("mlb_game", "mlb", "GAME", "h2h", "GAMEWIN", False, ["h2h"], "moneyline", [("KXMLBGAME", INFERRED)]),
    ("mlb_total", "mlb", "GAME", "total", UNKNOWN, False, ["totals"], "totals", [("KXMLBTOTAL", INFERRED)]),
    # Soccer: KX<LEAGUE>GAME, three-way (SOCCERGAMEWIN). Kalshi player props exist for EPL and UCL; their tickers were not seen.
    ("soccer_game", "soccer", "GAME", "three_way", "SOCCERGAMEWIN", False, ["h2h"], "moneyline", [("KXUCLGAME", CONFIRMED), ("KXEPLGAME", INFERRED), ("KXMLSGAME", INFERRED)]),
    ("soccer_player_props", "soccer", UNKNOWN, UNKNOWN, UNKNOWN, False, ["player_goal_scorer_anytime", "player_first_goal_scorer", "player_shots_on_target"], UNKNOWN, [("(EPL and UCL player props)", NOT_SEEN)]),
]


def _kalshi_entry(row: Tuple) -> Dict[str, Any]:
    family, sport, stat, comparator, file_, protected, keys, poly, series = row
    if file_ == "FOOTBALLENTITYSTAT":
        rules, note = dict(_FOOTBALL), f"FOOTBALLENTITYSTAT contract terms and Kalshi's public series listing, read {READ}"
    elif file_ == "NFLENTITYSTATCOVERED":
        rules, note = dict(_COVERED), f"NFLENTITYSTATCOVERED CFTC filing and Kalshi's help centre ('Protected', launched for the NFL 2026-10-11), read {READ}; fee quadratic, multiplier 1"
    elif file_ == "NBAENTITYSTATCOVERED":
        rules = dict(_UNREAD, settlement_sources=_API_SOURCES["nba"], early_exit_rule=_COVERED["early_exit_rule"])
        note = f"'Protected' rule from the NFL filing and Kalshi's help centre (also on select NBA player markets), read {READ}; the basketball contract terms were NOT read, so every other rule is unknown"
    else:
        rules = dict(_UNREAD, settlement_sources=_API_SOURCES.get(sport, [UNKNOWN]))
        if comparator in ("scalar", "band", "head_to_head"):
            note = f"series seen in Kalshi's public listing, read {READ}; the payout terms of this contract type were NOT read"
        else:
            note = f"series from Kalshi's public listing and settlement sources from its API, read {READ}; the contract terms ({file_ if file_ != UNKNOWN else 'file not identified'}) were NOT read, so the DNP, tie and postponement rules are unknown"
    return {"venue": "kalshi", "family": family, "sport": sport, "odds_api_keys": list(keys), "kalshi_series": [{"series": s, "status": st} for s, st in series], "polymarket_type": poly,
            "stat": stat, "comparator": comparator, "contract_file": file_, "terms_url": PDF.format(file_) if file_ != UNKNOWN else UNKNOWN, "protected": protected, "fee_model": KALSHI_FEE,
            "source_note": note, **rules}


def _polymarket_entries() -> List[Dict[str, Any]]:
    """Polymarket (global): one entry per Kalshi family that has a sportsMarketType. Each market names its own resolution
    source and its own inactive-player rule (resolves No, void or 50-50), so the DNP rule is unknown until that market is read."""
    out = []
    for row in _K:
        family, sport, stat, comparator, _file, protected, keys, poly, _series = row
        if poly == UNKNOWN or protected:
            continue
        out.append({"venue": "polymarket", "family": family, "sport": sport, "odds_api_keys": list(keys), "kalshi_series": [], "polymarket_type": poly, "stat": stat, "comparator": comparator,
                    "contract_file": UNKNOWN, "terms_url": UNKNOWN, "settlement_sources": ["named by each market"],
                    "stat_version_rule": UNKNOWN, "dnp_rule": UNKNOWN, "early_exit_rule": "none", "ot_counts": UNKNOWN,
                    "expiration_rule": "UMA Optimistic Oracle: $750 bond and a 2-hour challenge window; about 2 hours undisputed, 4 to 6 days disputed; 'Unknown/50-50' pays $0.50",
                    "protected": False, "fee_model": "polymarket_published: the venue's published rate for the market, else POLYMARKET_FEE_RATE, else unknown (never zero)",
                    "source_note": f"Polymarket documentation, read {READ}: each market names its own resolution source and its inactive-player rule varies by market (resolves No, void or 50-50), so it is unknown here. The Polymarket US rulebook was NOT read."})
    return out


def _generic(venue: str, note: str, fee: str) -> Dict[str, Any]:
    return {"venue": venue, "family": "any", "sport": "any", "odds_api_keys": [], "kalshi_series": [], "polymarket_type": UNKNOWN, "stat": "any", "comparator": "any", "contract_file": UNKNOWN,
            "terms_url": UNKNOWN, "settlement_sources": [UNKNOWN], "stat_version_rule": UNKNOWN, "dnp_rule": UNKNOWN, "early_exit_rule": UNKNOWN, "ot_counts": UNKNOWN, "expiration_rule": UNKNOWN,
            "protected": False, "fee_model": fee, "source_note": note}


SPORTSBOOK = dict(_generic("sportsbook", "book rules vary; not verified", "none (the price includes the book's margin)"), settlement_sources=["book rules vary; not verified"])
ENTRIES: List[Dict[str, Any]] = [_kalshi_entry(r) for r in _K] + _polymarket_entries() + [
    SPORTSBOOK,
    _generic("polymarket_us", f"the Polymarket US rulebook was NOT read ({READ})", "unknown"),
    _generic("exchange", "exchange rules (Novig, ProphetX, BetOpenly, Limitless) were not read", "unknown"),
]
_SERIES: Dict[str, Dict[str, Any]] = {}
for _e in ENTRIES:
    for _s in _e["kalshi_series"]:
        _SERIES[_s["series"]] = {"series": _s["series"], "status": _s["status"], "stat": _e["stat"], "sport": _e["sport"], "comparator": _e["comparator"], "protected": _e["protected"], "family": _e["family"]}


def kalshi_series(series: str) -> Optional[Dict[str, Any]]:
    return _SERIES.get(str(series).upper())


def series_for(sport: str, statuses: Tuple[str, ...] = (CONFIRMED,), props_only: bool = False) -> List[str]:
    """Kalshi series tickers for a sport, by how sure the registry is that they exist."""
    out = []
    for e in ENTRIES:
        if e["venue"] != "kalshi" or e["sport"] != sport or (props_only and e["stat"] in ("GAME", UNKNOWN)):
            continue
        out.extend(s["series"] for s in e["kalshi_series"] if s["status"] in statuses and s["series"] not in DOES_NOT_EXIST and s["series"].startswith("KX"))
    return out


def venue_class(venue: str) -> str:
    from . import book_class
    v = str(venue).lower()
    if v in ("kalshi", "polymarket", "polymarket_us"):
        return v
    return "exchange" if book_class(v) == "exchange" else "sportsbook"


def rule_for(venue: str, sport: str, stat: Optional[str] = None, market_key: Optional[str] = None, protected: bool = False) -> Dict[str, Any]:
    """The registry entry that governs a price. A sportsbook, an exchange or an unmapped venue market gets its generic
    entry, where every rule is "unknown"."""
    cls = venue_class(venue)
    sport = {"ncaaf": "nfl", "wnba": "nba", "ncaamb": "nba"}.get(sport, sport) if cls in ("kalshi", "polymarket") else sport
    if cls in ("kalshi", "polymarket"):
        hits = [e for e in ENTRIES if e["venue"] == cls and e["sport"] == sport and e["protected"] == protected and e["comparator"] not in ("scalar", "band", "head_to_head")
                and ((market_key and market_key in e["odds_api_keys"]) or (stat and e["stat"] == stat and not market_key))]
        if not hits and stat:
            hits = [e for e in ENTRIES if e["venue"] == cls and e["sport"] == sport and e["protected"] == protected and e["stat"] == stat and e["comparator"] not in ("scalar", "band", "head_to_head")]
        if hits:
            return hits[0]
        return _generic(cls, f"no registry entry for {cls} {sport} {stat or market_key}: the rules for this market were not read", KALSHI_FEE if cls == "kalshi" else "unknown")
    return next(e for e in ENTRIES if e["venue"] == cls and e["family"] == "any")


def rule_id(entry: Dict[str, Any]) -> str:
    return f"{entry['venue']}:{entry['family']}"


def rule_known(entry: Dict[str, Any]) -> bool:
    """Do we know how this venue settles a player who does not play, and which version of the stat it uses?"""
    return entry["dnp_rule"] != UNKNOWN and entry["stat_version_rule"] != UNKNOWN


def plain(entry: Dict[str, Any]) -> List[str]:
    """The rule in plain language, for the settlement chip next to a price."""
    src = ", then ".join(entry["settlement_sources"])
    lines = [f"Settled from: {src}." if src != UNKNOWN else "Settlement source: unknown.",
             f"Which stat counts: {entry['stat_version_rule']}." if entry["stat_version_rule"] != UNKNOWN else "Which version of the stat counts: unknown.",
             f"If the player does not play: {entry['dnp_rule']}." if entry["dnp_rule"] != UNKNOWN else "If the player does not play: unknown.",
             f"Overtime: {entry['ot_counts']}." if entry["ot_counts"] != UNKNOWN else "Overtime: unknown."]
    if entry["protected"]:
        lines.append(f"Protected (Covered): {entry['early_exit_rule']}.")
        lines.append("Pricing identity (inferred, not modelled): Yes_protected = P(hit) + [P(first-half-only exit and not hit) + P(did not play)] x fair price, so a Protected Yes should trade at or above the standard Yes.")
    lines.append(f"Fee: {entry['fee_model']}.")
    lines.append(entry["source_note"][:1].upper() + entry["source_note"][1:] + ".")
    return lines


def comparable(prop_a: Any, rule_a: Dict[str, Any], prop_b: Any, rule_b: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Two prices are comparable only when they are the same proposition AND their rules agree on a player who does not
    play, on overtime and on which version of the stat counts. Otherwise the differences are listed."""
    from .propositions import compare
    same, diffs = compare(prop_a, prop_b)
    diffs = list(diffs)
    label = {"dnp_rule": "player does not play", "ot_counts": "overtime", "stat_version_rule": "stat version", "early_exit_rule": "early exit"}
    for field in ("dnp_rule", "ot_counts", "stat_version_rule", "early_exit_rule"):
        a, b = rule_a[field], rule_b[field]
        if field == "early_exit_rule" and UNKNOWN in (a, b) and "Covered" not in a + b:
            continue                                   # an unread early-exit rule only matters against a Protected contract
        if a == UNKNOWN or b == UNKNOWN:
            known, who = (b, rule_b["venue"]) if a == UNKNOWN else (a, rule_a["venue"])
            other = rule_a["venue"] if a == UNKNOWN else rule_b["venue"]
            diffs.append(f"{label[field]}: {who}: {known if known != UNKNOWN else 'unknown'}; {other}: unknown (unverified)")
        elif a != b:
            diffs.append(f"{label[field]}: {rule_a['venue']}: {a}; {rule_b['venue']}: {b}")
    return (same and not diffs), diffs


def protected_check(yes_protected: Optional[float], yes_standard: Optional[float], tick: float = 0.01) -> Optional[str]:
    """A Protected Yes pays at least what the standard Yes pays in every outcome, so it should trade at or above it.
    Returns a data-quality warning when it trades more than one tick below; None when fine or when a price is missing."""
    if yes_protected is None or yes_standard is None:
        return None
    if yes_protected >= yes_standard - tick - 1e-12:
        return None
    return (f"Protected Yes {yes_protected:.2f} is below the standard Yes {yes_standard:.2f} for the same player and strike: a data-quality warning "
            "(a Protected contract should trade at or above the standard one); one of the two prices is probably out of date")


def by_id(rid: str) -> Optional[Dict[str, Any]]:
    venue, _, family = str(rid).partition(":")
    return next((e for e in ENTRIES if e["venue"] == venue and e["family"] == family), None)
