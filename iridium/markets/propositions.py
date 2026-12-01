"""
Canonical propositions: the exact statement a prop price is a bet on.

A sportsbook writes "Over 1.5 touchdowns"; Kalshi writes "2+ touchdowns"; another book writes "Anytime touchdown: Yes".
Two prices can only be compared when they are bets on the SAME statement, so every prop row and every venue contract
is reduced to one:

    (event_id, player_id, stat, period, comparator, threshold)        key: prop|{event}|{player}|{stat}|{period}|{op}|{k}

For a stat that only takes whole numbers (touchdowns, receptions, yards, points ...):

    Over x.5            ->  >= ceil(x.5)            Over 1.5 touchdowns  = ">= 2"  = Kalshi "2+"
    Under x.5           ->  <= floor(x.5)           Under 1.5            = "<= 1"  (NOT the ">= 2" rung: it is its complement)
    Yes (anytime ...)   ->  >= 1                    No -> <= 0
    Kalshi "at least N" ->  >= N                    Kalshi "above X" -> > X  -> >= floor(X) + 1
    Over 2 (whole line) ->  over_push|2             a result of exactly 2 is a PUSH at the sportsbook, so it is the same
                                                    as no Kalshi rung: `compare()` says "push state differs"

A scalar ("escalator") contract pays in proportion to the result and an exact / band ("precise") contract pays inside a
range: their comparators are "scalar" and "band", and they are never matched to an over/under.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

# stats measured on a continuous scale: a half-line has no whole-number meaning there
CONTINUOUS_STATS = {"FPTS", "TOI", "MIN", "FSP"}
OPS = (">=", "<=", "over_push", "under_push", ">", "<", "scalar", "band")


@dataclass(frozen=True)
class Proposition:
    event_id: str
    player_id: str
    stat: str
    period: str
    op: str
    k: float
    push_at: Optional[float] = None       # the result that is a push (a whole-number sportsbook line); None when every result decides the bet

    @property
    def key(self) -> str:
        return f"prop|{self.event_id}|{self.player_id}|{self.stat}|{self.period}|{self.op}|{self.k:g}"


def from_quote(event_id: str, player_id: str, stat: str, period: str, outcome: str, point: Optional[float]) -> Optional[Proposition]:
    """The proposition behind one sportsbook / feed outcome. Yes/No outcomes carry no point: Yes = at least one."""
    outcome = str(outcome).lower()
    period = period or "full_game"
    if outcome in ("yes", "no"):
        if point is None:
            return Proposition(event_id, player_id, stat, period, ">=", 1) if outcome == "yes" else Proposition(event_id, player_id, stat, period, "<=", 0)
        outcome = "over" if outcome == "yes" else "under"       # a Yes/No market with a line ("2+ touchdowns: Yes" quoted as point 1.5)
    if point is None or outcome not in ("over", "under"):
        return None
    x = float(point)
    if stat in CONTINUOUS_STATS:
        return Proposition(event_id, player_id, stat, period, ">" if outcome == "over" else "<", x)
    if abs(x - round(x)) < 1e-9:                                # a whole-number line: exactly x is a push
        return Proposition(event_id, player_id, stat, period, "over_push" if outcome == "over" else "under_push", round(x), push_at=round(x))
    return Proposition(event_id, player_id, stat, period, ">=", math.ceil(x)) if outcome == "over" else Proposition(event_id, player_id, stat, period, "<=", math.floor(x))


def from_text(comparator: str, value: float) -> Tuple[str, float]:
    """(op, k) for a venue's wording on a whole-number stat: "at least 2" -> (">=", 2); "above 1.5" -> (">=", 2); "above 2" -> (">=", 3)."""
    c = comparator.strip().lower()
    v = float(value)
    if c in ("at least", "or more", ">=", "greater_or_equal", "+"):
        return ">=", math.ceil(v)
    if c in ("above", "more than", "over", ">", "greater"):
        return ">=", math.floor(v) + 1
    if c in ("at most", "or fewer", "<=", "less_or_equal"):
        return "<=", math.floor(v)
    if c in ("below", "fewer than", "under", "<", "less"):
        return "<=", math.ceil(v) - 1
    if c in ("exactly", "between", "band"):
        return "band", v
    raise ValueError(f"unknown comparator {comparator!r}")


