"""
The props board for one game: everything the Research screen shows about its player props, computed on the server so
the page only draws.

  ou       Over/Under props: per player, the line, both sides per book (or "Under not offered"), each price with the
           book's clock, our capture clock and a freshness status; the best FRESH price per side; hit rates as counts.
  yesno    Yes/No props: per player, Yes and No per book (or "No side not offered at <venue>"), the fee-adjusted price at
           a prediction market, the settlement rule id for every entry, what settles differently from a sportsbook, and,
           with PROP_PRICING=display, a model row (venue price, fair probability with its source, edge in points).
  grades   what has been graded after the game: result, value, source and version, the rule applied, or "pending" and why.
  bets     the user's own prop bets on this game with Bet CLV at the same line (or the reason there is none).

Hit rates are always a count: {"k": 4, "n": 12}, never a bare percentage. When the game logs are not available in
this build the board says why instead of showing a rate. Nothing here sizes a bet.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core.odds import decimal_to_american
from ..data.players import match_player
from ..data.store import Store
from ..markets import book_name
from ..models import utcnow
from . import proppipe as pp

WINDOWS = (("L5", 5), ("L10", 10), ("L20", 20))


def _logs(store: Store, settings: Any, last_scan: Any, ev: Any) -> Dict[str, Any]:
    from ..stats.windows import profile_lookup
    out: Dict[str, Any] = {"players": {}, "season_start": None, "notes": []}
    for team in (ev.home, ev.away):
        try:
            prof, _opp, _eid = profile_lookup(store, settings, last_scan, ev.sport, team, ev.id)
        except Exception:                       # noqa: BLE001  no cached profile is an answer, not an error
            prof = None
        if prof is None:
            continue
        out["season_start"] = out["season_start"] or prof.season_start
        out["notes"] += [n for n in (prof.notes or []) if n not in out["notes"]]
        for name, games in prof.player_logs.items():
            out["players"][name] = sorted(games, key=lambda g: g.when)
    return out


def hit_rates(logs: Dict[str, Any], player: str, stat: str, line: Optional[float], at_least: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Counts over the line (or at/above a threshold) in the last 5, 10 and 20 games and this season, plus a game-by-game
    strip. A push is left out of the count. None when the player has no game log for this stat."""
    name, _how = match_player(player, logs["players"].keys())
    if not name:
        return None
    games = [(g.when, float(g.stats[stat])) for g in logs["players"][name] if stat in g.stats and g.stats[stat] is not None]
    if not games or (line is None and at_least is None):
        return None

    def hit(v: float) -> Optional[bool]:
        if at_least is not None:
            return v >= at_least
        return None if line is None or v == line else v > line

    def count(rows: List[Any]) -> Dict[str, int]:
        hs = [hit(v) for _d, v in rows]
        return {"k": sum(1 for h in hs if h is True), "n": sum(1 for h in hs if h is not None)}
    out: Dict[str, Any] = {key: count(games[-n:]) for key, n in WINDOWS}
    if logs["season_start"]:
        out["season"] = count([g for g in games if g[0] >= logs["season_start"]])
    out["strip"] = [{"date": d.isoformat(), "value": v, "hit": hit(v)} for d, v in games[-12:]]
    return out


