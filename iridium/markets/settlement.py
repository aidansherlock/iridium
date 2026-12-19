"""Settlement basis: what period of play a venue's price settles on, beside the fee and tie rules.

European books settle the plain hockey total on regulation time (60 minutes); Pinnacle's listed line and the US books count
overtime and the shootout. The two are different bets: about a quarter of NHL games are level after 60 minutes and each of
those adds a goal to one total and not to the other. Priced against Pinnacle's no-vig number the regulation Over reads as a
10% to 14% edge that is not there (docs/audit/SETTLEMENT-BASIS-2026-12.md).

Every entry is a rule that was READ on the day given, or it is not here and reads "unknown". Unknown is not "the same":
where a difference is known to exist (`MATTERS`), a price whose basis is unknown or differs from the reference's is shown and
labelled, never sized, never opened as a paper order, never close-graded as comparable.
"""
from __future__ import annotations

from typing import Dict, Tuple

INCL_OT, REGULATION, UNKNOWN = "incl_ot", "regulation", "unknown"
REFERENCE = "pinnacle"
READ = "2026-12-19"

# (sport, market) pairs where venues are known to settle on different periods. Elsewhere the registry labels and the
# group tripwire (markets/bridge.py) guards. The NHL puck line at 1.5 is the same bet under both rules (a game level after
# 60 minutes ends by one goal); a three-way moneyline (a Draw price) is kept out of the two-way market by markets/view.py.
MATTERS = {("nhl", "totals")}

_PINNACLE = "Pinnacle betting rules, Hockey: game-period bets include overtime and penalty shootouts"
# (venue, sport, market) -> (basis, where it was read)
RULES: Dict[Tuple[str, str, str], Tuple[str, str]] = {
    ("pinnacle", "nhl", "totals"): (INCL_OT, _PINNACLE),
    ("draftkings", "nhl", "totals"): (INCL_OT, "DraftKings sport rules, Hockey: all hockey markets include overtime unless stated"),
    ("fanduel", "nhl", "totals"): (INCL_OT, "FanDuel house rules, US Ice Hockey (Massachusetts filing of 30 July 2026): total goals includes overtime and any shootout"),
    ("betmgm", "nhl", "totals"): (INCL_OT, "MGM house rules (Massachusetts filing of 13 March 2026, the retail book): overtime counts unless marked Regular Time"),
    ("williamhill_us", "nhl", "totals"): (INCL_OT, "Caesars house rules, Hockey: overtime and shootouts count unless otherwise stated"),
    ("kalshi", "nhl", "totals"): (INCL_OT, "Kalshi NHLTOTAL contract terms: regulation, overtime and the shootout count"),
    ("onexbet", "nhl", "totals"): (REGULATION, "1xBet rules section 10.30 Ice Hockey: bets are accepted on regular time (60 minutes) unless the market says with OT"),
    ("coolbet", "nhl", "totals"): (REGULATION, "Coolbet sport rules 3.20 (v4.12): Total Goals Over/Under is a regular-time bet type; the OT Included total is a separate market"),
    # the demo books are synthetic stand-ins for US sportsbooks: their rule is ours to state
    **{(b, "nhl", "totals"): (INCL_OT, "synthetic demo book") for b in ("demo_soft_a", "demo_soft_b", "demo_soft_c")},
}
# Read or looked for, and NOT settled: these stay unknown on purpose.
NOT_SETTLED = {
    "unibet_nl": "Unibet's 2022 .com rulebook says an unlabelled hockey market includes overtime, but this feed's prices sit 5 points from Pinnacle like a regulation line; which market the feed carries is not known",
    "marathonbet": "rules page not reachable (HTTP 451); prices sit 5 points from Pinnacle like a regulation line",
    "tipico_de": "no rules page found; prices sit 5 points from Pinnacle like a regulation line",
}
LABELS = {INCL_OT: "incl. OT", REGULATION: "regulation only", UNKNOWN: "rule unknown"}


def basis(venue: str, sport: str, market: str) -> str:
    """incl_ot | regulation | unknown, for one venue's price in one market of one sport."""
    return RULES.get(((venue or "").lower(), (sport or "").lower(), market), (UNKNOWN, ""))[0]


def comparable(venue: str, sport: str, market: str) -> bool:
    """May this venue's price be set against the reference's? True where no difference is known to exist; where one is,
    only when both rules were read and they are the same."""
    if ((sport or "").lower(), market) not in MATTERS:
        return True
    b = basis(venue, sport, market)
    return b != UNKNOWN and b == basis(REFERENCE, sport, market)
