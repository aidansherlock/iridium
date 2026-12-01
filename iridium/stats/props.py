"""
Player props: the lines and prices behind the Stats tab.

Live:  The Odds API's per-event endpoint (`/sports/{league}/events/{id}/odds`)
       returns player-prop markets (batter_hits, player_points, ...). Each
       market costs one credit per region, so every fetch is planned first
       (engine/propcredits.py): a click on one game shows its cost, and an
       automated sweep runs only inside PROP_DAILY_CREDITS.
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
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..core.odds import decimal_to_american
from ..markets import book_name
from ..models import Event, Quote, parse_iso, utcnow
from .profile import TeamProfile
from .windows import DEFAULT_PROP_MARKETS, PROP_MARKETS, default_line

def cost_estimate(sport: str, markets: Optional[List[str]] = None, regions: int = 2) -> int:
    """Credits for one click: markets x regions (PROP_REGIONS, default us,us_ex). The planner (engine/propcredits.py) is the authority."""
    return len(markets or DEFAULT_PROP_MARKETS.get(sport, [])) * regions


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


def _partition_by_line(r: Dict[str, Any], line: Optional[float], over: List[Dict[str, Any]], under: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Split flat over/under lists into the main line holder and alternate-line holders. Best_* here is price-only;
    annotate_freshness re-picks Best Price from usable quotes after freshness is known."""
    r["line"] = line
    alts: Dict[float, Dict[str, Any]] = {}
    for side, qs in (("over", over), ("under", under)):
        at_line: List[Dict[str, Any]] = []
        for q in qs:
            ql = q.get("line")
            if line is not None and ql is not None and abs(float(ql) - float(line)) < 1e-9:
                at_line.append(q)
            elif ql is not None:
                a = alts.setdefault(float(ql), {"line": ql, "best_over": None, "best_under": None, "over": [], "under": []})
                a[side].append(q)
                if a["best_" + side] is None or q["decimal"] > a["best_" + side]["decimal"]:
                    a["best_" + side] = q
            else:
                at_line.append(q)   # no line on the quote: keep on the main list; never a Best Price (exact-line guard)
        at_line.sort(key=lambda q: -q["decimal"])
        r[side] = at_line
        r["best_" + side] = next((q for q in at_line if q.get("line") is not None), None) if line is not None else None
    for a in alts.values():
        for side in ("over", "under"):
            a[side].sort(key=lambda q: -q["decimal"])
    r["alts"] = [alts[k] for k in sorted(alts)]
    r["books"] = len({q["book"] for q in r["over"] + r["under"]})
    r.pop("lines", None)
    r.pop("line_note", None)
    return r


def _finish(r: Dict[str, Any]) -> Dict[str, Any]:
    # Parse-time provisional line from every quote. Freshness is not known yet; annotate_freshness re-chooses the line
    # at read time from usable (fresh) quotes only (IRI-23).
    return _partition_by_line(r, consensus_line(r), list(r.get("over") or []), list(r.get("under") or []))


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


# sport -> (Yes/No market key, the game-log stat it is about, the first-scorer field market, its "no scorer" outcome)
DEMO_YESNO = {"nfl": ("player_anytime_td", "TD", "player_1st_td", "No Touchdown"), "ncaaf": ("player_anytime_td", "TD", "player_1st_td", "No Touchdown"),
              "nhl": ("player_goal_scorer_anytime", "G", "player_goal_scorer_first", "No Goalscorer"), "soccer": ("player_goal_scorer_anytime", "G", "player_first_goal_scorer", "No Goalscorer")}


