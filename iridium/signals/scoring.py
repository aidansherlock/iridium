"""
The Confluence Engine.

Your rule was: bet only when the head-to-head, the pitcher history AND the
Pinnacle signal all line up. Confluence generalises that rule to every sport
and every kind of evidence:

  * each signal FAMILY votes for a side with its best signal's score,
  * families are weighted (Pinnacle carries the most weight, by design),
  * signals on the OTHER side of the same market subtract (conflicts count),
  * agreement across independent families earns a bonus, because three
    different kinds of evidence agreeing is much harder to get by chance
    than three stats from the same source,
  * with `require_pinnacle` on (default), nothing can score above 60 without
    Pinnacle on board: your rule, made explicit and configurable.

Output is 0-100. Tiers on the Bet Board use it together with EV.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..models import Signal
from . import FAMILIES

FAMILY_WEIGHTS: Dict[str, float] = {
    "pinnacle": 0.40,
    "model": 0.15,
    "trend": 0.15,
    "matchup": 0.12,
    "market": 0.10,
    "situational": 0.08,
}
AGREEMENT_BONUS = 5.0         # per extra family agreeing (score >= 50)
MAX_BONUS = 15.0
NO_PINNACLE_CAP = 60.0
CONFLICT_FACTOR = 0.5


@dataclass
class Confluence:
    side: str
    market: str
    score: float
    point: Optional[float] = None                                  # the SIDE's own signed line this evidence is about
    families_for: List[str] = field(default_factory=list)
    families_against: List[str] = field(default_factory=list)
    breakdown: Dict[str, float] = field(default_factory=dict)      # family -> contribution
    best_for: Dict[str, float] = field(default_factory=dict)       # family -> best score for side
    best_against: Dict[str, float] = field(default_factory=dict)   # family -> best score against
    capped: bool = False
    explanation: List[str] = field(default_factory=list)


def _best_by_family(signals: List[Signal]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for s in signals:
        if s.side == "*":
            continue
        out[s.family] = max(out.get(s.family, 0.0), s.score)
    return out


def confluence(side: str, market: str, for_side: List[Signal], against: List[Signal], require_pinnacle: bool = True, point: Optional[float] = None) -> Confluence:
    """
    score = (weighted average of family scores, over the families that spoke)
            x coverage  (share of total weight that spoke, ^0.35; missing evidence costs something)
            + agreement bonus
    Signals against the side reduce their family's contribution.
    """
    bf = _best_by_family(for_side)
    ba = _best_by_family(against)
    breakdown: Dict[str, float] = {}
    present = [f for f in FAMILIES if f in bf or f in ba]
    w_present = sum(FAMILY_WEIGHTS.get(f, 0.0) for f in present) or 1.0
    w_all = sum(FAMILY_WEIGHTS.values())
    weighted = 0.0
    for fam in FAMILIES:
        w = FAMILY_WEIGHTS.get(fam, 0.0)
        net = bf.get(fam, 0.0) - CONFLICT_FACTOR * ba.get(fam, 0.0)
        contrib = w * net / w_present if fam in present else 0.0
        breakdown[fam] = contrib
        weighted += contrib
    coverage = (w_present / w_all) ** 0.35
    total = weighted * coverage
    agreeing = [f for f, v in bf.items() if v >= 50]
    bonus = min(MAX_BONUS, AGREEMENT_BONUS * max(0, len(agreeing) - 1))
    total += bonus
    breakdown["_coverage"] = coverage
    breakdown["_bonus"] = bonus
    capped = False
    if require_pinnacle and bf.get("pinnacle", 0.0) < 35:
        if total > NO_PINNACLE_CAP:
            total = NO_PINNACLE_CAP
            capped = True
    total = max(0.0, min(100.0, total))
    families_against = [f for f, v in ba.items() if v >= 45]
    expl = []
    if bf:
        expl.append("Evidence for " + side + ": " + ", ".join(f"{f} {v:.0f}" for f, v in sorted(bf.items(), key=lambda kv: -kv[1])))
    if families_against:
        expl.append("Evidence against: " + ", ".join(f"{f} {ba[f]:.0f}" for f in families_against))
    if len(agreeing) >= 2:
        expl.append(f"{len(agreeing)} families agree (+{bonus:.0f} bonus). Families share underlying data, so this is agreement, not independent confirmation.")
    if capped:
        expl.append(f"No Pinnacle signal on this side, so the score is capped at {NO_PINNACLE_CAP:.0f} (your 'Pinnacle must agree' rule).")
    expl.append(f"Confluence: {total:.0f}/100.")
    return Confluence(side, market, total, point, sorted(bf.keys(), key=lambda f: -bf[f]), families_against, breakdown, bf, ba, capped, expl)


def line_key(point: Optional[float]) -> str:
    return "" if point is None else f"{float(point):+g}"


def group_by_market_side(signals: List[Signal]) -> Dict[str, Dict[str, List[Signal]]]:
    """Evidence is pooled by EXACT selection: market, side and the side's signed line. Home -3.5 and Home -7.5 never share
    a pool; the mirror of a line (Away +3.5 for Home -3.5) is the opposing side of the same market line."""
    out: Dict[str, Dict[str, List[Signal]]] = {}
    for s in signals:
        if s.side == "*":
            continue
        out.setdefault(s.market, {}).setdefault(f"{s.side}|{line_key(s.point)}", []).append(s)
    return out


def opposing(market: str, side: str, sides: List[str]) -> List[str]:
    """All the other outcomes of this market."""
    return [x for x in sides if x != side]


def _mirror(market: str, key: str, home: Optional[str], away: Optional[str]) -> Optional[float]:
    side, line = key.split("|", 1)
    if line == "":
        return None
    pt = float(line)
    if market == "spreads":
        return -pt
    return pt


def evaluate_all(signals: List[Signal], require_pinnacle: bool = True) -> List[Confluence]:
    groups = group_by_market_side(signals)
    out: List[Confluence] = []
    for market, by_key in groups.items():
        for key, sigs in by_key.items():
            side, line = key.split("|", 1)
            pt = None if line == "" else float(line)
            against: List[Signal] = []
            for other_key, osigs in by_key.items():
                oside, oline = other_key.split("|", 1)
                if oside == side:
                    continue
                opt = None if oline == "" else float(oline)
                # the opposing side counts only at the SAME market line (its mirror for spreads, the same total)
                same_line = (pt is None and opt is None) or (pt is not None and opt is not None and abs(opt - (-pt if market == "spreads" else pt)) < 1e-9)
                if same_line:
                    against.extend(osigs)
            out.append(confluence(side, market, sigs, against, require_pinnacle, pt))
    out.sort(key=lambda c: c.score, reverse=True)
    return out
