"""
The Pinnacle Signal Engine and the Pinnacle Signal Rank (PSR), a DESCRIPTIVE movement score.

Why Pinnacle
------------
Pinnacle takes large bets and moves its line to what it is bet. Its price is the
best single public reference for a game, and *how it moves* is worth watching.
PSR turns "how notable was this move?" into a 0-100 score you can rank across
every game in every sport. It is NOT a probability and NOT a proven edge: the
reference probability (devigged Pinnacle) and the price you can get answer those
questions, and the Ledger measures whether high scores actually beat the close.

PSR components (max points)
---------------------------
  magnitude             25   how far Pinnacle's fair probability / line moved toward this side
  velocity              15   how fast (a big move inside 90 minutes)
  consistency           10   did every update go the same way, or did it wobble?
  consensus lean        15   Pinnacle vs the average soft book RIGHT NOW (a lean, even with no move)
  value available       15   best soft-book price still below Pinnacle's fair price (lag)
  key number            10   the line crossed 3 / 7 (NFL), 1.5 (MLB/NHL run/puck line) etc.
  timing                10   moves close to game time
  cross-market          10   moneyline and spread (or total) agree
  reference divergence   8   Pinnacle moved toward this side while the soft books did not follow
                        ---
  raw cap              100   then x reliability multiplier (0.7-1.3) from the Signal Ledger

Note on overlap: magnitude, velocity, value available and reference divergence can all
be driven by the same underlying move, so they are not independent confirmations.

Tiers: EXCEPTIONAL >= 85 (the "85+ bucket"), ELITE >= 80, STRONG >= 65,
NOTABLE >= 50, WEAK < 50. Signals under 35 are not emitted at all (noise).

Every signal also carries a "story": the Pinnacle price path in American odds
(-128 -> -163 -> -186), how many times it reversed, whether the big move held or
snapped back, the late move, the age of the latest quote on the PROVIDER's clock,
the observation interval and its largest gap, a chart-quality grade and a verdict.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..core.odds import fmt_american
from ..markets import view as mview
from ..models import Signal, Snapshot
from ..sports.base import SportSpec
from . import tier_for, verdict_for

ReliabilityFn = Callable[[str, str, str], float]   # (sport, family, type) -> multiplier

MIN_EMIT = 35.0
STEAM_WINDOW = timedelta(minutes=90)
STALE_QUOTE_MIN = 90.0

COMPONENT_MAX = {
    "magnitude": 25, "velocity": 15, "consistency": 10, "consensus_lean": 15, "value_available": 15,
    "key_number": 10, "timing": 10, "cross_market": 10, "reference_divergence": 8,
}
FLAG_TEXT = {
    "line_move": "Pinnacle's fair price for this side moved by at least one 'big move' for the sport.",
    "steam": "A full big move happened inside 90 minutes (a fast repricing).",
    "reference_divergence": "Pinnacle moved toward this side while the soft-book average did not follow. The cause is not observable from prices.",
    "consensus_divergence": "Pinnacle currently rates this side higher than the average soft book.",
    "soft_book_lag": "At least one soft book still shows a price below Pinnacle's fair price.",
    "key_number_cross": "The line crossed a key number in this side's favour.",
    "late_move": "The move happened within 12 hours of the start.",
    "cross_market_confirm": "The moneyline and the spread moved the same way.",
}


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _toward_points(market: str, side: str, p_from: Optional[float], p_to: Optional[float]) -> float:
    """Line movement in POINTS toward `side` (positive = market now likes this side more)."""
    if p_from is None or p_to is None:
        return 0.0
    if market == "spreads":
        return -(p_to - p_from)              # fewer points for my side = market likes my side more
    if market == "totals":
        return (p_to - p_from) if side.lower() == "over" else -(p_to - p_from)
    return 0.0


class PinnacleSignalEngine:
    def __init__(self, spec: SportSpec, reliability: Optional[ReliabilityFn] = None, devig_method: str = "power"):
        self.spec = spec
        self.reliability = reliability
        self.devig_method = devig_method

    # ------------------------------------------------------------------
    def evaluate(self, snapshots: List[Snapshot], now: Optional[datetime] = None) -> List[Signal]:
        if not snapshots:
            return []
        snaps = sorted(snapshots, key=lambda s: s.ts)
        now = now or snaps[-1].ts
        views = [mview.all_markets(s, self.devig_method, self.spec.three_way) for s in snaps]
        latest = views[-1]
        signals: List[Signal] = []
        for market, mv in latest.items():
            for side in mv.outcomes:
                sig = self._evaluate_side(market, side, snaps, views, now)
                if sig is not None:
                    signals.append(sig)
        signals.sort(key=lambda s: s.score, reverse=True)
        return signals

    # ------------------------------------------------------------------
    def _series(self, market: str, side: str, views: List[Dict[str, mview.MarketView]], snaps: List[Snapshot]):
        """Pinnacle fair prob / point over time for a side; soft consensus alongside. Time = provider clock when known."""
        pin, soft = [], []
        for s, v in zip(snaps, views):
            mv = v.get(market)
            if not mv or side not in mv.outcomes:
                continue
            ov = mv.outcomes[side]
            if ov.pinnacle is not None and ov.fair is not None and ov.fair_source == "pinnacle":
                pin.append((s.ts, ov.fair, ov.point, ov.pinnacle.decimal, ov.pinnacle.ts or s.ts))
            if ov.consensus_soft is not None:
                soft.append((s.ts, ov.consensus_soft, ov.point))
        return pin, soft

    def _units(self, market: str, side: str, a, b) -> float:
        """Movement from point a to point b in 'big-move units' (1.0 = a big move for this sport)."""
        fa, pa = a[1], a[2]
        fb, pb = b[1], b[2]
        prob_units = (fb - fa) / self.spec.big_move_h2h
        if market == "h2h":
            return prob_units
        big = self.spec.big_move_spread if market == "spreads" else self.spec.big_move_total
        pt_units = _toward_points(market, side, pa, pb) / big if big else 0.0
        if pa == pb:
            return prob_units               # same number, juice moved
        # the number moved: count the point move, plus any extra juice move (damped: a new number resets juice)
        return pt_units + 0.5 * prob_units

    def _evaluate_side(self, market: str, side: str, snaps: List[Snapshot], views, now: datetime) -> Optional[Signal]:
        pin, soft = self._series(market, side, views, snaps)
        latest = views[-1][market].outcomes[side]
        if latest.fair is None or latest.fair_source != "pinnacle":
            return None                    # no Pinnacle price now: a fallback reference never carries a Pinnacle movement score
        comp: Dict[str, float] = {k: 0.0 for k in COMPONENT_MAX}
        flags: List[str] = []
        steps: List[str] = []
        ev: Dict[str, Any] = {"market": market, "side": side, "snapshots": len(snaps), "pinnacle_points": len(pin), "score_kind": "movement score (descriptive)"}
        event = snaps[-1].event
        hours_to_start = (event.commence - now).total_seconds() / 3600.0
        ev["hours_to_start"] = round(hours_to_start, 2)

        net_units = 0.0
        if len(pin) >= 2:
            first, last = pin[0], pin[-1]
            net_units = self._units(market, side, first, last)
            ev.update({
                "open_fair": round(first[1], 4), "now_fair": round(last[1], 4), "open_point": first[2], "now_point": last[2],
                "open_decimal": first[3], "now_decimal": last[3], "net_prob_move": round(last[1] - first[1], 4), "net_units": round(net_units, 3),
                "first_seen": first[0].isoformat(), "last_seen": last[0].isoformat(),
                "first_observed_is_open": False,
            })
            # magnitude
            comp["magnitude"] = _clamp(net_units / 1.5) * COMPONENT_MAX["magnitude"] if net_units > 0 else 0.0
            if net_units >= 0.75:
                flags.append("line_move")
            pt_txt = ""
            if market != "h2h" and first[2] != last[2]:
                pt_txt = f", line {first[2]:+g} to {last[2]:+g}" if market == "spreads" else f", total {first[2]:g} to {last[2]:g}"
            direction = "toward" if net_units > 0 else ("away from" if net_units < 0 else "flat on")
            steps.append(
                f"First observed Pinnacle price for {side}: {100*first[1]:.1f}% fair; now {100*last[1]:.1f}% "
                f"({100*(last[1]-first[1]):+.1f} pts{pt_txt}). The line moved {direction} {side}"
                + (f"; that is {net_units:.1f}x a 'big move' for {self.spec.name}." if net_units > 0 else ".")
            )
            # velocity: biggest move inside any 90-minute window
            max_win = 0.0
            for i in range(len(pin)):
                for j in range(i + 1, len(pin)):
                    if pin[j][0] - pin[i][0] <= STEAM_WINDOW:
                        max_win = max(max_win, self._units(market, side, pin[i], pin[j]))
            ev["max_move_90min_units"] = round(max_win, 3)
            if max_win > 0:
                comp["velocity"] = _clamp(max_win / 1.0) * COMPONENT_MAX["velocity"]
            if max_win >= 1.0:
                flags.append("steam")
                steps.append("The move came fast: a full big move inside 90 minutes.")
            # consistency
            deltas = [self._units(market, side, pin[i], pin[i + 1]) for i in range(len(pin) - 1)]
            moved = [d for d in deltas if abs(d) > 0.05]
            if moved and net_units > 0:
                same = sum(1 for d in moved if d > 0) / len(moved)
                comp["consistency"] = same * COMPONENT_MAX["consistency"] if len(pin) >= 3 else same * 5.0
                ev["consistency"] = round(same, 2)
                if same >= 0.99 and len(moved) >= 2:
                    steps.append("Every Pinnacle update went the same direction.")
                elif same < 0.6:
                    steps.append("Pinnacle wobbled back and forth on the way here; treat the move with some caution.")
            # reference divergence: Pinnacle moved toward side, soft consensus did not follow (cause unverified)
            if net_units >= 0.75 and len(soft) >= 2:
                soft_move = soft[-1][1] - soft[0][1]
                ev["soft_consensus_move"] = round(soft_move, 4)
                if soft_move <= 0.002:
                    comp["reference_divergence"] = COMPONENT_MAX["reference_divergence"]
                    flags.append("reference_divergence")
                    steps.append(f"The reference estimate moved {100*(last[1]-first[1]):+.1f} pts across {len(moved) or 1} observed updates while the soft-book average moved {100*soft_move:+.1f} pts. The soft books have not repriced; the cause is not observable from prices.")
            # key number
            if market in ("spreads", "totals"):
                crossed = self.spec.crosses_key_number(market, first[2], last[2])
                toward = _toward_points(market, side, first[2], last[2])
                if crossed is not None and toward > 0:
                    comp["key_number"] = COMPONENT_MAX["key_number"]
                    flags.append("key_number_cross")
                    steps.append(f"The line crossed the key number {crossed:g} in {side}'s favour. In {self.spec.name} that half-point is worth far more than a normal one.")
                elif self.spec.is_key_number(market, last[2]) and toward > 0:
                    comp["key_number"] = COMPONENT_MAX["key_number"] * 0.5
                    ev["on_key_number"] = last[2]
            # timing (only a real move earns timing points; juice noise does not)
            if net_units >= 0.5:
                if hours_to_start <= 3:
                    comp["timing"] = 10
                elif hours_to_start <= 12:
                    comp["timing"] = 7
                elif hours_to_start <= 24:
                    comp["timing"] = 4
                else:
                    comp["timing"] = 2
                if comp["timing"] >= 7:
                    flags.append("late_move")
                    steps.append(f"Game starts in {hours_to_start:.1f} hours. Late moves deserve a check for injury or lineup news.")
        else:
            ev["now_fair"] = round(latest.fair, 4)
            ev["now_point"] = latest.point
            steps.append(f"Only one Pinnacle price on record so far ({100*latest.fair:.1f}% fair for {side}); movement will be tracked from the next scan.")

        # consensus lean (static)
        if latest.consensus_soft is not None:
            lean = latest.fair - latest.consensus_soft
            ev["consensus_lean"] = round(lean, 4)
            ev["consensus_soft"] = round(latest.consensus_soft, 4)
            if lean > 0:
                comp["consensus_lean"] = _clamp(lean / 0.03) * COMPONENT_MAX["consensus_lean"]
            if lean >= 0.02:
                flags.append("consensus_divergence")
                steps.append(f"Right now Pinnacle rates {side} at {100*latest.fair:.1f}% while the average soft book rates them {100*latest.consensus_soft:.1f}%: Pinnacle leans {side} by {100*lean:.1f} pts.")
        # value available at a soft book (lag)
        if latest.best_soft is not None:
            edge = latest.fair - latest.best_soft.implied
            ev["best_soft_book"] = latest.best_soft.book
            ev["best_soft_decimal"] = latest.best_soft.decimal
            ev["best_soft_point"] = latest.best_soft.point
            ev["best_soft_source_ts"] = latest.best_soft.source_ts.isoformat() if latest.best_soft.source_ts else None
            ev["edge_at_best_soft"] = round(edge, 4)
            if edge > 0:
                comp["value_available"] = _clamp(edge / 0.03) * COMPONENT_MAX["value_available"]
            if edge >= 0.02:
                flags.append("soft_book_lag")
                steps.append(f"{latest.best_soft.book} is still offering {fmt_american(latest.best_soft.decimal)} ({100*latest.best_soft.implied:.1f}%), {100*edge:.1f} pts below Pinnacle's fair price.")
            elif edge <= 0:
                ev["value_note"] = "Move observed; value no longer available at the soft books."
        # cross-market confirmation
        if market in ("h2h", "spreads") and net_units > 0:
            other = "spreads" if market == "h2h" else "h2h"
            opin, _ = self._series(other, side, views, snaps)
            if len(opin) >= 2:
                ou = self._units(other, side, opin[0], opin[-1])
                ev["cross_market_units"] = round(ou, 3)
                if ou >= 0.4:
                    comp["cross_market"] = COMPONENT_MAX["cross_market"]
                    flags.append("cross_market_confirm")
                    steps.append(f"The {'spread' if other == 'spreads' else 'moneyline'} moved the same way.")
                elif ou <= -0.4:
                    ev["cross_market_conflict"] = True
                    steps.append(f"Caution: the {'spread' if other == 'spreads' else 'moneyline'} moved the OTHER way.")

        raw = min(100.0, sum(comp.values()))
        if raw < MIN_EMIT:
            return None
        mult = 1.0
        if self.reliability and flags:
            ms = [self.reliability(self.spec.key, "pinnacle", f) for f in flags]
            mult = sum(ms) / len(ms)
        score = _clamp(raw * mult, 0, 100)
        ev.update({"components": {k: round(v, 1) for k, v in comp.items()}, "raw": round(raw, 1), "reliability_multiplier": round(mult, 3), "flags": flags,
                   "flag_text": {f: FLAG_TEXT.get(f, f) for f in flags}})
        tier = tier_for(score)
        steps.append(f"Movement score: {score:.0f}/100 ({tier}), raw {raw:.0f} x reliability {mult:.2f}. This is a descriptive score, not a win probability.")
        try:
            ev["story"] = self._story(market, side, pin, latest, score, tier, now, hours_to_start, net_units, flags, snaps)
        except Exception:   # the story is a courtesy; never lose the signal over it
            ev["story"] = None
        return Signal(
            family="pinnacle", type="psr", sport=self.spec.key, event_id=event.id, market=market, side=side, point=latest.point,
            strength=score / 100.0, score=score, tier=tier, evidence=ev, explanation=steps, fired_at=now,
        )

    # ------------------------------------------------------------------ the story (odds-movement read-out)
    def _story(self, market: str, side: str, pin, latest, score: float, tier: str, now: datetime, hours_to_start: float,
               net_units: float, flags: List[str], snaps: List[Snapshot]) -> Dict[str, Any]:
        """Reads the Pinnacle odds path the way a bettor reads an odds-movement chart."""
        path = [{"ts": t.isoformat(), "source_ts": src.isoformat() if src else None, "american": fmt_american(dec), "decimal": dec, "point": pt, "fair": round(f, 4)} for (t, f, pt, dec, src) in pin]
        units = [0.0] + [self._units(market, side, pin[i], pin[i + 1]) for i in range(len(pin) - 1)]
        moved = [u for u in units[1:] if abs(u) > 0.05]
        reversals = sum(1 for u in moved if u < 0)
        distinct_updates = sum(1 for i in range(1, len(pin)) if abs(pin[i][3] - pin[i - 1][3]) > 1e-9 or pin[i][2] != pin[i - 1][2])
        # turning points: open, every change of direction that mattered, now
        way = [0]
        direction = 0
        for i in range(1, len(pin)):
            u = units[i]
            if abs(u) <= 0.05:
                continue
            d = 1 if u > 0 else -1
            if direction and d != direction:
                way.append(i - 1)
            direction = d
        if len(pin) > 1:
            way.append(len(pin) - 1)
        way = sorted(set(way))
        # a clean one-directional path has no turning points; show its biggest intermediate steps instead (-128 -> -163 -> -178 -> -186)
        if len(way) < 4 and len(pin) >= 4:
            extra = sorted(range(1, len(pin) - 1), key=lambda i: -abs(units[i]))[: 4 - len(way)]
            way = sorted(set(way) | {i for i in extra if abs(units[i]) > 0.05})
        fmt = lambda i: (f"{pin[i][2]:+g} " if market == "spreads" and pin[i][2] is not None else (f"{pin[i][2]:g} " if market == "totals" and pin[i][2] is not None else "")) + fmt_american(pin[i][3])
        path_text = " → ".join(fmt(i) for i in way) if pin else ""
        # the big move and whether it held
        big_i = max(range(1, len(units)), key=lambda i: units[i], default=None)
        held = None
        gave_back = 0.0
        if big_i is not None and units[big_i] > 0.3:
            after = units[big_i + 1:]
            if after:                                   # only judge "held" once there is a snapshot after the move
                gave_back = -sum(u for u in after if u < 0)
                held = gave_back <= 0.4 * units[big_i]
        late_units = sum(units[-3:]) if len(units) >= 4 else 0.0
        late = late_units >= 0.3 and hours_to_start <= 12
        # quote age on the PROVIDER's clock (never the read time)
        age_min = None
        quote_status = "unknown"
        try:
            src = latest.pinnacle.source_ts
            if src is not None:
                age_min = max(0.0, (now - src).total_seconds() / 60.0)
                quote_status = "fresh" if age_min <= STALE_QUOTE_MIN else "stale"
        except Exception:
            age_min = None
        # observation interval and polling gaps (a 30-minute poll cannot establish minute-level timing)
        interval_min = ((pin[-1][0] - pin[0][0]).total_seconds() / 60.0) if len(pin) >= 2 else 0.0
        gaps = [(pin[i][0] - pin[i - 1][0]).total_seconds() / 60.0 for i in range(1, len(pin))]
        max_gap = max(gaps) if gaps else None
        # chart quality
        consistency = (sum(1 for u in moved if u > 0) / len(moved)) if moved else 0.0
        if net_units <= 0.1:
            cq, cq_txt = "Flat", "no real movement: the score comes from Pinnacle's lean vs the soft books, not from a move"
        elif net_units >= 1.2 and consistency >= 0.85 and len(moved) >= 2 and (held is not False):
            cq, cq_txt = "Excellent", "large, sustained, one-directional move"
        elif big_i is not None and units[big_i] >= 0.8 and held and reversals <= 1:
            cq, cq_txt = "Very good", "one sharp repricing that held instead of snapping back"
        elif net_units >= 0.8 and len(moved) < 2:
            cq, cq_txt = "Good", "one clean repricing; too few snapshots yet to call it sustained"
        elif net_units >= 0.6 and consistency >= 0.7:
            cq, cq_txt = "Good", "steady grind toward the side with little pushback"
        elif reversals >= 2 or consistency < 0.6:
            cq, cq_txt = "Mixed", f"not one-directional: {reversals} reversal{'s' if reversals != 1 else ''} on the way"
        else:
            cq, cq_txt = "Modest", "a real but small move"
        # narrative, in the bettor's own units (American odds); observations only, no causes
        bits: List[str] = []
        if len(pin) >= 2:
            bits.append(f"Pinnacle shows {side} moving from {path_text}.")
            if held is True:
                bits.append("It holds there instead of snapping back.")
            elif held is False and big_i is not None:
                bits.append(f"It gave a chunk of the move back afterwards ({gave_back:.1f} of {units[big_i]:.1f} big-move units).")
            elif big_i is not None and units[big_i] > 0.3:
                bits.append("The move is fresh; whether it holds or snaps back shows up on the next scan.")
            if reversals == 0 and len(moved) >= 2:
                bits.append("Every update went the same way, with no meaningful reversal.")
            elif reversals >= 2:
                bits.append(f"The chart is not strongly one-directional: {reversals} reversals before the latest move.")
            if late:
                bits.append(f"The late move ({fmt_american(pin[-1][3])} with {hours_to_start:.1f}h to go) is in {side}'s favour.")
            if max_gap is not None and max_gap >= 120:
                bits.append(f"Observations are {max_gap:.0f} minutes apart at the widest gap, so the exact timing inside that gap is unknown.")
        else:
            bits.append(f"Only one Pinnacle price so far ({fmt_american(pin[0][3]) if pin else 'n/a'}); the path fills in as scans continue.")
        if age_min is not None:
            if age_min > STALE_QUOTE_MIN and hours_to_start < 24:
                bits.append(f"Caution: Pinnacle's latest quote is {age_min:.0f} min old on Pinnacle's clock, so the displayed price may lag the market.")
            else:
                bits.append(f"Pinnacle's quote is fresh ({age_min:.0f} min old on Pinnacle's clock), so the displayed number matches the chart.")
        bucket_ok = score >= 85
        return {
            "path": path, "path_text": path_text, "reversals": reversals, "held": held, "consistency": round(consistency, 2), "late_move": late,
            "quote_age_min": (round(age_min, 1) if age_min is not None else None), "quote_status": quote_status,
            "observation_interval_min": round(interval_min, 1), "distinct_updates": distinct_updates, "max_gap_min": (round(max_gap, 1) if max_gap is not None else None),
            "chart_quality": cq, "chart_quality_text": cq_txt,
            "verdict": verdict_for(score), "rating": round(score), "tier": tier, "bucket_ok": bucket_ok,
            "bucket_text": ("This qualifies for the 85+ bucket." if bucket_ok else f"Below the 85+ bucket by {85 - score:.0f}."),
            "narrative": " ".join(bits), "now_american": fmt_american(pin[-1][3]) if pin else None, "open_american": fmt_american(pin[0][3]) if pin else None,
            "first_observed_label": "First observed",
        }