def demo_yesno_payload(event: Event, home: TeamProfile, away: TeamProfile, captured: datetime, drift: float = 0.0, seed: int = 7) -> Dict[str, Any]:
    """A generated event-odds payload in The Odds API's shape, so demo Yes/No props run through the real parser:
    an "anytime" market (two sportsbooks Yes-only, an exchange quoting both sides, a prediction market quoting Yes and
    No, one player with no No side) and a first-scorer market with its "no scorer" outcome. Prices come from each
    demo player's own game log. `drift` moves the prices a little, so earlier sweeps differ and a line history exists.
    Each market carries a generated book time shortly before `captured`, like the demo's game markets."""
    spec = DEMO_YESNO.get(event.sport)
    if not spec:
        return {"id": event.id, "bookmakers": []}
    any_key, stat, first_key, none_name = spec
    rng = random.Random(seed + sum(ord(c) for c in event.id))
    players = []
    for prof in (home, away):
        for name, logs in prof.player_logs.items():
            vals = [g.stats[stat] for g in logs if stat in g.stats]
            if len(vals) >= 5:
                players.append((name, min(0.85, max(0.04, sum(1 for v in vals if v >= 1) / len(vals) + drift * rng.uniform(-1, 1)))))
    players = sorted(players, key=lambda x: (-x[1], x[0]))[:10]
    if not players:
        return {"id": event.id, "bookmakers": []}

    def stamp(seconds: int) -> str:
        return (captured - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def yes(name: str, p: float, hold: float, no: bool = False) -> List[Dict[str, Any]]:
        rows = [{"name": "Yes", "description": name, "price": round(max(1.02, 1.0 / (p * (1 + hold))), 2)}]
        if no:
            rows.append({"name": "No", "description": name, "price": round(max(1.02, 1.0 / ((1 - p) * (1 + hold))), 2)})
        return rows
    total = sum(p for _n, p in players)
    field = [(n, 0.96 * p / total) for n, p in players] + [(none_name, 0.04)]
    books = [
        {"key": "draftkings", "title": "DraftKings", "markets": [
            {"key": any_key, "last_update": stamp(60), "outcomes": [o for n, p in players for o in yes(n, p, 0.09)]},
            {"key": first_key, "last_update": stamp(60), "outcomes": [o for n, p in field for o in yes(n, p, 0.22)]}]},
        {"key": "fanduel", "title": "FanDuel", "markets": [{"key": any_key, "last_update": stamp(95), "outcomes": [o for n, p in players[:8] for o in yes(n, p, 0.10)]}]},
        {"key": "novig", "title": "Novig", "markets": [{"key": any_key, "last_update": stamp(20), "outcomes": [o for n, p in players[:6] for o in yes(n, p, 0.015, no=True)]}]},
        {"key": "kalshi", "title": "Kalshi", "markets": [{"key": any_key, "last_update": stamp(20),
                                                         "outcomes": [o for i, (n, p) in enumerate(players[:5]) for o in yes(n, p, 0.03, no=(i != 4))]}]},
    ]
    return {"id": event.id, "home_team": event.home, "away_team": event.away, "commence_time": event.commence.isoformat(), "bookmakers": books}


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
               _dt(q.get("source_ts")), _dt(q.get("captured_ts")), str(q.get("status") or "open"), str(q.get("verification") or "feed"))
    out = mview.freshness(qq, now, settings, minutes_to_start)
    out["source_ts"], out["captured_ts"] = q.get("source_ts"), q.get("captured_ts")
    return out


USABLE_STATUS = "fresh"      # same rule as game markets (markets.bridge.usable): only a fresh quote can be the Best Price
                               # and only a fresh quote votes on the consensus line (IRI-23)

_STATUS_TEXT = {"stale": "stale", "expired": "expired", "unknown": "unknown book time", "unverified": "unverified", "suspended": "suspended"}

# IRI-22 / IRI-23: reasons when no usable quote is left to vote a line (order and wording fixed by the rule doc)
_LINE_REASON_ORDER = ("stale", "expired", "unknown", "clock_error", "unverified", "suspended")
_LINE_REASON_TEXT = {"stale": "is stale", "expired": "is expired", "unknown": "has no book time", "clock_error": "has a clock error",
                     "unverified": "is unverified", "suspended": "is suspended"}


def _why_not(q: Dict[str, Any]) -> str:
    f = q.get("freshness") or {}
    if f.get("clock_error"):
        return "clock error"
    return _STATUS_TEXT.get(str(f.get("status")), str(f.get("status") or "unknown"))


