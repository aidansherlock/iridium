"""
Player props: the lines and prices behind the Stats tab.

Live:  The Odds API's per-event endpoint (`/sports/{league}/events/{id}/odds`)
       returns player-prop markets (batter_hits, player_points, ...). Each
       market costs one credit per region, so props are fetched on demand,
       one click per game, with the cost shown first: and cached.
Demo:  lines are set from each player's median and priced like a real
       market (-105 to -125, a couple of books off by half a point).

Output shape (one row per player per market):
  {"player", "stat", "market", "line", "over": [{book,name,decimal,american,line,source_ts,captured_ts}], "under": [...],
   "best_over": {...}, "best_under": {...}, "books": n}

Clocks on every quote (ISO strings, UTC):
  source_ts    the book's own last-update time: market level, else bookmaker level, else None (the feed gave no clock).
  captured_ts  when Iridium fetched it.
A quote with no source clock is never treated as fresh: `annotate_freshness` marks it "unknown" (markets.view rules).
"""
from __future__ import annotations

import random
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core.odds import decimal_to_american
from ..markets import book_name
from ..models import Event, Quote, parse_iso, utcnow
from .profile import TeamProfile
from .windows import DEFAULT_PROP_MARKETS, PROP_MARKETS, default_line

PROP_REGIONS = "us"      # props are a US-book product; one region keeps the credit cost = number of markets


def cost_estimate(sport: str, markets: Optional[List[str]] = None) -> int:
    return len(markets or DEFAULT_PROP_MARKETS.get(sport, []))


def _clock(raw: Any, fallback: Optional[str]) -> Optional[str]:
    """A provider last_update as a UTC ISO string; missing or unparseable -> the fallback (never our own clock)."""
    if not raw:
        return fallback
    try:
        return parse_iso(str(raw)).isoformat()
    except ValueError:
        return fallback


def parse_event_props(data: Dict[str, Any], sport: str, captured: Optional[datetime] = None) -> Dict[str, List[Dict[str, Any]]]:
    """The Odds API event-odds JSON -> {market_key: rows}. Player-prop outcomes carry the player in `description`.
    Each quote keeps the book's clock (market last_update, else bookmaker last_update) and our capture time."""
    stat_map = PROP_MARKETS.get(sport, {})
    cap = (captured or utcnow()).isoformat()
    rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for bm in data.get("bookmakers") or []:
        book = bm.get("key")
        bts = _clock(bm.get("last_update"), None)
        for m in bm.get("markets") or []:
            mk = m.get("key")
            if mk not in stat_map:
                continue
            mts = _clock(m.get("last_update"), bts)
            for o in m.get("outcomes") or []:
                player = o.get("description") or o.get("participant")
                side = str(o.get("name", "")).lower()
                if not player or side not in ("over", "under"):
                    continue
                try:
                    price = float(o["price"])
                    point = float(o["point"]) if o.get("point") is not None else None
                except (KeyError, TypeError, ValueError):
                    continue
                if price <= 1.0 or point is None:
                    continue
                r = rows.setdefault(mk, {}).setdefault(player, {"player": player, "stat": stat_map[mk], "market": mk, "line": None, "over": [], "under": [], "lines": {}})
                r[side].append({"book": book, "name": book_name(book), "decimal": price, "american": decimal_to_american(price), "line": point,
                                "source_ts": mts, "captured_ts": cap})
                r["lines"][point] = r["lines"].get(point, 0) + 1
    out: Dict[str, List[Dict[str, Any]]] = {}
    for mk, by_player in rows.items():
        out[mk] = [_finish(r) for r in by_player.values()]
        out[mk].sort(key=lambda r: r["player"])
    return out


def _no_vig_gap(sides: Dict[str, float]) -> float:
    """|no-vig Over probability - 0.5| for one book at one line, rounded so mirror-image prices tie exactly."""
    io, iu = 1.0 / sides["over"], 1.0 / sides["under"]
    return round(abs(io / (io + iu) - 0.5), 9)


