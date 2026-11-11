"""
Player props: the lines and prices behind the Stats tab.

Live:  The Odds API's per-event endpoint (`/sports/{league}/events/{id}/odds`)
       returns player-prop markets (batter_hits, player_points, ...). Each
       market costs one credit per region, so props are fetched on demand,
       one click per game, with the cost shown first: and cached.
Demo:  lines are set from each player's median and priced like a real
       market (-105 to -125, a couple of books off by half a point).

Output shape (one row per player per market):
  {"player", "stat", "market", "line", "over": [{book,name,decimal,american}], "under": [...],
   "best_over": {...}, "best_under": {...}, "books": n}
"""
from __future__ import annotations

import random
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core.odds import decimal_to_american
from ..markets import book_name
from ..models import Event, utcnow
from .profile import TeamProfile
from .windows import DEFAULT_PROP_MARKETS, PROP_MARKETS, default_line

PROP_REGIONS = "us"      # props are a US-book product; one region keeps the credit cost = number of markets


def cost_estimate(sport: str, markets: Optional[List[str]] = None) -> int:
    return len(markets or DEFAULT_PROP_MARKETS.get(sport, []))


def parse_event_props(data: Dict[str, Any], sport: str) -> Dict[str, List[Dict[str, Any]]]:
    """The Odds API event-odds JSON -> {market_key: rows}. Player-prop outcomes carry the player in `description`."""
    stat_map = PROP_MARKETS.get(sport, {})
    rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for bm in data.get("bookmakers") or []:
        book = bm.get("key")
        for m in bm.get("markets") or []:
            mk = m.get("key")
            if mk not in stat_map:
                continue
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
                r[side].append({"book": book, "name": book_name(book), "decimal": price, "american": decimal_to_american(price), "line": point})
                r["lines"][point] = r["lines"].get(point, 0) + 1
    out: Dict[str, List[Dict[str, Any]]] = {}
    for mk, by_player in rows.items():
        out[mk] = [_finish(r) for r in by_player.values()]
        out[mk].sort(key=lambda r: r["player"])
    return out


def _finish(r: Dict[str, Any]) -> Dict[str, Any]:
    # consensus line = the point most books use; prices are compared at that line, other lines are kept as alternates
    line = max(r["lines"].items(), key=lambda kv: (kv[1], -abs(kv[0])))[0] if r["lines"] else None
    r["line"] = line
    alts: Dict[float, Dict[str, Any]] = {}
    for side in ("over", "under"):
        at_line = [q for q in r[side] if q["line"] == line]
        at_line.sort(key=lambda q: -q["decimal"])
        for q in r[side]:
            if q["line"] != line:
                a = alts.setdefault(q["line"], {"line": q["line"], "best_over": None, "best_under": None})
                if a["best_" + side] is None or q["decimal"] > a["best_" + side]["decimal"]:
                    a["best_" + side] = q
        r[side] = at_line
        r["best_" + side] = at_line[0] if at_line else None
    r["alts"] = [alts[k] for k in sorted(alts)]
    r["books"] = len({q["book"] for q in r["over"] + r["under"]})
    r.pop("lines", None)
    return r


def demo_props(event: Event, home: TeamProfile, away: TeamProfile, seed: int = 7) -> Dict[str, List[Dict[str, Any]]]:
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
                    r["over"].append({"book": b, "name": book_name(b), "decimal": round(over_dec, 3), "american": decimal_to_american(over_dec), "line": line})
                    r["under"].append({"book": b, "name": book_name(b), "decimal": round(under_dec, 3), "american": decimal_to_american(under_dec), "line": line})
                    r["lines"][line] = r["lines"].get(line, 0) + 1
                # a couple of books post an alternate line half a point away, priced accordingly
                for b in books[:2]:
                    if rng.random() < 0.6:
                        alt = line + (1.0 if rng.random() < 0.5 else -1.0)
                        if alt < 0.5:
                            continue
                        shift = 0.18 if alt > line else -0.18
                        po = min(0.85, max(0.15, p_over - shift))
                        r["over"].append({"book": b, "name": book_name(b), "decimal": round(1 / (po * 1.05), 3), "american": decimal_to_american(1 / (po * 1.05)), "line": alt})
                        r["under"].append({"book": b, "name": book_name(b), "decimal": round(1 / ((1 - po) * 1.05), 3), "american": decimal_to_american(1 / ((1 - po) * 1.05)), "line": alt})
                        r["lines"][alt] = r["lines"].get(alt, 0) + 1
                if r["over"]:
                    rows.append(_finish(r))
        if rows:
            out[mk] = rows
    return out


def summarize(props: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    n = sum(len(v) for v in props.values())
    return {"market_keys": list(props.keys()), "rows": n}


def props_payload(props: Dict[str, List[Dict[str, Any]]], source: str, cost: int = 0) -> Dict[str, Any]:
    return {"fetched": utcnow().isoformat(), "source": source, "cost": cost, "markets": props, **summarize(props)}