def compare(a: Proposition, b: Proposition) -> Tuple[bool, List[str]]:
    """Are these the same statement? (same, differences). The rule-level comparison (who settles it, what a DNP does)
    is separate: markets/registry.py."""
    diffs: List[str] = []
    if "scalar" in (a.op, b.op) and a.op != b.op:
        return False, ["a scalar contract pays in proportion to the result; it is never the same as an over/under"]
    if "band" in (a.op, b.op) and a.op != b.op:
        return False, ["an exact or band contract pays inside a range; it is never the same as an over/under"]
    if a.event_id != b.event_id:
        diffs.append("different game")
    if a.player_id != b.player_id:
        diffs.append("different player")
    if a.stat != b.stat:
        diffs.append("different stat")
    if a.period != b.period:
        diffs.append("different period")
    if diffs:
        return False, diffs
    if a.key == b.key:
        return True, []
    push = a if a.push_at is not None else (b if b.push_at is not None else None)
    other = b if push is a else a
    if push is not None and other.push_at is None:
        # Over 2 with a push at 2 against ">= 2" or ">= 3": the same direction, but one result is settled differently
        same_direction = (push.op == "over_push" and other.op == ">=" and other.k in (push.k, push.k + 1)) or (push.op == "under_push" and other.op == "<=" and other.k in (push.k, push.k - 1))
        if same_direction:
            return False, [f"push state differs (a result of exactly {push.push_at:g} is a push at the sportsbook and decides the other contract)"]
    if a.op == b.op:
        return False, [f"different line ({a.k:g} vs {b.k:g})"]
    return False, [f"different proposition ({a.op} {a.k:g} vs {b.op} {b.k:g})"]


def contract(venue: str, prop: Proposition, event: Any, contract_id: Optional[str] = None):
    """A markets.contracts.Contract for a prop, so `equivalent()` can compare a book line with a venue rung."""
    from .contracts import TIE_NA, TIE_PUSH, Contract
    return Contract(venue, contract_id, prop.event_id, getattr(event, "sport", ""), getattr(event, "league", None), getattr(event, "home", ""), getattr(event, "away", ""),
                    getattr(event, "commence", None), getattr(event, "game_number", None), "prop", f"{prop.player_id} {prop.stat} {prop.op} {prop.k:g}", None, prop.period,
                    TIE_PUSH if prop.push_at is not None else TIE_NA, True, "official statistics", None, False, prop=prop)


# ----------------------------------------------------------------------------- Kalshi's own market rows (personal mode)
_N_PLUS = re.compile(r"^(?P<who>.+?):\s*(?P<n>\d+(?:\.\d+)?)\+\s*$")
_RULE = re.compile(r"records?\s+(?P<cmp>at least|more than|above|exactly|at most|fewer than|below)\s+(?P<n>\d+(?:\.\d+)?)", re.I)
TEAM_ENTITY = re.compile(r"\b(d/st|dst|defense|defence|special teams)\b", re.I)


def kalshi_market(m: Dict[str, Any]) -> Dict[str, Any]:
    """One Kalshi player-stat market -> {participant, entity, series, stat, op, k, protected, ticker}. The stat and the
    "Protected" flag come from the series (markets/registry.py); the threshold from the strike fields, the "N+" label
    or the rule text. A D/ST or team-defence entry is entity "team", never a player."""
    from .registry import kalshi_series
    ticker = str(m.get("ticker") or "")
    series = str(m.get("series_ticker") or ticker.split("-")[0])
    info = kalshi_series(series) or {}
    label = str(m.get("yes_sub_title") or m.get("title") or "")
    who, op, k = label.split(":")[0].strip(), None, None
    hit = _N_PLUS.match(label)
    if hit:
        who, (op, k) = hit.group("who").strip(), from_text("at least", float(hit.group("n")))
    rule = _RULE.search(str(m.get("rules_primary") or ""))
    if op is None and rule:
        op, k = from_text(rule.group("cmp"), float(rule.group("n")))
    if op is None and m.get("floor_strike") is not None:
        op, k = from_text(str(m.get("strike_type") or "greater_or_equal"), float(m["floor_strike"]))
    comparator = info.get("comparator") or "threshold"
    if comparator in ("scalar", "band"):
        op, k = comparator, (k if k is not None else 0)
    return {"participant": who, "entity": "team" if TEAM_ENTITY.search(who) else "player", "series": series, "stat": info.get("stat"), "op": op, "k": k,
            "protected": bool(info.get("protected")), "ticker": ticker, "event_ticker": m.get("event_ticker"), "known_series": bool(info)}