def _line_absent_label(qs: List[Dict[str, Any]]) -> str:
    """`No current line. Every quote for this player <reasons>.` with the rule-doc reason order and wording."""
    keys = set()
    for q in qs:
        f = q.get("freshness") or {}
        if f.get("clock_error"):
            keys.add("clock_error")
        else:
            keys.add(str(f.get("status") or "unknown"))
    parts = [_LINE_REASON_TEXT[k] for k in _LINE_REASON_ORDER if k in keys]
    if not parts:
        parts = ["has no book time"]
    txt = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " or " + parts[-1]
    return f"No current line. Every quote for this player {txt}."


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


def _flatten_sides(r: Dict[str, Any]):
    """Every distinct over/under quote on the row (main + alts), preserving object identity. Dedupes a best-only copy."""
    over: List[Dict[str, Any]] = []
    under: List[Dict[str, Any]] = []
    seen = set()
    holders = [r] + list(r.get("alts") or [])
    for h in holders:
        for side in ("over", "under"):
            b = h.get("best_" + side)
            if b is not None and not any(_same(q, b) for q in (h.get(side) or [])):
                h.setdefault(side, []).append(b)
        for side, bucket in (("over", over), ("under", under)):
            for q in h.get(side) or []:
                if id(q) not in seen:
                    seen.add(id(q))
                    bucket.append(q)
    return over, under


def _pick_best(h: Dict[str, Any]) -> None:
    """IRI-18 Best Price at this holder's exact line: best-paying usable quote only."""
    h["best_skipped"], h["best_note"] = [], {}
    for side in ("over", "under"):
        ranked = sorted((q for q in (h.get(side) or []) if _at(q, h.get("line"))), key=lambda q: -float(q.get("decimal") or 0))
        best = next((q for q in ranked if q["freshness"].get("status") == USABLE_STATUS), None)
        h["best_" + side] = best
        for q in ranked:
            if q is best:
                break
            h["best_skipped"].append({"side": side, "book": q.get("book"), "quote_id": q.get("quote_id"), "status": q["freshness"].get("status"),
                                      "clock_error": q["freshness"].get("clock_error"), "reason": _why_not(q)})
        if best is None and ranked:
            # "clock error" alone reads badly after "is"; use the rule-doc phrase (IRI-24)
            why = sorted({_why_not(q) for q in ranked})
            phrases = ["has a clock error" if w == "clock error" else f"is {w}" for w in why]
            h["best_note"][side] = f"No current price at this line: every {side} quote {' or '.join(phrases)}."
        elif best is None and h.get(side):
            h["best_note"][side] = f"No {side} quote at exactly this line. No Best Price is marked."


def annotate_freshness(props: Dict[str, List[Dict[str, Any]]], now: datetime, settings, minutes_to_start: Optional[float]) -> Dict[str, List[Dict[str, Any]]]:
    """Read-time props pass (IRI-23 then IRI-18):
    1. Compute every quote's freshness at `now` (fixture as_of or wall clock).
    2. Drop unusable quotes from the vote; run the IRI-20 ladder rule on usable quotes only; rebuild main/alt holders.
       Unusable quotes never vote and never count as quoting a line. No usable quote -> line None, no Best Price, and
       `line_note` / `best_note` carry the rule-doc label (never fall back to a line from unusable quotes).
    3. Re-pick Best Price per holder/side from usable quotes at that exact line (IRI-18).
    Every quote stays listed at its own exact line with its status."""
    for rows in (props or {}).values():
        for r in rows:
            over, under = _flatten_sides(r)
            qs = over + under
            for q in qs:
                q["freshness"] = quote_freshness(q, now, settings, minutes_to_start)
            usable = {"over": [q for q in over if q.get("line") is not None and q["freshness"].get("status") == USABLE_STATUS],
                      "under": [q for q in under if q.get("line") is not None and q["freshness"].get("status") == USABLE_STATUS]}
            line = consensus_line(usable) if (usable["over"] or usable["under"]) else None
            _partition_by_line(r, line, over, under)
            holders = [r] + list(r.get("alts") or [])
            for h in holders:
                _pick_best(h)
            if line is None:
                label = _line_absent_label(qs) if qs else "No current line. Every quote for this player has no book time."
                r["line_note"] = label
                r["best_over"] = r["best_under"] = None
                r["best_skipped"] = []
                r["best_note"] = {"over": label, "under": label}
    return props
