"""
Player props in the quote pipeline: every prop price is stored with its clocks, sweep after sweep, in `prop_quotes`.

  parse_rows()        The Odds API event-odds JSON -> one typed row per outcome, each with the BOOK's clock (the market's
                      last_update, else the bookmaker's, else None: never "now") and our capture clock. Nothing is
                      dropped silently: every outcome is a row or is counted under a reason.
  ingest()            rows -> player IDs (data/players.py) -> prop_quotes. Replaying a sweep changes nothing.
  research_markets()  the latest sweep per market in the shape the Research screen already reads; freshness is then
                      computed by stats.props.annotate_freshness with the unchanged markets.view rules.
  history()           open -> each change -> latest, per book.
  prop_bet_clv()      Bet CLV for a journal prop bet: the price taken against the vig-free close AT THE SAME LINE.
  staleness()         measured (capture time - book time), p50 and p90, per book and per market.
  add_fair_prices()   PROP_PRICING=display only: a vig-free probability from the sharpest two-sided source at the same
                      line (Pinnacle, then exchanges, then three or more books), labelled with its source.
                      Display only: no stake, no Kelly size, no decision row, no paper order.

The game-market tables, devig, signals, board and ledger are not touched: props have their own table and reuse
core.devig.devig and markets.view.freshness as they are.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..core.devig import devig
from ..core.odds import decimal_to_american
from ..data.players import Crosswalk, entity_kind
from ..data.store import Store
from ..markets import book_class, book_name
from ..models import Event, parse_iso, utcnow

DFS_BOOKS = {"prizepicks", "underdog", "pick6", "parlayplay", "dabble_us_dfs", "betr_us_dfs", "sleeper"}
PERIOD_SUFFIX = re.compile(r"_(q[1-4]|h[12]|p[1-3]|1st_[1357]_innings)$")
SIDES = ("over", "under", "yes", "no")
OPPOSITE = {"over": "under", "under": "over", "yes": "no", "no": "yes"}


# ----------------------------------------------------------------------------- parse
def split_key(market_key: str) -> Tuple[str, str, bool]:
    """(base key, period, is_alternate): "player_points_alternate" -> ("player_points", "full_game", True); "player_points_q1" -> (..., "q1", False)."""
    key, alt = (market_key[:-len("_alternate")], True) if market_key.endswith("_alternate") else (market_key, False)
    m = PERIOD_SUFFIX.search(key)
    return (key[:m.start()], m.group(1), alt) if m else (key, "full_game", alt)


def _clock(raw: Any, fallback: Optional[str]) -> Optional[str]:
    if not raw:
        return fallback
    try:
        return parse_iso(str(raw)).isoformat()
    except ValueError:
        return fallback


def verification_of(book: str) -> str:
    """A prediction-market or pick'em price through the feed is a displayed price with no size: indicative."""
    return "indicative" if (book_class(book) == "prediction" or book in DFS_BOOKS) else "feed"


def parse_rows(data: Dict[str, Any], sport: str, captured: datetime) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    from ..stats.windows import PROP_MARKETS
    stat_map = PROP_MARKETS.get(sport, {})
    cap = captured.isoformat()
    rows: List[Dict[str, Any]] = []
    dropped: Dict[str, int] = {}

    def drop(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1
    for bm in (data or {}).get("bookmakers") or []:
        book = bm.get("key")
        bts = _clock(bm.get("last_update"), None)
        for m in bm.get("markets") or []:
            mk = str(m.get("key") or "")
            base, period, alt = split_key(mk)
            stat = stat_map.get(mk) or stat_map.get(base + ("" if period == "full_game" else f"_{period}")) or stat_map.get(base)
            mts = _clock(m.get("last_update"), bts)
            for o in m.get("outcomes") or []:
                if stat is None:
                    drop("market_not_mapped")
                    continue
                side = str(o.get("name", "")).strip().lower()
                who = o.get("description") or o.get("participant")
                if side not in SIDES:
                    drop("outcome_name_unknown")
                    continue
                if not who:
                    drop("no_participant")
                    continue
                try:
                    price = float(o["price"])
                except (KeyError, TypeError, ValueError):
                    drop("no_price")
                    continue
                if not (price > 1.0) or math.isnan(price) or math.isinf(price):
                    drop("price_not_above_1")
                    continue
                try:
                    point = float(o["point"]) if o.get("point") is not None else None
                except (TypeError, ValueError):
                    point = None
                if side in ("over", "under") and point is None:
                    drop("over_under_without_point")
                    continue
                rows.append({"participant": str(who), "market_key": mk, "stat": stat, "period": period, "alt": alt, "outcome": side, "point": point, "book": book, "decimal": price,
                             "source_ts": mts, "captured_ts": cap, "verification": verification_of(str(book)), "status": "open"})
    flag_rows(rows)
    return rows, dropped


def flag_rows(rows: List[Dict[str, Any]]) -> None:
    """Row flags, never a merge and never a drop:
      no_side_not_offered / under_not_offered   the book quotes this player's Yes (Over) with no No (Under): one-sided
      depth_level      an exchange lists several prices for one selection (its order book): the best is the quote, the rest are depth
      duplicate_leg    a sportsbook lists the same leg twice in one market (two "No Touchdown" legs): a data error; none of them is used"""
    legs: Dict[Tuple, List[Dict[str, Any]]] = {}
    sides: Dict[Tuple, set] = {}
    for r in rows:
        legs.setdefault((r["book"], r["market_key"], r["participant"], r["outcome"], r["point"]), []).append(r)
        sides.setdefault((r["book"], r["market_key"], r["participant"], r["point"]), set()).add(r["outcome"])
    flags: Dict[int, List[str]] = {id(r): [f for f in str(r.get("flags") or "").split(",") if f] for r in rows if r.get("flags")}
    for group in legs.values():
        if len(group) > 1:
            if book_class(str(group[0]["book"])) == "exchange":
                for r in sorted(group, key=lambda x: -x["decimal"])[1:]:
                    flags.setdefault(id(r), []).append("depth_level")
            else:
                for r in group:
                    flags.setdefault(id(r), []).append("duplicate_leg")
    for r in rows:
        have = sides[(r["book"], r["market_key"], r["participant"], r["point"])]
        if r["outcome"] == "yes" and "no" not in have:
            flags.setdefault(id(r), []).append("no_side_not_offered")
        if r["outcome"] == "over" and "under" not in have:
            flags.setdefault(id(r), []).append("under_not_offered")
        r["flags"] = ",".join(flags[id(r)]) if id(r) in flags else None


def add_prop_keys(event: Event, rows: List[Dict[str, Any]]) -> None:
    """The canonical proposition key of every row (markets/propositions.py). A non-player entry (No Touchdown, a D/ST)
    gets a key under its own name, so it is still a member of its market's field."""
    from ..data import names as nm
    from ..markets.propositions import from_quote
    for r in rows:
        who = r.get("player_id") or f"{r.get('entity') or 'entity'}:{nm.normalize(r['participant']).replace(' ', '_')}"
        p = from_quote(event.id, who, r["stat"], r.get("period") or "full_game", r["outcome"], r.get("point"))
        r["prop_key"] = p.key if p else None


# ----------------------------------------------------------------------------- ingest
def _insert(store: Store, event: Event, sweep_id: str, rows: List[Dict[str, Any]], environment: str) -> None:
    now = utcnow().isoformat()
    with store.tx() as c:
        if c.execute("SELECT 1 FROM prop_quotes WHERE event_id=? AND sweep_id=? LIMIT 1", (event.id, sweep_id)).fetchone():
            return                                      # prop_quotes is sealed: a sweep sent again under the same id stays as first recorded
        c.executemany("INSERT INTO prop_quotes(event_id, player_id, participant, market_key, stat, period, outcome, point, book, decimal, source_ts, captured_ts, ingested_ts, ts, "
                      "status, verification, fee_rate, contract_id, sweep_id, environment, entity, prop_key, flags) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(event.id, r.get("player_id"), r["participant"], r["market_key"], r["stat"], r.get("period") or "full_game", r["outcome"], r.get("point"), r["book"], r["decimal"],
                        r.get("source_ts"), r["captured_ts"], now, r["captured_ts"], r.get("status") or "open", r.get("verification") or "feed", r.get("fee_rate"), r.get("contract_id"),
                        sweep_id, environment, r.get("entity") or "player", r.get("prop_key"), r.get("flags")) for r in rows])