def consensus_line(r: Dict[str, Any]) -> Optional[float]:
    """The line shown first for a player (IRI-20 ladder rule): one book, one vote.
    A book quoting one line votes that line. A book quoting several lines (a ladder) votes only for its closest-to-even
    rung: among its two-sided lines, the smallest |no-vig Over - 0.5|, ties to the lower line; with no two-sided rung it
    does not vote. Most votes wins; ties go to the most books quoting the line at all, then the lower line.
    If no book votes, every quoted line ties at zero votes and the same tie-breaks apply.
    The vote only picks the line; it never changes or merges a price."""
    by_book: Dict[Any, Dict[float, Dict[str, float]]] = {}
    for side in ("over", "under"):
        for q in r.get(side) or []:
            if q.get("line") is None:
                continue
            s = by_book.setdefault(q["book"], {}).setdefault(q["line"], {})
            s[side] = max(s.get(side, 0.0), q["decimal"])     # a repeated quote for the same book, line and side: its best price
    if not by_book:
        return None
    votes: Dict[float, int] = {}
    quoting: Dict[float, int] = {}
    for lines in by_book.values():
        for ln in lines:
            quoting[ln] = quoting.get(ln, 0) + 1
        if len(lines) == 1:
            vote: Optional[float] = next(iter(lines))
        else:
            two = [(_no_vig_gap(s), ln) for ln, s in lines.items() if "over" in s and "under" in s]
            vote = min(two)[1] if two else None
        if vote is not None:
            votes[vote] = votes.get(vote, 0) + 1
    return max(quoting, key=lambda ln: (votes.get(ln, 0), quoting[ln], -ln))


def _finish(r: Dict[str, Any]) -> Dict[str, Any]:
    # consensus line = one book one vote (consensus_line); prices are compared at that line, other lines are kept as alternates
    line = consensus_line(r)
    r["line"] = line
    alts: Dict[float, Dict[str, Any]] = {}
    for side in ("over", "under"):
        at_line = [q for q in r[side] if q["line"] == line]
        at_line.sort(key=lambda q: -q["decimal"])
        for q in r[side]:
            if q["line"] != line:
                a = alts.setdefault(q["line"], {"line": q["line"], "best_over": None, "best_under": None, "over": [], "under": []})
                a[side].append(q)        # every book's quote at this alternate line, so a comparison never borrows another line's price
                if a["best_" + side] is None or q["decimal"] > a["best_" + side]["decimal"]:
                    a["best_" + side] = q
        r[side] = at_line
        r["best_" + side] = at_line[0] if at_line else None
    for a in alts.values():
        for side in ("over", "under"):
            a[side].sort(key=lambda q: -q["decimal"])
    r["alts"] = [alts[k] for k in sorted(alts)]
    r["books"] = len({q["book"] for q in r["over"] + r["under"]})
    r.pop("lines", None)
    return r


