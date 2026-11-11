"""
Signals: everything Iridium notices, organised into families.

  pinnacle     what the sharpest book in the world is doing (ranked by PSR)
  market       how the rest of the market disagrees with Pinnacle (value, arbs, better numbers)
  model        what the sport's baseline model thinks vs the market
  trend        which team is genuinely trending on the stats that matter (fresh data only)
  matchup      head-to-head and pitcher-vs-opponent history, decay-weighted
  situational  rest, travel, schedule spots

Every signal picks a side, carries a 0-100 DESCRIPTIVE score (how notable the
observation was; never a win probability), a tier, its evidence and a plain-English
explanation. The Signal Ledger grades every one of them by closing line and result.
"""

FAMILIES = ("pinnacle", "market", "model", "trend", "matchup", "situational")

# EXCEPTIONAL is the "85+ bucket": the cleanest, largest, one-directional Pinnacle moves of the day.
TIERS = (("EXCEPTIONAL", 85.0), ("ELITE", 80.0), ("STRONG", 65.0), ("NOTABLE", 50.0), ("WEAK", 0.0))
TIER_ORDER = [t for t, _ in TIERS]

VERDICTS = {
    "EXCEPTIONAL": "Exceptional market move: one of today's strongest",
    "ELITE": "Elite move: strong, worth pricing",
    "STRONG": "Strong move, not elite",
    "NOTABLE": "Notable: a lean, not a play on its own",
    "WEAK": "Weak: noise until something else agrees",
}
# Short verdicts for compact rows
VERDICT_SHORT = {"EXCEPTIONAL": "Exceptional", "ELITE": "Elite", "STRONG": "Strong", "NOTABLE": "Notable", "WEAK": "Weak"}

FAMILY_TEXT = {"pinnacle": "Pinnacle", "market": "Market", "model": "Model", "trend": "Trends", "matchup": "Matchup", "situational": "Situation"}
TYPE_TEXT = {"psr": "movement score", "value_gap": "value gap", "better_number": "better number", "wide_market": "wide market", "arbitrage": "arbitrage",
             "stat_edge": "stat edge", "totals_lean": "totals lean", "regression_fade": "regression fade", "h2h_edge": "head-to-head",
             "pitcher_form": "pitcher form", "pitcher_form_total": "pitcher form (total)", "pitcher_cold": "pitcher cold", "pitcher_cold_total": "pitcher cold (total)",
             "pitcher_vs_opp": "pitcher vs opponent", "model_edge": "model edge", "congestion": "congestion", "rest_edge": "rest edge"}


def signal_label(family: str, type_: str) -> str:
    """Plain-words name for a signal, e.g. 'Trends: stat edge'."""
    return f"{FAMILY_TEXT.get(family, family)}: {TYPE_TEXT.get(type_, type_.replace('_', ' '))}"



def verdict_for(score: float) -> str:
    return VERDICTS[tier_for(score)]


def tier_for(score: float) -> str:
    for name, floor in TIERS:
        if score >= floor:
            return name
    return "WEAK"