def bind(store: Store, event: Event, rows: List[Dict[str, Any]], source: str, league: Optional[str] = None) -> List[str]:
    """Give each row its player_id (or mark it a non-player entity). Returns the names that stayed unbound."""
    cw = Crosswalk(store)
    teams = [event.home, event.away]
    seen: Dict[str, Tuple[Optional[str], str]] = {}
    unbound: List[str] = []
    for name in sorted({r["participant"] for r in rows}):
        kind = entity_kind(name, teams)
        if kind:
            seen[name] = (None, kind)
            continue
        res = cw.resolve(name, league or event.sport, source, teams, event.id)
        seen[name] = (res.player_id, "player")
        if not res.player_id:
            unbound.append(name)
    for r in rows:
        r["player_id"], r["entity"] = seen[r["participant"]]
    return unbound


def ingest(store: Store, settings: Any, event: Event, data: Dict[str, Any], captured: datetime, sweep_id: str, source: str = "odds_api") -> Dict[str, Any]:
    rows, dropped = parse_rows(data, event.sport, captured)
    unbound = bind(store, event, rows, source, league=f"demo:{event.sport}" if event.environment == "demo" else None)      # demo names never enter the real crosswalk
    add_prop_keys(event, rows)
    _insert(store, event, sweep_id, rows, event.environment or "live")
    out = {"event_id": event.id, "sweep_id": sweep_id, "captured": captured.isoformat(), "rows": len(rows), "dropped": dropped, "unbound": unbound,
           "books": sorted({r["book"] for r in rows}), "markets": sorted({r["market_key"] for r in rows})}
    _count_dropped(store, dropped)
    from . import feedpresence
    out["presence"] = feedpresence.observe(store, event, rows, captured, sweep_id)      # which books and markets came and went since this game's last sweep
    return out


def _count_dropped(store: Store, dropped: Dict[str, int]) -> None:
    if not dropped:
        return
    try:
        total = json.loads(store.meta_get("prop_dropped") or "{}")
    except json.JSONDecodeError:
        total = {}
    for k, v in dropped.items():
        total[k] = int(total.get(k, 0)) + v
    store.meta_set("prop_dropped", json.dumps(total, sort_keys=True))


def store_shape(store: Store, event: Event, markets: Dict[str, List[Dict[str, Any]]], captured: datetime, sweep_id: str, source: str = "demo") -> int:
    """Write prices that are already in the Research shape (the demo generator's output) through the same table."""
    rows: List[Dict[str, Any]] = []
    for mk, rs in (markets or {}).items():
        for r in rs:
            holders = [(side, q) for side in ("over", "under") for q in (r.get(side) or [])]
            holders += [(side, q) for a in r.get("alts") or [] for side in ("over", "under") for q in (a.get(side) or [])]
            for side, q in holders:
                rows.append({"participant": r["player"], "market_key": mk, "stat": r.get("stat"), "period": "full_game", "outcome": side, "point": q.get("line"), "book": q.get("book"),
                             "decimal": float(q["decimal"]), "source_ts": q.get("source_ts"), "captured_ts": q.get("captured_ts") or captured.isoformat(), "verification": "feed", "status": "open"})
    bind(store, event, rows, source, league=f"demo:{event.sport}" if (event.environment == "demo") else None)
    flag_rows(rows)
    add_prop_keys(event, rows)
    _insert(store, event, sweep_id, rows, event.environment or "live")
    return len(rows)