def demo_props(event: Event, home: TeamProfile, away: TeamProfile, seed: int = 7) -> Dict[str, List[Dict[str, Any]]]:
    # generated prices carry no book clock, so they always read as freshness "unknown", never fresh
    clocks = {"source_ts": None, "captured_ts": utcnow().isoformat()}
    rng = random.Random(seed + sum(ord(c) for c in event.id))
    stat_map = PROP_MARKETS.get(event.sport, {})
    books = ["draftkings", "fanduel", "betmgm", "williamhill_us", "betrivers"]
    out: Dict[str, List[Dict[str, Any]]] = {}
    for mk in DEFAULT_PROP_MARKETS.get(event.sport, []):
        stat = stat_map.get(mk)
        if not stat:
            continue
        rows: List[Dict[str, Any]] = []
        for prof in (home, away):
            for player, logs in prof.player_logs.items():
                vals = [g.stats[stat] for g in sorted(logs, key=lambda g: g.when) if stat in g.stats]
                if len(vals) < 5:
                    continue
                line = default_line(vals, stat)
                if line is None:
                    continue
                if stat in ("HR", "SB", "G", "A", "TD", "PASS_TD", "INT", "PPP") and line > 0.5 and rng.random() < 0.6:
                    line = 0.5
                r = {"player": player, "stat": stat, "market": mk, "line": line, "over": [], "under": [], "lines": {}}
                # price around the empirical hit rate, then let books disagree a little
                hits = sum(1 for v in vals[-20:] if v > line)
                dec = sum(1 for v in vals[-20:] if v != line) or 1
                p_over = min(0.7, max(0.3, hits / dec))
                for b in books:
                    if rng.random() < 0.15:
                        continue
                    po = min(0.62, max(0.38, p_over + rng.gauss(0, 0.02)))
                    hold = rng.uniform(0.04, 0.07)
                    over_dec = 1.0 / (po * (1 + hold)) if po else 1.9
                    under_dec = 1.0 / ((1 - po) * (1 + hold))
                    r["over"].append({"book": b, "name": book_name(b), "decimal": round(over_dec, 3), "american": decimal_to_american(over_dec), "line": line, **clocks})
                    r["under"].append({"book": b, "name": book_name(b), "decimal": round(under_dec, 3), "american": decimal_to_american(under_dec), "line": line, **clocks})
                    r["lines"][line] = r["lines"].get(line, 0) + 1
                # a couple of books post an alternate line half a point away, priced accordingly
                for b in books[:2]:
                    if rng.random() < 0.6:
                        alt = line + (1.0 if rng.random() < 0.5 else -1.0)
                        if alt < 0.5:
                            continue
                        shift = 0.18 if alt > line else -0.18
                        po = min(0.85, max(0.15, p_over - shift))
                        r["over"].append({"book": b, "name": book_name(b), "decimal": round(1 / (po * 1.05), 3), "american": decimal_to_american(1 / (po * 1.05)), "line": alt, **clocks})
                        r["under"].append({"book": b, "name": book_name(b), "decimal": round(1 / ((1 - po) * 1.05), 3), "american": decimal_to_american(1 / ((1 - po) * 1.05)), "line": alt, **clocks})
                        r["lines"][alt] = r["lines"].get(alt, 0) + 1
                if r["over"]:
                    rows.append(_finish(r))
        if rows:
            out[mk] = rows
    return out


def _quotes(props: Dict[str, List[Dict[str, Any]]]):
    """Every distinct quote dict in a props map (main-line sides, then alternate-line bests)."""
    for rows in (props or {}).values():
        for r in rows:
            for side in ("over", "under"):
                for q in r.get(side) or []:
                    yield q
            for a in r.get("alts") or []:
                seen = set()
                for side in ("over", "under", "best_over", "best_under"):
                    for q in (a.get(side) or []) if side in ("over", "under") else ([a[side]] if a.get(side) else []):
                        if id(q) not in seen:
                            seen.add(id(q))
                            yield q