def _slim(q: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not q:
        return None
    keep = ("book", "name", "decimal", "american", "line", "source_ts", "captured_ts", "verification", "freshness", "price", "fee", "fee_known", "price_after_fee", "decimal_after_fee", "quote_id", "contract_id", "protected")
    out = {k: q[k] for k in keep if k in q}
    out.setdefault("american", decimal_to_american(q["decimal"]))
    out.setdefault("name", book_name(q.get("book") or ""))
    return out


def board(store: Store, settings: Any, last_scan: Any, event_id: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    from ..stats import props as props_mod
    from ..stats.windows import stat_label
    ev = store.get_event(event_id)
    if not ev:
        return {}
    now = now or utcnow()
    mts = (ev.commence - now).total_seconds() / 60.0
    ou = pp.research_markets(store, event_id)
    props_mod.annotate_freshness(ou, now, settings, mts)
    pp.add_fair_prices(ou, settings)
    yn = pp.yesno_markets(store, event_id)
    pp.annotate_yesno(yn, now, settings, mts)
    logs = _logs(store, settings, last_scan, ev)
    gated = next((n for n in logs["notes"] if n.startswith("Not available in this build")), None)
    no_logs = gated or ("No game logs for this game in this data source." if not logs["players"] else None)
    out: Dict[str, Any] = {"event_id": event_id, "sport": ev.sport, "label": "demo" if ev.environment == "demo" else "live", "home": ev.home, "away": ev.away,
                           "commence": ev.commence.isoformat(), "now": now.isoformat(), "pricing": pp.pricing_mode(settings), "coverage": {"hit_rates": no_logs},
                           "ou": [], "yesno": [], "grades": [], "bets": []}
    for mk in sorted(ou):
        rows = []
        for r in ou[mk]:
            # the line shown: the current market line; with no current line (every quote stale, or no book time), the line most
            # books quote, so each price is still listed at its own line with its status. It is then never a Best Price.
            holder, line = r, r.get("line")
            if line is None and r.get("alts"):
                holder = max(r["alts"], key=lambda a: (len({q["book"] for sd in ("over", "under") for q in a.get(sd) or []}), -float(a["line"])))
                line = holder["line"]
            books: Dict[str, Dict[str, Any]] = {}
            for side in ("over", "under"):
                for q in holder.get(side) or []:
                    books.setdefault(q["book"], {"book": q["book"], "name": q["name"], "over": None, "under": None})[side] = _slim(q)
            for b in books.values():
                if b["over"] and not b["under"]:
                    b["under_note"] = f"Under not offered at {b['name']}"
            hit = hit_rates(logs, r["player"], r["stat"], line) if line is not None else None
            alts = [a for a in r.get("alts") or [] if a is not holder]
            rows.append({"player": r["player"], "player_id": r.get("player_id"), "stat": r["stat"], "stat_label": stat_label(ev.sport, r["stat"]), "line": line,
                         "line_current": r.get("line") is not None, "line_note": r.get("line_note"), "books": sorted(books.values(), key=lambda b: b["name"]),
                         "best_over": _slim(holder.get("best_over")), "best_under": _slim(holder.get("best_under")), "fair": holder.get("fair"), "fair_note": holder.get("fair_note"),
                         "edge": holder.get("edge"), "alts": [{"line": a["line"], "best_over": _slim(a.get("best_over")), "best_under": _slim(a.get("best_under")),
                                                              "books": len({q["book"] for sd in ("over", "under") for q in a.get(sd) or []})} for a in alts],
                         "hit": hit, "hit_note": None if hit else (no_logs or "No game log for this player and stat."), "market_key": mk})
        out["ou"].append({"market": mk, "label": stat_label(ev.sport, ou[mk][0]["stat"]) if ou[mk] else mk, "rows": rows})
    for mk in sorted(yn):
        rows = []
        for r in yn[mk]:
            venues: List[Dict[str, Any]] = []
            for b in r["books"]:
                venues.append({**{k: b.get(k) for k in ("book", "name", "class", "no_note", "flags", "protected", "contract_id", "rule_id", "rule_known", "vs_sportsbook", "warning")},
                              "yes": _slim(b["yes"]), "no": _slim(b["no"])})
            hit = hit_rates(logs, r["player"], r["stat"], None, at_least=float(r.get("threshold") or 1)) if r["entity"] == "player" else None
            model = []
            if r.get("fair"):
                for b in r["books"]:
                    if b["class"] == "prediction" and b["yes"]:
                        y = b["yes"]
                        cost = y.get("price_after_fee") if y.get("fee_known") else None
                        model.append({"venue": b["name"], "american": decimal_to_american(y["decimal"]), "price": y["price"], "price_after_fee": cost, "fee_known": bool(y.get("fee_known")),
                                      "fair": r["fair"]["yes"], "source": r["fair"]["source"], "edge_pts": (100.0 * (r["fair"]["yes"] - cost)) if cost is not None else None,
                                      "updated": y.get("source_ts") or y.get("captured_ts"), "status": (y.get("freshness") or {}).get("status")})
            rows.append({"player": r["player"], "player_id": r.get("player_id"), "entity": r["entity"], "stat": r["stat"], "stat_label": stat_label(ev.sport, r["stat"]),
                         "threshold": r.get("threshold"), "prop_key": r.get("prop_key"), "books": venues, "best_yes": _slim(r.get("best_yes")), "best_no": _slim(r.get("best_no")),
                         "fair": r.get("fair"), "fair_note": r.get("fair_note"), "edge": r.get("edge"), "model": model, "field": r.get("field") or [],
                         "hit": hit, "hit_note": None if hit else (no_logs or "No game log for this player and stat."), "market_key": mk})
        out["yesno"].append({"market": mk, "label": stat_label(ev.sport, yn[mk][0]["stat"]) if yn[mk] else mk, "rows": rows})
    out["grades"], out["bets"] = _grades(store, ev), _bets(store, settings, ev)
    from . import propgrade
    out["grading"] = {"available": ev.sport not in propgrade.NO_SOURCE, "note": (f"for this league props stay pending: {propgrade.NO_SOURCE[ev.sport]}" if ev.sport in propgrade.NO_SOURCE
                                                                                else "a Kalshi contract is graded on the stat as of 10:00 AM ET the day after the game")}
    out["counts"] = {"ou_rows": sum(len(m["rows"]) for m in out["ou"]), "yesno_rows": sum(len(m["rows"]) for m in out["yesno"]), "graded": sum(1 for g in out["grades"] if g["grade"] != "pending"),
                     "pending": sum(1 for g in out["grades"] if g["grade"] == "pending")}
    return out


def _grades(store: Store, ev: Any) -> List[Dict[str, Any]]:
    from . import propgrade
    names = {r["id"]: r["display_name"] for r in store.query("SELECT DISTINCT p.id, p.display_name FROM players p JOIN prop_quotes q ON q.player_id=p.id WHERE q.event_id=?", (ev.id,))}
    out = []
    for g in propgrade.grades_for_event(store, ev.id):
        last = g["versions"][-1] if g["versions"] else None
        out.append({"player": names.get(g.get("player_id")) or str(g.get("player_id") or "").split(":")[-1].replace("_", " ").title(), "stat": g.get("stat"), "op": g.get("op"), "k": g.get("k"),
                    "venue": g["venue"], "contract_id": g["contract_id"] or None, "grade": g["grade"], "graded_value": g["graded_value"], "value_version": g["value_version"],
                    "rule_id": g["rule_id"], "note": g["note"], "graded_at": g["graded_at"], "source": last["source"] if last else None, "versions": len(g["versions"])})
    return out


def _bets(store: Store, settings: Any, ev: Any) -> List[Dict[str, Any]]:
    from . import research
    out = []
    for r in store.query("SELECT * FROM journal WHERE market='prop' AND event_id=? ORDER BY id", (ev.id,)):
        row = dict(r)
        clv = research.qualified_close(store, row, float(getattr(settings, "close_window_min", 180.0)), getattr(settings, "devig_method", "power"))
        out.append({"id": row["id"], "player": row.get("prop_player"), "stat": row.get("prop_stat"), "side": row.get("side"), "line": row.get("point"), "odds_decimal": row.get("odds_decimal"),
                    "result": row.get("result"), "clv": {k: clv.get(k) for k in ("status", "clv_points", "close_fair", "taken_implied", "reference_source", "close_ts", "reasons", "note", "beat_close")}})
    return out
