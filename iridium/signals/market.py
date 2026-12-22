"""
Market-family signals: how the rest of the market disagrees with Pinnacle.

  value_gap        the best price anywhere (incl. Kalshi/Polymarket) implies a lower
                   probability than Pinnacle's fair price: the raw +EV opportunity
  arbitrage        prices across books cover every outcome for less than the payout
  better_number    a book offers a more favourable line (+3.5 vs +3) at a similar price
  wide_market      books disagree a lot: uncertainty (informational, low weight)
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Dict, List, Optional, cast

from ..config import Settings
from ..core import arbitrage
from ..markets import bridge, settlement
from ..markets.contracts import tie_probability
from ..core.odds import fmt_american
from ..markets import view as mview
from ..models import Signal, Snapshot
from ..sports.base import SportSpec
from . import tier_for


def evaluate(spec: SportSpec, snapshot: Snapshot, devig_method: str = "power", now: Optional[datetime] = None, settings=None) -> List[Signal]:
    now = now or snapshot.ts
    out: List[Signal] = []
    views = mview.all_markets(snapshot, devig_method, spec.three_way)
    settings = settings or Settings()
    for market, mv in views.items():
        # ---- arbitrage across the whole market: executable, fee-inclusive prices at venues you can use, every settlement state ----
        legs = []
        for name, ov in mv.outcomes.items():
            # legs must settle on one rule: a venue on another period of play (or an unread rule) prices a different bet
            prices = [v for v in bridge.allowed(bridge.venue_prices(ov, settings, now, snapshot.event.commence), settings) if settlement.comparable(v.venue, spec.key, market)]
            if not prices:
                continue
            best = prices[0]
            cap = (best.size * best.raw_price) if (best.size is not None and best.raw_price) else None
            legs.append(arbitrage.Leg(name, best.venue, best.decimal, ov.point, cap, best.tie_rule or "push", bridge.usable(best)))
        need = 3 if mv.three_way else 2
        if len(legs) >= need:
            tie_possible = tie_probability(spec.key, market, mv.three_way) > 0 or (market != "h2h" and mv.main_point is not None and float(mv.main_point).is_integer())
            arb = arbitrage.find_arbitrage(legs, min_profit=0.003, tie_possible=tie_possible)
            if arb.status != "none":
                # market-level (side "*"): an arb is an opportunity in itself, not evidence for either side
                out.append(Signal(
                    family="market", type="arbitrage" if arb.status == "arb" else "potential_arbitrage", sport=spec.key, event_id=snapshot.event.id, market=market, side="*", point=mv.main_point,
                    strength=min(1.0, max(0.0, arb.profit_pct) / 0.03), score=(min(100.0, 60 + 100 * max(0.0, arb.profit_pct) * 10) if arb.status == "arb" else 35.0), tier="STRONG" if arb.status == "arb" else "WEAK",
                    evidence={"profit_pct": arb.profit_pct, "legs": [(l.outcome, l.book, l.decimal_odds, l.point) for l in legs], "stakes": arb.stakes, "state_profit": arb.state_profit,
                              "max_total_stake": arb.max_total_stake, "status": arb.status, "notes": arb.notes},
                    explanation=[arb.describe()] + arb.notes + ["Both legs must be placed together at the sizes shown; an arbitrage disappears quickly." if arb.status == "arb" else "Research state: not a locked profit until every leg is an executable offer and every settlement state pays."], fired_at=now,
                ))
        for name, ov in mv.outcomes.items():
            if ov.fair is None or ov.best is None:
                continue
            value_ref = ov.fair_source == "pinnacle"           # a fallback reference carries no value signal (and so no ledger row or tier)
            if not settlement.comparable(ov.best.book, spec.key, market):      # the best price anywhere is on another settlement rule: use the best one on the reference's own
                same = [x for x in ov.quotes if x.status == "open" and x.book != "pinnacle" and settlement.comparable(x.book, spec.key, market)]
                ov = replace(ov, best=max(same, key=lambda x: x.decimal) if same else None)
                if ov.best is None:
                    continue
            edge = ov.edge_at_best
            # ---- value gap at the best price anywhere ----
            if value_ref and edge is not None and edge >= 0.015:
                score = min(100.0, 40 + (edge / 0.05) * 60)
                steps = [
                    f"Fair probability for {name} ({ov.fair_source}): {100*ov.fair:.1f}%.",
                    f"Best price: {fmt_american(ov.best.decimal)} at {ov.best.book} = {100*ov.best.implied:.1f}% implied.",
                    f"That is {100*edge:.1f} pts of value: the price pays more than the reference probability says it should.",
                ]
                out.append(Signal(
                    family="market", type="value_gap", sport=spec.key, event_id=snapshot.event.id, market=market, side=name, point=ov.point,
                    strength=min(1.0, edge / 0.05), score=score, tier=tier_for(score),
                    evidence={"fair": ov.fair, "fair_source": ov.fair_source, "best_book": ov.best.book, "best_decimal": ov.best.decimal, "edge": edge},
                    explanation=steps, fired_at=now,
                ))
            # ---- better number available ----
            if ov.better_numbers and ov.point is not None:
                bn = max(ov.better_numbers, key=lambda q: (cast(float, q.point) if market == "spreads" or name.lower() != "over" else -cast(float, q.point), q.decimal))      # an alternative line always carries its number
                # only worth flagging if the price is not much worse (within ~12 cents of American)
                if bn.decimal >= ov.best.decimal * 0.94:
                    key_txt = " (through a key number!)" if spec.crosses_key_number(market, ov.point, bn.point) else ""
                    score = 55.0 if key_txt else 45.0
                    out.append(Signal(
                        family="market", type="better_number", sport=spec.key, event_id=snapshot.event.id, market=market, side=name, point=bn.point,
                        strength=0.5, score=score, tier=tier_for(score),
                        evidence={"main_point": ov.point, "alt_point": bn.point, "alt_book": bn.book, "alt_decimal": bn.decimal},
                        explanation=[f"{bn.book} offers {name} at {bn.point:+g} ({fmt_american(bn.decimal)}) versus the main line {ov.point:+g}{key_txt}.",
                                     "A better number is often worth more than a better price."], fired_at=now,
                    ))
        # ---- wide market (informational) ----
        widths = []
        for ov in mv.outcomes.values():
            if len(ov.quotes) >= 3:
                imps = [q.implied for q in ov.quotes]
                widths.append(max(imps) - min(imps))
        if widths and max(widths) >= 0.06:
            out.append(Signal(
                family="market", type="wide_market", sport=spec.key, event_id=snapshot.event.id, market=market, side="*", point=mv.main_point,
                strength=0.2, score=20.0, tier="WEAK", evidence={"max_width_pts": max(widths), "books": mv.books_at_main},
                explanation=[f"Books disagree by up to {100*max(widths):.1f} pts on this market; the market is unsettled. Shop carefully."], fired_at=now,
            ))
    return out