def summarize(props: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Row count plus the span of book clocks, so a summary never implies the prices are as new as the fetch."""
    n = sum(len(v) for v in props.values())
    clocks = [q.get("source_ts") for q in _quotes(props)]
    known = sorted(parse_iso(c) for c in clocks if c)
    return {"market_keys": list(props.keys()), "rows": n,
            "source_oldest": known[0].isoformat() if known else None, "source_newest": known[-1].isoformat() if known else None,
            "quotes_without_source": sum(1 for c in clocks if not c)}


def props_payload(props: Dict[str, List[Dict[str, Any]]], source: str, cost: int = 0, fetched: Optional[datetime] = None) -> Dict[str, Any]:
    return {"fetched": (fetched or utcnow()).isoformat(), "source": source, "cost": cost, "markets": props, **summarize(props)}


def _dt(v: Any) -> Optional[datetime]:
    if not v:
        return None
    try:
        return parse_iso(str(v))
    except ValueError:
        return None


def quote_freshness(q: Dict[str, Any], now: datetime, settings, minutes_to_start: Optional[float]) -> Dict[str, Any]:
    """markets.view.freshness for one prop quote dict (same limits as game markets): no source clock -> "unknown"."""
    from ..markets import view as mview
    qq = Quote(str(q.get("book") or ""), "prop", "", float(q.get("decimal") or 2.0), q.get("line"),
               _dt(q.get("source_ts")), _dt(q.get("captured_ts")), "open", "feed")
    out = mview.freshness(qq, now, settings, minutes_to_start)
    out["source_ts"], out["captured_ts"] = q.get("source_ts"), q.get("captured_ts")
    return out


USABLE_STATUS = "fresh"      # same rule as game markets (markets.bridge.usable): only a fresh quote can be the Best Price

_STATUS_TEXT = {"stale": "stale", "expired": "expired", "unknown": "unknown book time", "unverified": "unverified", "suspended": "suspended"}


def _why_not(q: Dict[str, Any]) -> str:
    f = q.get("freshness") or {}
    if f.get("clock_error"):
        return "clock error"
    return _STATUS_TEXT.get(str(f.get("status")), str(f.get("status") or "unknown"))


_KEY = ("quote_id", "book", "line", "decimal", "source_ts", "captured_ts")


def _at(q: Dict[str, Any], line: Any) -> bool:
    """True only when the quote is at exactly `line` (same tolerance as windows._at_line). No line on either side: False."""
    try:
        return q.get("line") is not None and line is not None and abs(float(q["line"]) - float(line)) < 1e-9
    except (TypeError, ValueError):
        return False


def _same(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """The same quote, even when a cached payload holds the best as a separate copy of the list item."""
    return a is b or all(a.get(k) == b.get(k) for k in _KEY)


def annotate_freshness(props: Dict[str, List[Dict[str, Any]]], now: datetime, settings, minutes_to_start: Optional[float]) -> Dict[str, List[Dict[str, Any]]]:
    """Adds `freshness` to every quote, computed at READ time so a cached payload ages honestly, then re-picks the Best
    Price per line and side from the full per-book list. Best Price = the best-paying USABLE quote at that exact line,
    usable meaning freshness status "fresh" (markets.bridge.usable): a stale, expired, unknown-clock (incl. no book clock),
    clock-error, unverified or suspended quote is never the Best Price. A better-paying quote that was passed over is
    listed in `best_skipped` with its status; if no usable quote exists, best_<side> is None and `best_note[side]` says
    why. Exact line: only quotes whose own `line` equals the holder's line compete; a quote at another line is never
    that line's Best Price. Every quote stays in the per-book lists with its own freshness."""
    for rows in (props or {}).values():
        for r in rows:
            holders = [r] + list(r.get("alts") or [])
            for h in holders:            # a quote held only as best (no per-book list) still competes
                for side in ("over", "under"):
                    b = h.get("best_" + side)
                    if b is not None and not any(_same(q, b) for q in (h.get(side) or [])):
                        h.setdefault(side, []).append(b)
            qs = [q for h in holders for k in ("over", "under") for q in (h.get(k) or [])]
            for q in qs:
                q["freshness"] = quote_freshness(q, now, settings, minutes_to_start)
            for h in holders:
                h["best_skipped"], h["best_note"] = [], {}
                for side in ("over", "under"):
                    # exact-line guard: a quote at another line (hand-built or legacy payload) never competes here
                    ranked = sorted((q for q in (h.get(side) or []) if _at(q, h.get("line"))), key=lambda q: -float(q.get("decimal") or 0))
                    best = next((q for q in ranked if q["freshness"].get("status") == USABLE_STATUS), None)
                    h["best_" + side] = best
                    for q in ranked:
                        if q is best:
                            break
                        h["best_skipped"].append({"side": side, "book": q.get("book"), "quote_id": q.get("quote_id"), "status": q["freshness"].get("status"),
                                                  "clock_error": q["freshness"].get("clock_error"), "reason": _why_not(q)})
                    if best is None and ranked:
                        why = sorted({_why_not(q) for q in ranked})
                        h["best_note"][side] = f"No current price at this line: every {side} quote is {' or '.join(why)}."
                    elif best is None and h.get(side):
                        h["best_note"][side] = f"No {side} quote at exactly this line. No Best Price is marked."
    return props
