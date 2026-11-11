"""
Explain-It: every pick, in plain English, step by step.

Every decision on the Opportunities board carries one of these, built from the
actual numbers that produced it: the exact bet, the reference probability and
where it came from, the price and its age, the evidence for and against, and the
stake (which is zero whenever the price is at or below fair).
"""
from __future__ import annotations

from typing import List

from ..core.odds import fmt_american
from ..models import REASON_TEXT, Pick

FAMILY_NAMES = {
    "pinnacle": "Pinnacle (reference book)", "market": "Market (prices)", "model": "Baseline model (experimental)",
    "trend": "Stat trends", "matchup": "Matchup history", "situational": "Situation (rest/travel/injuries)",
}


def _market_text(p: Pick) -> str:
    if p.market == "h2h":
        return f"{p.side} to win (moneyline)"
    if p.market == "spreads":
        return f"{p.side} {p.point:+g} (spread)" if p.point is not None else f"{p.side} (spread)"
    if p.market == "totals":
        return f"{p.side} {p.point:g} (total)" if p.point is not None else f"{p.side} (total)"
    return f"{p.side} ({p.market})"


def explain(p: Pick) -> List[str]:
    steps: List[str] = []
    n = 1
    steps.append(f"Step {n}. The bet: {_market_text(p)} in {p.event.label()} ({p.event.sport.upper()}), full game.")
    n += 1
    src = {"pinnacle": "Pinnacle's price with the vig removed", "semi_sharp": "the sharper books' prices with the vig removed", "consensus": "the average of all books with the vig removed"}.get(p.fair_source, p.fair_source)
    steps.append(f"Step {n}. Reference chance: {100*p.fair_prob:.1f}%. That comes from {src}. Fair odds would be {fmt_american(1/p.fair_prob)}; anything longer than that has positive expected value.")
    n += 1
    if p.best_venue:
        v = p.best_venue
        age = ""
        if v.source_ts is not None:
            age = f" (book's update time {v.source_ts.strftime('%H:%M')} UTC, {v.quote_status})"
        if v.raw_price is not None:
            steps.append(f"Step {n}. Where you can buy it: {v.venue} at ${v.raw_price:.2f} per contract (fee about ${v.fee:.2f}), effectively {fmt_american(v.decimal)}{age}. "
                         f"Value after fees: {100*p.ev:+.1f}% per dollar risked ({100*p.edge:+.1f} probability points).")
        else:
            steps.append(f"Step {n}. Best usable price: {fmt_american(v.decimal)} at {v.venue}{age}. Value: {100*p.ev:+.1f}% per dollar risked ({100*p.edge:+.1f} probability points).")
    else:
        steps.append(f"Step {n}. No usable price right now, so this is a watch-list row, not a recommendation.")
    n += 1
    fams = [s for s in p.signals if s.side == p.side and s.market == p.market]
    if fams:
        steps.append(f"Step {n}. Evidence for it ({len(fams)} signal{'s' if len(fams) != 1 else ''}):")
        for s in sorted(fams, key=lambda x: -x.score)[:6]:
            head = f"   • {FAMILY_NAMES.get(s.family, s.family)}: {s.type.replace('_', ' ')}, {s.score:.0f}/100 ({s.tier})"
            steps.append(head)
            for line in s.explanation[:3]:
                steps.append(f"       {line}")
        n += 1
    if p.conflicts:
        steps.append(f"Step {n}. Evidence against it: " + "; ".join(p.conflicts[:4]))
        n += 1
    steps.append(f"Step {n}. Confluence score: {p.confluence:.0f}/100 across {len(p.families)} kind{'s' if len(p.families) != 1 else ''} of evidence ({', '.join(p.families)}). Best Pinnacle movement score on this side: {p.psr:.0f}. These are descriptive scores, not probabilities.")
    n += 1
    if p.stake > 0:
        steps.append(f"Step {n}. Stake: quarter-Kelly says {100*p.kelly_pct:.2f}% of bankroll = ${p.stake:,.2f}. Tier {p.tier}, {p.eligibility.replace('_', ' ')}.")
    else:
        why = "; ".join(REASON_TEXT.get(c, c) for c in p.reason_codes[:3]) or "no usable price"
        steps.append(f"Step {n}. Stake: 0. {why} Status: {p.eligibility.replace('_', ' ')}.")
    steps.append("Iridium never places bets. This is information, not a guarantee; bet responsibly.")
    return steps