# ----------------------------------------------------------------------------- read
def latest_rows(store: Store, event_id: str, as_of: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Each market's most recent sweep (a book that left the market in that sweep is not carried forward)."""
    cut = (as_of.isoformat() if as_of else "9999")
    return [dict(r) for r in store.query(
        "SELECT q.* FROM prop_quotes q JOIN (SELECT market_key AS mk, MAX(ts) AS mts FROM prop_quotes WHERE event_id=? AND ts<=? GROUP BY market_key) m "
        "ON q.market_key=m.mk AND q.ts=m.mts WHERE q.event_id=? ORDER BY q.id", (event_id, cut, event_id))]


def has_rows(store: Store, event_id: str) -> bool:
    return bool(store.query("SELECT 1 FROM prop_quotes WHERE event_id=? LIMIT 1", (event_id,)))


def _names(store: Store, event_id: str) -> Dict[str, str]:
    """player_id -> display name for every player quoted in this game."""
    return {r["id"]: r["display_name"] for r in store.query("SELECT DISTINCT p.id, p.display_name FROM players p JOIN prop_quotes q ON q.player_id=p.id WHERE q.event_id=?", (event_id,))}


def quote_dict(r: Dict[str, Any]) -> Dict[str, Any]:
    return {"book": r["book"], "name": book_name(r["book"]), "decimal": r["decimal"], "american": decimal_to_american(r["decimal"]), "line": r["point"],
            "source_ts": r["source_ts"], "captured_ts": r["captured_ts"], "quote_id": f"pq{r['id']}", "verification": r["verification"], "status": r["status"], "market_key": r["market_key"],
            "contract_id": dict(r).get("contract_id"), "protected": "protected" in (dict(r).get("flags") or "")}      # kept with a bet logged from this quote, so it is graded as the contract it bought


def research_markets(store: Store, event_id: str, as_of: Optional[datetime] = None) -> Dict[str, List[Dict[str, Any]]]:
    """{base market key: [one row per player]} for Over/Under props, alternates folded into the player's ladder."""
    from ..stats import props as props_mod
    rows = [r for r in latest_rows(store, event_id, as_of) if r["outcome"] in ("over", "under") and r["entity"] == "player" and r["point"] is not None
            and "depth_level" not in (r["flags"] or "") and "duplicate_leg" not in (r["flags"] or "")]
    names = _names(store, event_id)
    by: Dict[str, Dict[str, Dict[str, Any]]] = {}
    best: Dict[Tuple, Dict[str, Any]] = {}
    for r in rows:
        base, period, _alt = split_key(r["market_key"])
        mk = base if period == "full_game" else f"{base}_{period}"
        who = r["player_id"] or r["participant"]
        k = (mk, who, r["book"], r["outcome"], r["point"])
        if k in best and not (split_key(best[k]["market_key"])[2] and not _alt):
            continue                                   # the same book, side and line in the main market and its ladder: one quote, the main market's
        best[k] = r
    for (mk, who, _b, side, _pt), r in sorted(best.items(), key=lambda kv: kv[1]["id"]):
        row = by.setdefault(mk, {}).setdefault(who, {"player": names.get(r["player_id"]) or r["participant"], "player_id": r["player_id"], "stat": r["stat"], "market": mk,
                                                     "line": None, "over": [], "under": [], "lines": {}})
        q = quote_dict(r)
        row[side].append(q)
        row["lines"][q["line"]] = row["lines"].get(q["line"], 0) + 1
    return {mk: sorted((props_mod._finish(x) for x in rows_.values()), key=lambda x: x["player"]) for mk, rows_ in by.items()}


def payload(store: Store, event_id: str) -> Dict[str, Any]:
    """What the Research screen reads: the latest sweep per market, plus when and where it came from. {} when nothing is stored."""
    from ..stats import props as props_mod
    meta = store.query("SELECT MAX(ts) AS fetched, MIN(environment) AS env, COUNT(DISTINCT sweep_id) AS sweeps FROM prop_quotes WHERE event_id=?", (event_id,))
    if not meta or not meta[0]["fetched"]:
        return {}
    markets = research_markets(store, event_id)
    out = props_mod.props_payload(markets, "demo" if meta[0]["env"] == "demo" else "live", 0, fetched=parse_iso(meta[0]["fetched"]))
    out["sweeps"] = meta[0]["sweeps"]
    return out


# ----------------------------------------------------------------------------- Yes/No markets
def venue_fee(venue: str, price: float, settings: Any) -> Tuple[Optional[float], bool]:
    """(fee per contract, known) at a prediction-market venue, from markets.bridge.contract_fee on a 100-contract order
    (Kalshi rounds the fee up to the cent once per order). Unknown stays unknown: never zero. A sportsbook price has no fee."""
    from ..markets.bridge import contract_fee
    if str(venue) not in ("kalshi", "polymarket", "polymarket_us"):
        return 0.0, True
    fee = contract_fee(venue, price, settings, 100.0)
    return (None, False) if fee is None else (fee / 100.0, True)


def yesno_markets(store: Store, event_id: str, as_of: Optional[datetime] = None) -> Dict[str, List[Dict[str, Any]]]:
    """{market key: [one row per player (or team entity)]} for Yes/No props, each with one entry per book holding its
    Yes quote, its No quote or the note that no No side is offered. A "No Touchdown" outcome is not a row: it is the
    field's complement and is listed under `field`."""
    from ..markets.registry import ENTRIES, kalshi_series
    rows = [r for r in latest_rows(store, event_id, as_of) if r["outcome"] in ("yes", "no") and "depth_level" not in (r["flags"] or "")]
    names = _names(store, event_id)
    ev = store.get_event(event_id)
    out: Dict[str, Dict[Any, Dict[str, Any]]] = {}
    field: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        if r["market_key"].startswith("kalshi:"):
            # a contract read from Kalshi itself (personal mode): it sits with the feed market its registry family maps to
            fam = (kalshi_series(r["market_key"].split(":", 1)[1]) or {}).get("family")
            keys = next((e["odds_api_keys"] for e in ENTRIES if e["venue"] == "kalshi" and e["family"] == fam), [])
            mk, period = (keys[0] if keys else r["market_key"]), r["period"]
        else:
            base, period, _alt = split_key(r["market_key"])
            mk = base if period == "full_game" else f"{base}_{period}"
        if r["entity"] == "no_scorer":
            field.setdefault(mk, []).append({"book": r["book"], "name": r["participant"], "decimal": r["decimal"], "outcome": r["outcome"]})
            continue
        who = r["player_id"] or r["participant"]
        threshold = 1 if r["point"] is None else math.ceil(float(r["point"]))
        row = out.setdefault(mk, {}).setdefault((who, threshold), {"player": names.get(r["player_id"]) or r["participant"], "player_id": r["player_id"], "entity": r["entity"],
                                                                   "stat": r["stat"], "market": mk, "period": period or "full_game", "threshold": threshold,
                                                                   "sport": ev.sport if ev else None, "event_id": event_id, "prop_key": None, "books": {}})
        protected = "protected" in (r["flags"] or "")
        b = row["books"].setdefault((r["book"], protected, bool(r["contract_id"])),
                                    {"book": r["book"], "name": book_name(r["book"]) + (" (Protected)" if protected else ""), "class": book_class(r["book"]), "yes": None, "no": None,
                                     "no_note": None, "flags": [], "protected": protected, "contract_id": r["contract_id"]})
        q = dict(quote_dict(r), price=1.0 / r["decimal"], flags=r["flags"])
        if r["outcome"] == "yes":
            row["prop_key"] = row["prop_key"] or r["prop_key"]
        if b[r["outcome"]] is None or (r["flags"] or "") == "":
            b[r["outcome"]] = q
        for f in (r["flags"] or "").split(","):
            if f and f not in b["flags"]:
                b["flags"].append(f)
    result: Dict[str, List[Dict[str, Any]]] = {}
    for mk, by in out.items():
        lst = []
        for row in by.values():
            row["books"] = sorted(row["books"].values(), key=lambda b: (b["name"], bool(b["contract_id"])))
            for b in row["books"]:
                if b["yes"] and not b["no"]:
                    b["no_note"] = f"No side not offered at {b['name']} (as of {b['yes']['source_ts'] or 'an unknown book time'})"
            row["field"] = field.get(mk, [])
            lst.append(row)
        result[mk] = sorted(lst, key=lambda r: (r["entity"] != "player", r["player"], r["threshold"]))
    return result


def field_fair(rows: List[Dict[str, Any]], method: str = "power") -> Dict[str, float]:
    """One book's first / last scorer market, vig removed ACROSS THE FIELD (exactly one outcome wins, "No Touchdown"
    included): {participant: probability}, summing to 1. {} when the book's field has a duplicated leg (a data error)."""
    yes = [r for r in rows if r["outcome"] == "yes" and "depth_level" not in (r.get("flags") or "")]
    if not yes or any("duplicate_leg" in (r.get("flags") or "") for r in yes):
        return {}
    probs = devig([1.0 / float(r["decimal"]) for r in yes], method)
    return {r["participant"]: p for r, p in zip(yes, probs)}


ONE_SIDED = "One-sided market: no fair price"


def annotate_yesno(view: Dict[str, List[Dict[str, Any]]], now: datetime, settings: Any, minutes_to_start: Optional[float]) -> Dict[str, List[Dict[str, Any]]]:
    """Freshness on every Yes/No quote (the unchanged markets.view rules), the fee-adjusted price at a venue, the best
    FRESH price per side, and, with PROP_PRICING=display, a vig-free probability with its source. Nothing here sizes a bet."""
    from ..stats import props as props_mod
    from ..stats.windows import FIELD_STATS
    from ..markets import registry as reg
    from ..markets.propositions import Proposition
    show_fair = pricing_mode(settings) == "display"
    method = getattr(settings, "devig_method", "power")
    for mk, rows in (view or {}).items():
        for row in rows:
            prop = Proposition(row.get("event_id") or "", row["player_id"] or row["player"], row["stat"], row.get("period") or "full_game", ">=", row.get("threshold") or 1)
            for b in row["books"]:
                rule = reg.rule_for(b["book"], row.get("sport") or "", row["stat"], market_key=mk, protected=bool(b.get("protected")))
                b["rule_id"], b["rule_known"] = reg.rule_id(rule), reg.rule_known(rule)
                if b["class"] == "prediction":
                    # the same proposition, compared with a sportsbook's rules: what settles differently (the difference that breaks a "sure" cross-venue bet)
                    b["vs_sportsbook"] = reg.comparable(prop, rule, prop, reg.SPORTSBOOK)[1]
            std = next((b for b in row["books"] if b["book"] == "kalshi" and not b.get("protected") and b["yes"] and b.get("contract_id")), None) or \
                next((b for b in row["books"] if b["book"] == "kalshi" and not b.get("protected") and b["yes"]), None)
            for b in row["books"]:
                if b.get("protected") and b["yes"] and std:
                    b["warning"] = reg.protected_check(b["yes"]["price"], std["yes"]["price"])
            for b in row["books"]:
                for side in ("yes", "no"):
                    q = b[side]
                    if not q:
                        continue
                    q["freshness"] = props_mod.quote_freshness(q, now, settings, minutes_to_start)
                    if b["class"] == "prediction":
                        fee, known = venue_fee(b["book"], q["price"], settings)
                        q["fee"], q["fee_known"] = fee, known
                        q["price_after_fee"] = (q["price"] + fee) if known else None
                        q["decimal_after_fee"] = (1.0 / (q["price"] + fee)) if known and (q["price"] + fee) > 0 else None
            for side in ("yes", "no"):
                usable = [b[side] for b in row["books"] if b[side] and b[side]["freshness"]["status"] == "fresh" and "duplicate_leg" not in b["flags"]]
                row["best_" + side] = max(usable, key=lambda q: q["decimal"]) if usable else None
        if not show_fair or not rows:
            continue
        if rows[0]["stat"] in FIELD_STATS:
            # one winner across the field: remove the vig across every outcome each book lists, then average the books
            per_book: Dict[str, Dict[str, float]] = {}
            books = sorted({b["book"] for row in rows for b in row["books"]})
            for book in books:
                legs = []
                clean = True
                for row in rows:
                    b = next((x for x in row["books"] if x["book"] == book), None)
                    if b and b["yes"]:
                        clean = clean and "duplicate_leg" not in b["flags"] and b["yes"]["freshness"]["status"] == "fresh"
                        legs.append({"participant": row["player"], "outcome": "yes", "decimal": b["yes"]["decimal"], "flags": None})
                extra = [f for f in (rows[0].get("field") or []) if f["book"] == book and f["outcome"] == "yes"]
                if len(extra) != 1 or not clean or book_class(book) == "prediction":
                    continue                           # no "no scorer" outcome, a duplicated one, a stale leg or an indicative venue: this book's field is not used
                legs.append({"participant": extra[0]["name"], "outcome": "yes", "decimal": extra[0]["decimal"], "flags": None})
                per_book[book] = field_fair(legs, method)
            for row in rows:
                have = [b for b in sorted(per_book) if row["player"] in per_book[b]]
                if not have:
                    row["fair_note"] = "No fair price: no book lists a complete, fresh field for this market."
                    continue
                p = sum(per_book[b][row["player"]] for b in have) / len(have)
                n_out = len(per_book[have[0]])
                src = (f"{book_name(have[0])}, vig removed across the field of {n_out} outcomes" if len(have) == 1
                       else f"{len(have)} books ({', '.join(sorted(book_name(b) for b in have))}), vig removed across the field")
                row["fair"] = {"yes": p, "no": 1.0 - p, "source": src, "books": len(have)}
                row["edge"] = {"yes": (p - 1.0 / row["best_yes"]["decimal"]) if row["best_yes"] else None, "no": None}
            continue
        for row in rows:
            pairs: Dict[str, Dict[str, float]] = {}
            for b in row["books"]:
                for side in ("yes", "no"):
                    q = b[side]
                    if q and q["freshness"]["status"] == "fresh" and "duplicate_leg" not in b["flags"]:
                        pairs.setdefault(b["book"], {})[side] = float(q["decimal"])
            ref = reference_fair(pairs, "yes", method)
            if ref is None:
                row["fair_note"] = ONE_SIDED if not any(len(s) == 2 for s in pairs.values()) else FAIR_NOTE
                continue
            row["fair"] = {"yes": ref["prob"], "no": 1.0 - ref["prob"], "source": ref["source"], "books": len(ref["books"])}
            row["edge"] = {side: ((row["fair"][side] - 1.0 / row["best_" + side]["decimal"]) if row["best_" + side] else None) for side in ("yes", "no")}
    return view


# ----------------------------------------------------------------------------- history
def history(store: Store, event_id: str, player_id: str, market_key: str) -> Dict[str, Any]:
    """Per book: the opening quote, then every sweep where the line or the price differs from that book's previous quote."""
    rows = [dict(r) for r in store.query("SELECT * FROM prop_quotes WHERE event_id=? AND player_id=? AND market_key=? ORDER BY ts, id", (event_id, player_id, market_key))]
    books: Dict[str, List[Dict[str, Any]]] = {}
    last_price: Dict[Tuple, float] = {}
    seen_side: Dict[Tuple, bool] = {}
    for r in rows:
        k = (r["book"], r["outcome"], r["point"])
        if k in last_price and abs(last_price[k] - r["decimal"]) < 1e-12:
            continue
        change = "price" if k in last_price else ("line" if seen_side.get((r["book"], r["outcome"])) else "open")
        last_price[k] = r["decimal"]
        seen_side[(r["book"], r["outcome"])] = True
        books.setdefault(r["book"], []).append({"captured_ts": r["captured_ts"], "source_ts": r["source_ts"], "outcome": r["outcome"], "point": r["point"], "decimal": r["decimal"],
                                                "american": decimal_to_american(r["decimal"]), "change": change, "name": book_name(r["book"])})
    return {"event_id": event_id, "player_id": player_id, "market_key": market_key, "books": books,
            "open_ts": rows[0]["ts"] if rows else None, "latest_ts": rows[-1]["ts"] if rows else None, "sweeps": len({r["sweep_id"] for r in rows})}


# ----------------------------------------------------------------------------- the reference price
def reference_fair(pairs: Dict[str, Dict[str, float]], side: str, method: str = "power") -> Optional[Dict[str, Any]]:
    """The vig-free probability of `side` from the sharpest source that quotes BOTH sides: Pinnacle; else exchanges;
    else the mean over three or more books. `pairs` = {book: {side: decimal}}. None when no source qualifies."""
    other = OPPOSITE[side]
    fair: Dict[str, float] = {}
    for b, s in pairs.items():
        if side in s and other in s:
            fair[b] = devig([1.0 / s[side], 1.0 / s[other]], method)[0]
    if "pinnacle" in fair:
        return {"prob": fair["pinnacle"], "source": "Pinnacle, vig removed", "books": ["pinnacle"]}
    ex = sorted(b for b in fair if book_class(b) == "exchange")
    if ex:
        return {"prob": sum(fair[b] for b in ex) / len(ex), "source": f"exchange ({', '.join(sorted(book_name(b) for b in ex))}), vig removed", "books": ex}
    soft = sorted(b for b in fair if book_class(b) in ("soft", "semi_sharp") and b not in DFS_BOOKS)
    if len(soft) >= 3:
        return {"prob": sum(fair[b] for b in soft) / len(soft), "source": f"consensus of {len(soft)} books ({', '.join(sorted(book_name(b) for b in soft))}), vig removed", "books": soft}
    return None


def book_pairs(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """{book: {side: decimal}} at one line, both sides taken from the SAME market: a book's main market when it quotes
    both sides there, else its alternate ladder. An Over from one product is never paired with an Under from another."""
    by: Dict[str, Dict[str, Dict[str, float]]] = {}
    for r in rows:
        by.setdefault(r["book"], {}).setdefault(r["market_key"], {})[r["outcome"]] = float(r["decimal"])
    out: Dict[str, Dict[str, float]] = {}
    for b, markets in by.items():
        keys = sorted(markets, key=lambda k: (len(markets[k]) < 2, split_key(k)[2], k))        # two-sided first, then the main market
        out[b] = markets[keys[0]]
    return out


def pricing_mode(settings: Any) -> str:
    """PROP_PRICING: "display" or "off". Unset: display on the owner's machine (personal mode, or no licence setting), off in commercial mode."""
    v = str(getattr(settings, "prop_pricing", "") or "").strip().lower()
    if v in ("off", "display"):
        return v
    return "display" if getattr(settings, "license_mode", "personal") == "personal" else "off"


FAIR_NOTE = "No fair price: no fresh two-sided price from Pinnacle, an exchange or three books at this line."


def add_fair_prices(markets: Dict[str, List[Dict[str, Any]]], settings: Any) -> Dict[str, List[Dict[str, Any]]]:
    """After annotate_freshness: per player and line, a display-only fair probability from FRESH quotes, and the edge of
    the best price against it in probability points. Nothing here sizes a bet."""
    if pricing_mode(settings) != "display":
        return markets
    method = getattr(settings, "devig_method", "power")
    for rows in (markets or {}).values():
        for r in rows:
            for h in [r] + list(r.get("alts") or []):
                pairs: Dict[str, Dict[str, float]] = {}
                for side in ("over", "under"):
                    for q in h.get(side) or []:
                        if (q.get("freshness") or {}).get("status") == "fresh" and q.get("line") is not None and h.get("line") is not None and abs(float(q["line"]) - float(h["line"])) < 1e-9:
                            pairs.setdefault(q["book"], {})[side] = max(pairs.get(q["book"], {}).get(side, 0.0), float(q["decimal"]))
                ref = reference_fair(pairs, "over", method)
                if ref is None:
                    h["fair_note"] = FAIR_NOTE
                    continue
                h["fair"] = {"over": ref["prob"], "under": 1.0 - ref["prob"], "source": ref["source"], "books": len(ref["books"]), "line": h.get("line")}
                h["edge"] = {side: ((h["fair"][side] - 1.0 / float(h["best_" + side]["decimal"])) if h.get("best_" + side) else None) for side in ("over", "under")}
    return markets


# ----------------------------------------------------------------------------- the close and Bet CLV
def closing_rows(store: Store, event: Event, player_id: str, stat: str, close_window_min: float) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Each book's last quotes for this player and stat before the start (its final sweep there), and the latest such time."""
    rows = [dict(r) for r in store.query("SELECT * FROM prop_quotes WHERE event_id=? AND player_id=? AND stat=? AND period='full_game' AND ts<=? ORDER BY ts, id",
                                         (event.id, player_id, stat, event.commence.isoformat()))]
    last_ts: Dict[str, str] = {}
    for r in rows:
        last_ts[r["book"]] = max(last_ts.get(r["book"], ""), r["ts"])
    final = [r for r in rows if r["ts"] == last_ts[r["book"]]]
    return final, (max(last_ts.values()) if last_ts else None)


def prop_bet_clv(store: Store, row: Dict[str, Any], close_window_min: float = 180.0, devig_method: str = "power") -> Dict[str, Any]:
    """Bet CLV for one journal prop bet, or the reason it is unavailable. The close must be at the line that was bet."""
    from .research import CLV_REASON_TEXT
    out: Dict[str, Any] = {"status": "unavailable", "reasons": [], "reference_source": None, "period": "full game", "line": row.get("point"), "side": row.get("side"), "market": "prop",
                           "player": row.get("prop_player"), "stat": row.get("prop_stat")}

    def fail(code: str, note: Optional[str] = None) -> Dict[str, Any]:
        out["reasons"], out["note"] = [code], (note or CLV_REASON_TEXT.get(code, code))
        return out
    ev = store.get_event(row["event_id"]) if row.get("event_id") else None
    if not ev:
        return fail("no_game_on_record")
    if not row.get("odds_decimal"):
        return fail("no_price_recorded")
    side = str(row.get("side") or "").strip().lower().split(" ")[0]
    if not row.get("prop_player") or not row.get("prop_stat") or row.get("point") is None or side not in SIDES:
        return fail("prop_details_missing")
    res = Crosswalk(store).resolve(str(row["prop_player"]), ev.sport, "journal", [ev.home, ev.away], ev.id, create=False)
    if not res.player_id:
        return fail("player_unbound")
    out["player_id"] = res.player_id
    final, close_ts = closing_rows(store, ev, res.player_id, str(row["prop_stat"]).strip().upper(), close_window_min)
    if not final or close_ts is None:
        return fail("no_prop_quotes_before_start")
    age_min = (ev.commence - parse_iso(close_ts)).total_seconds() / 60.0
    out.update({"close_ts": close_ts, "close_age_min": round(age_min, 1), "close_window_min": close_window_min})
    cutoff = (ev.commence - timedelta(minutes=close_window_min)).isoformat()
    final = [r for r in final if r["ts"] >= cutoff]
    if not final:
        return fail("outside_close_window")
    from .research import close_after_bet
    when = [close_after_bet(row, parse_iso(r["ts"])) for r in final]
    final = [r for r, ok in zip(final, when) if ok]                               # a quote from before the bet is what the bet was made into
    if not final:
        return fail("bet_time_unknown" if None in when else "close_before_bet")
    point = float(row["point"])
    at_line = [r for r in final if r["point"] is not None and abs(float(r["point"]) - point) < 1e-9 and r["outcome"] in (side, OPPOSITE[side])]
    if not at_line:
        lines = sorted({r["point"] for r in final if r["point"] is not None})
        return fail("no_close_at_line", f"No book quoted {point:g} at the close; the closing line{'s were' if len(lines) != 1 else ' was'} {', '.join(f'{x:g}' for x in lines) or 'not posted'}. "
                                        "A price at another line is a different bet, so there is no like-for-like comparison.")
    ref = reference_fair(book_pairs([r for r in at_line if r["verification"] != "indicative"]), side, devig_method)
    if ref is None:
        return fail("one_sided_close")
    taken = 1.0 / float(row["odds_decimal"])
    used = [r for r in at_line if r["book"] in ref["books"]]
    out.update({"status": "qualified", "reference_source": ref["source"], "close_sweep": max(used, key=lambda r: r["ts"])["sweep_id"], "close_line": point,
                "close_fair": round(ref["prob"], 4), "close_fair_raw": ref["prob"], "taken_implied": round(taken, 4), "clv_points": round(ref["prob"] - taken, 4), "clv_raw": ref["prob"] - taken,
                "beat_close": ref["prob"] > taken, "fee_basis": "sportsbook decimal odds against a vig-free close at the same line",
                "note": f"Bet CLV: the vig-free close at {point:g} ({ref['source']}) against the price actually taken."})
    return out


# ----------------------------------------------------------------------------- measured staleness
def _pct(sorted_vals: Sequence[float], p: float) -> float:
    return sorted_vals[max(0, math.ceil(p * len(sorted_vals)) - 1)]


def staleness(store: Store, now: Optional[datetime] = None, hours: float = 24.0) -> Dict[str, Any]:
    """How old the book's clock was when we captured each prop price, over the last `hours`: p50 / p90 seconds, per book and per market."""
    now = now or utcnow()
    rows = store.query("SELECT book, market_key, source_ts, captured_ts FROM prop_quotes WHERE source_ts IS NOT NULL AND environment='live' AND ts>=? AND ts<=?",
                       ((now - timedelta(hours=hours)).isoformat(), now.isoformat()))
    lags: List[float] = []
    by_book: Dict[str, List[float]] = {}
    by_family: Dict[str, List[float]] = {}
    for r in rows:
        try:
            lag = max(0.0, (parse_iso(r["captured_ts"]) - parse_iso(r["source_ts"])).total_seconds())
        except ValueError:
            continue
        lags.append(lag)
        by_book.setdefault(r["book"], []).append(lag)
        by_family.setdefault(split_key(r["market_key"])[0], []).append(lag)

    def summ(v: List[float]) -> Dict[str, Any]:
        v = sorted(v)
        return {"n": len(v), "p50_s": round(_pct(v, 0.5)), "p90_s": round(_pct(v, 0.9))} if v else {"n": 0, "p50_s": None, "p90_s": None}
    no_clock = store.query("SELECT COUNT(*) FROM prop_quotes WHERE source_ts IS NULL AND environment='live' AND ts>=? AND ts<=?", ((now - timedelta(hours=hours)).isoformat(), now.isoformat()))[0][0]
    return {**summ(lags), "hours": hours, "without_book_clock": int(no_clock), "by_book": {b: summ(v) for b, v in sorted(by_book.items())}, "by_family": {f: summ(v) for f, v in sorted(by_family.items())}}


# ----------------------------------------------------------------------------- Kalshi's own prop contracts (personal mode)
def ingest_kalshi_props(store: Store, settings: Any, event: Event, markets: List[Dict[str, Any]], captured: datetime, sweep_id: str) -> Dict[str, Any]:
    """Kalshi player-stat markets for one game -> prop_quotes, each as ITS OWN contract (the ticker), on the same canonical
    proposition as the sportsbook rows ("2+" = Over 1.5). A Protected market is a separate contract and is flagged so.
    D/ST and team entries are left out and counted. List prices carry no size and no book clock: indicative."""
    from ..data.kalshi import _fee_rate, _price
    from ..markets.propositions import kalshi_market
    rows: List[Dict[str, Any]] = []
    out = {"rows": 0, "skipped_team_entities": 0, "unbound": [], "unknown_series": 0}
    other = 0
    for m in markets:
        k = kalshi_market(m)
        if not k["known_series"] or k["stat"] in (None, "unknown"):
            out["unknown_series"] += 1
            continue
        if k["entity"] == "team":
            out["skipped_team_entities"] += 1
            continue
        if k["op"] != ">=" or k["k"] is None:
            other += 1                                   # a scalar, band or head-to-head contract: never mapped to an over/under
            continue
        for side in ("yes", "no"):
            ask = _price(m, f"{side}_ask")
            if not ask or not (0 < ask < 1):
                continue
            rows.append({"participant": k["participant"], "market_key": f"kalshi:{k['series']}", "stat": k["stat"], "period": "full_game", "outcome": side, "point": float(k["k"]) - 0.5,
                         "book": "kalshi", "decimal": 1.0 / ask, "source_ts": None, "captured_ts": captured.isoformat(), "verification": "indicative", "status": "open",
                         "contract_id": k["ticker"], "fee_rate": _fee_rate(m), "flags": "protected" if k["protected"] else None})
    out["unbound"] = bind(store, event, rows, "kalshi")
    rows = [r for r in rows if r["player_id"]]             # an unbound name is in the unmatched queue; it is never stored against a guess
    flag_rows(rows)
    add_prop_keys(event, rows)
    _insert(store, event, f"{sweep_id}:kalshi", rows, event.environment or "live")
    out["rows"] = len(rows)
    if other:
        out["skipped_scalar_or_band"] = other
    return out


def fetch_kalshi_props(store: Store, settings: Any, event: Event, captured: datetime, sweep_id: str, adapter: Any = None) -> Dict[str, Any]:
    """Personal mode only: read Kalshi's own prop markets for a game. In commercial mode this returns at once, and the HTTP
    client would refuse the request anyway. The game is located through its bound game-winner EVENT (same date-and-teams code)."""
    from ..data.sources import direct_venue_allowed
    if not direct_venue_allowed(settings):
        return {"ran": False, "reason": "direct venue APIs are off in this licence mode"}
    from ..markets.registry import CONFIRMED, INFERRED, series_for
    if adapter is None:
        from ..data.http import Http
        from ..data.kalshi import Kalshi
        adapter = Kalshi(getattr(settings, "kalshi_base_url", "https://api.elections.kalshi.com/trade-api/v2"), store=store, http=Http(store, source="kalshi", settings=settings))
    games: List[Dict[str, Any]] = []
    for series in [s for s in series_for(event.sport, (CONFIRMED, INFERRED)) if s.endswith("GAME")]:
        try:
            games.extend(adapter.markets(series).get("markets", []))
        except Exception:                               # noqa: BLE001  best effort: the feed rows are already stored
            continue
    key, _bound, why = adapter.bind_event(event.home, event.away, games, event.commence, event=event)
    if key is None:
        return {"ran": False, "reason": f"the game is not bound at Kalshi ({why})"}
    props = adapter.props_for_game(key, adapter.prop_markets(event.sport))
    return {"ran": True, "event_ticker": key, **ingest_kalshi_props(store, settings, event, props, captured, sweep_id)}


# ----------------------------------------------------------------------------- licensed IDs and the automatic sweep
def seed_licensed(store: Store, settings: Any, sport: str, adapter: Any = None, max_age_h: float = 24.0) -> int:
    """Seed the crosswalk from a licensed player table, at most once a day per league. Today: nflverse for the NFL.
    Other leagues grow from the names the feeds show. A gated or failed source seeds nothing and is not retried until tomorrow."""
    if sport != "nfl":
        return 0
    key = f"crosswalk_seed:{sport}"
    last = store.meta_get(key)
    try:
        if last and (utcnow() - parse_iso(last)).total_seconds() < max_age_h * 3600:
            return 0
    except ValueError:
        pass
    store.meta_set(key, utcnow().isoformat())
    try:
        from ..data import nflverse, sources
        if adapter is None:
            if not sources.allowed("nflverse", settings):
                return 0
            from ..data.http import Http
            adapter = nflverse.NFLVerse(store=store, http=Http(store, timeout=60, retries=1, settings=settings))
        season = nflverse.season_of(utcnow())
        rows = [{"id": r["gsis_id"], "name": r["display_name"], "team": nflverse.TEAMS.get(r.get("latest_team") or "", ""), "position": r.get("position") or "",
                 "ids": {k: r[k] for k in ("gsis_id", "espn_id", "pfr_id") if r.get(k)}}
                for r in adapter.players() if r.get("gsis_id") and r.get("display_name") and str(r.get("last_season") or "0").isdigit() and int(r["last_season"]) >= season - 1]
        return Crosswalk(store).seed("nfl", rows, "nflverse")
    except Exception:                                   # noqa: BLE001  seeding is an improvement, never a reason a fetch fails
        return 0


def auto_sweep(store: Store, settings: Any, now: Optional[datetime] = None, api: Any = None) -> Dict[str, Any]:
    """One budgeted sweep of the upcoming live games inside AUTO_HORIZON_HOURS. Does nothing unless PROP_DAILY_CREDITS is set."""
    from . import propcredits as pc
    now = now or utcnow()
    if float(getattr(settings, "prop_daily_credits", 0) or 0) <= 0 or not settings.live_possible:
        return {"ran": False, "reason": "automated prop sweeps are off (PROP_DAILY_CREDITS=0)"}
    horizon = now + timedelta(hours=float(getattr(settings, "auto_horizon_hours", 6) or 6))
    events = [e for e in store.events(since=now, until=horizon, environment="live") if e.sport in getattr(settings, "sports", [e.sport])]
    if api is None:
        from ..data.odds_api import OddsAPI
        api = OddsAPI(settings.odds_api_key, ",".join(pc.regions(settings)), "", store=store)
    for sport in sorted({e.sport for e in events}):
        seed_licensed(store, settings, sport)
    out = pc.sweep(store, settings, events, api, now=None, ingest=lambda ev, data, captured, sid: ingest(store, settings, ev, data, captured, sid))
    return {"ran": bool(out["payloads"]), "events": len(out["payloads"]), "estimate": out["plan"]["estimate"], "actual": out["actual"], "reason": out["plan"]["reason"], "errors": out["errors"]}


# ----------------------------------------------------------------------------- demo
def demo_sweeps(store: Store, settings: Any, event: Event, home: Any, away: Any, now: Optional[datetime] = None) -> int:
    """Demo props for one game, through the same table and parser as live: the Over/Under lines (once), and three sweeps of
    Yes/No and venue rows (six hours ago, three hours ago, now) so the demo has a line history. No request is made."""
    from ..stats import props as props_mod
    now = now or utcnow()
    n = 0
    if not has_rows(store, event.id):
        n += store_shape(store, event, props_mod.demo_props(event, home, away), now, now.strftime("demo-%Y%m%dT%H%M%S"), "demo")
    if not store.query("SELECT 1 FROM prop_quotes WHERE event_id=? AND outcome IN ('yes','no') LIMIT 1", (event.id,)):
        for i, (ago, drift) in enumerate(((6.0, 0.05), (3.0, 0.025), (0.0, 0.0))):
            at = now - timedelta(hours=ago)
            payload = props_mod.demo_yesno_payload(event, home, away, at, drift)
            if payload.get("bookmakers"):
                n += ingest(store, settings, event, payload, at, at.strftime(f"demo-yn{i}-%Y%m%dT%H%M%S"), source="demo")["rows"]
    return n
