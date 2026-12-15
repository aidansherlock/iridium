"""
A trader's own history from Kalshi and Polymarket US, in one local table. The user picks a file they exported; it is read on this
computer and stored in this computer's database, and nothing in it is sent anywhere.

parse()     tells the venue from the file's columns and returns {venue, fills, cash, results, ...}.
save()      adds what is new. A fill is recognised by what it says (market, time, side, price, size, fee) and by its place among
            identical rows, so importing a file twice, or a longer export later, never counts a trade twice.
markets()   one row per market traded: its result, start, closing prices, and where each came from. None means unknown.
forget()    deletes all of it.

How each venue writes its file, learned from real exports:
  Kalshi "Recent Activity"  Price_In_Cents is always the Yes price, so a No fill costs 100 minus it. Selling is written as buying the
                            other side. An Order row repeats its Trade rows. Amount_In_Dollars on a Trade row is the contract count.
                            Only recent months have Settlement rows; other results come from the venue (data/kalshi.py) or stay unknown.
  Polymarket US history     a buy's cost includes the fee, a sale's is net of it, and a settle row often names no side: it settles
                            the side still held. Times are Eastern.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..data import sources
from ..data.http import Http, HttpError
from ..data.kalshi import Kalshi
from ..data.polymarket_us import PolymarketUS
from ..models import parse_iso, utcnow
from . import autopsy
from .propgrade import eastern_offset

PM_HEADS = {"market_slug", "time_et", "maker_taker"}
FILL_COLS = ("uid", "venue", "market_id", "event", "market_type", "sport", "side", "action", "price", "contracts", "cost", "fee", "role", "ts")
MARKET_COLS = ("title", "payout_yes", "result_from", "settled_ts", "start_ts", "start_from", "venue_bid", "venue_ask", "venue_close_ts", "legs", "fetched_at")

_SPORT = (("MLB", "mlb"), ("WNBA", "wnba"), ("NBA", "nba"), ("NFL", "nfl"), ("NHL", "nhl"), ("NCAAF", "ncaaf"), ("CFB", "ncaaf"), ("NCAAMB", "ncaamb"), ("CBB", "ncaamb"),
          ("ITF", "tennis"), ("ATP", "tennis"), ("WTA", "tennis"), ("PGA", "golf"), ("UFC", "mma"), ("BTC", "crypto"), ("ETH", "crypto"), ("SOL", "crypto"))
_SOCCER = ("UCL", "UEL", "UEFA", "UECL", "EPL", "EFL", "MLS", "LALIGA", "LIGA", "SERIEA", "BUNDESLIGA", "FWC", "WC", "INTLFRIENDLY", "CHLLDP")
_KIND = (("SPREAD", "spread"), ("TOTAL", "total"), ("GAME", "moneyline"), ("MATCH", "moneyline"), ("DOUBLES", "moneyline"), ("FIGHT", "moneyline"))
_PM_KIND = {"aec": "moneyline", "asc": "spread", "atc": "three-way", "tsc": "total", "astatc": "prop", "aadc": "advance", "caoc": "parlay", "tec": "future", "pntcbk": "future"}


# ------------------------------------------------------------------ what a market is
def _sport(code: str) -> Optional[str]:
    return next((s for k, s in _SPORT if code.startswith(k)), "soccer" if code.startswith(_SOCCER) else None)


def classify(market_id: str) -> Tuple[str, str]:
    """(sport, market type) from a Kalshi ticker or a Polymarket US slug."""
    # ponytail: prefix tables of what has been seen; an unknown Kalshi series reads as "not sport", an unknown league as "other sport"
    parts = market_id.split("-")
    if parts[0] in _PM_KIND:
        kind = _PM_KIND[parts[0]]
        return ("parlay", kind) if kind == "parlay" else (_sport((parts + [""])[1].upper()) or "other sport", kind)
    code = parts[0].upper()[2:]
    if code.startswith("MVE"):
        return "parlay", "parlay"
    sport = _sport(code)
    if sport in (None, "crypto"):
        return sport or "not sport", "under an hour" if re.search(r"\d+M$", code) else "other"
    if re.search(r"\d(Q|H)?(SPREAD|TOTAL)$|LEAD$", code) or sport == "golf":          # a part of a game, or a tournament, is not the game line
        return sport, "prop" if sport != "golf" else "future"
    kind = next((k for end, k in _KIND if code.endswith(end)), "prop")
    return sport, "three-way" if sport == "soccer" and kind == "moneyline" else kind


# ------------------------------------------------------------------ reading a file
_SAME = ("venue", "market_id", "ts", "side", "action", "price", "contracts", "fee", "role")       # what makes two exported rows the same fill


def _uids(rows: List[Dict[str, Any]], keys: Tuple[str, ...]) -> None:
    """The same row in a later export gets the same id; two rows that are identical in one file get two."""
    seen: Dict[str, int] = defaultdict(int)
    for r in sorted(rows, key=lambda r: str(r["ts"])):
        base = hashlib.sha1("|".join(str(r[k]) for k in keys).encode("utf-8")).hexdigest()[:20]
        r["uid"] = f"{base}-{seen[base]}"
        seen[base] += 1


def _fill(venue: str, market: str, event: str, side: Any, action: Any, price: Optional[float], contracts: Optional[float], fee: Optional[float], role: str, ts: Optional[str]) -> Dict[str, Any]:
    sport, kind = classify(market)
    cost = None if price is None or contracts is None or fee is None else round(price * contracts + (fee if action == "buy" else -fee), 6)
    return {"venue": venue, "market_id": market, "event": event, "market_type": kind, "sport": sport, "side": side, "action": action, "price": price, "contracts": contracts,
            "cost": cost, "fee": fee, "role": role, "ts": ts}


def parse(content: str, filename: str = "") -> Dict[str, Any]:
    text = (content or "").lstrip("\ufeff").strip()
    if PM_HEADS <= {autopsy._norm(h) for h in text.split("\n", 1)[0].split(",")}:
        out = _polymarket_us(text)
    else:
        p = autopsy.parse_kalshi_export(text, filename)
        out = {"autopsy": p, "venue": "kalshi", "source_format": p["source_format"], "cash": p.get("cash") or [], "results": {}, "skipped_count": p["skipped_count"], "warnings": p["warnings"], "fills": []}
        for f in p["fills"]:
            role = "maker" if f["fee_role"].startswith("maker") else f["fee_role"]
            out["fills"].append(_fill("kalshi", f["ticker"], f["ticker"].rsplit("-", 1)[0], f["side"], f["action"], f["price_dollars"], f["contracts"], f["fee_dollars"], role, f["fill_ts"]))
            if f["settled_payout"] is not None and f["side"]:
                out["results"][f["ticker"]] = {"payout_yes": f["settled_payout"] if f["side"] == "yes" else 1.0 - f["settled_payout"], "settled_ts": f.get("settled_ts")}
        if p["source_format"] == "unknown":
            out["warnings"] = [f"{filename or 'This file'} is not an export Iridium can read. It reads Kalshi's Recent Activity CSV, positions CSV and fills JSON, and a Polymarket US trade history CSV."]
    _uids(out["fills"], _SAME)
    _uids(out["cash"], ("kind", "ts", "amount", "fee"))
    for c in out["cash"]:
        c["venue"] = out["venue"]
    out["row_count"] = len(out["fills"])
    return out


def _eastern(v: str) -> Optional[str]:
    try:
        local = datetime.fromisoformat(v.strip()).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (local - eastern_offset(local + timedelta(hours=5))).isoformat()


def _polymarket_us(text: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"venue": "polymarket_us", "source_format": "polymarket_us_csv", "fills": [], "cash": [], "results": {}, "skipped_count": 0, "warnings": []}
    held: Dict[str, float] = defaultdict(float)                     # Yes contracts less No contracts, per market
    settles = []
    num = autopsy._num
    for raw in csv.DictReader(io.StringIO(text)):
        r = {autopsy._norm(k): str(v or "").strip() for k, v in raw.items() if k}
        slug, action, side, n = r.get("market_slug", ""), r.get("action", "").lower(), r.get("side", "").lower(), num(r.get("contracts"))
        if slug and action == "settle":
            settles.append((slug, num(r.get("payout")), n, _eastern(r.get("time_et", ""))))
        elif slug and action in ("buy", "sell") and side in ("yes", "no"):
            held[slug] += (n or 0.0) * (1 if action == "buy" else -1) * (1 if side == "yes" else -1)
            role = r.get("maker_taker", "").lower()
            out["fills"].append(_fill("polymarket_us", slug, r.get("event", ""), side, action, num(r.get("price")), n, num(r.get("fees")), role if role in ("maker", "taker") else "unknown", _eastern(r.get("time_et", ""))))
        else:
            out["skipped_count"] += 1
    for slug, payout, n, ts in settles:
        if payout is None or not n or not held[slug]:
            out["warnings"].append("A settle row could not be read; that market's result is left unknown.")
            continue
        each = min(1.0, max(0.0, payout / n))
        out["results"][slug] = {"payout_yes": each if held[slug] > 0 else 1.0 - each, "settled_ts": ts}
    return out


_STATED = re.compile(r"^(\d\d)([A-Z]{3})(\d\d)(\d\d)(\d\d)[A-Z]")


def _ticker_start(f: Dict[str, Any]) -> Optional[str]:
    """Kalshi writes a baseball game's scheduled start into its ticker, in Eastern time (26MAY012210 = 1 May 2026, 10:10 PM)."""
    m = _STATED.match((f["market_id"].split("-") + [""])[1]) if f["venue"] == "kalshi" and f["sport"] == "mlb" else None
    if not m or m.group(2) not in autopsy.MONTHS:
        return None
    return _eastern(f"20{m.group(1)}-{autopsy.MONTHS[m.group(2)]:02d}-{m.group(3)}T{m.group(4)}:{m.group(5)}:00")


# ------------------------------------------------------------------ the user's own records: editable, never sealed
_PUT = "UPDATE trade_markets SET " + ", ".join(k + "=COALESCE(?, " + k + ")" for k in MARKET_COLS) + " WHERE venue=? AND market_id=?"
_ADD = "INSERT OR IGNORE INTO trade_fills(" + ", ".join(FILL_COLS) + ", filename, imported_at, is_demo) VALUES(" + ",".join("?" * (len(FILL_COLS) + 3)) + ")"


def put_market(store: Any, venue: str, market_id: str, **values: Any) -> None:
    """Set the named facts about a market. A value of None never replaces one that is known."""
    assert set(values) <= set(MARKET_COLS)
    with store.tx() as c:
        c.execute("INSERT OR IGNORE INTO trade_markets(venue, market_id) VALUES(?,?)", (venue, market_id))
        c.execute(_PUT, (*(values.get(k) for k in MARKET_COLS), venue, market_id))


def save(store: Any, parsed: Dict[str, Any], filename: str = "", is_demo: bool = False) -> Dict[str, int]:
    name, now, demo = re.split(r"[\\/]", str(filename or ""))[-1][:200] or None, utcnow().isoformat(), 1 if is_demo else 0
    count = lambda c: c.execute("SELECT COUNT(*) FROM trade_fills").fetchone()[0]
    with store.tx() as c:
        before = count(c)
        c.executemany(_ADD, [(*(f[k] for k in FILL_COLS), name, now, demo) for f in parsed["fills"]])
        c.executemany("INSERT OR IGNORE INTO trade_cash(uid, venue, kind, amount, fee, ts, is_demo) VALUES(?,?,?,?,?,?,?)",
                      [(x["uid"], x["venue"], x["kind"], x["amount"], x["fee"], x["ts"], demo) for x in parsed["cash"]])
        c.executemany("INSERT OR IGNORE INTO trade_markets(venue, market_id) VALUES(?,?)", sorted({(f["venue"], f["market_id"]) for f in parsed["fills"]}))
        for market, start in {(f["market_id"], _ticker_start(f)) for f in parsed["fills"]}:
            if start:
                c.execute("UPDATE trade_markets SET start_ts=?, start_from='ticker' WHERE market_id=? AND start_ts IS NULL", (start, market))
        c.executemany("UPDATE trade_markets SET payout_yes=?, settled_ts=?, result_from='file' WHERE venue=? AND market_id=? AND payout_yes IS NULL",
                      [(r["payout_yes"], r["settled_ts"], parsed["venue"], m) for m, r in parsed["results"].items()])
        new = count(c) - before
    return {"new_fills": new, "known_fills": len(parsed["fills"]) - new}


def fills(store: Any, demo: bool = False) -> List[Dict[str, Any]]:
    """The user's own fills, or the labelled sample's: never both."""
    return [dict(r) for r in store.query("SELECT * FROM trade_fills WHERE is_demo=? ORDER BY ts, rowid", (int(demo),))]


def cash(store: Any, demo: bool = False) -> List[Dict[str, Any]]:
    return [dict(r) for r in store.query("SELECT * FROM trade_cash WHERE is_demo=? ORDER BY ts", (int(demo),))]


def seed_demo(store: Any) -> None:
    """The Autopsy's labelled sample as a trade history, with its made-up starts and closes. No trade here was ever placed."""
    rows, close = [], {}
    for f in autopsy.demo_fills():
        rows.append(_fill("kalshi", f["ticker"], "Sample Game", f["side"], f["action"], f["price_dollars"], f["contracts"], f["fee_dollars"], "taker" if f["fee_role"] == "taker" else "maker", f["fill_ts"]))
        ref = f["raw"].get("demo_reference")
        close[f["ticker"]] = {"payout_yes": f["settled_payout"], "result_from": "sample", "fetched_at": f["fill_ts"], "legs": None if ref else 3, "settled_ts": f["fill_ts"]}
        if ref:
            last = [v for t, v in ref["path"] if t < ref["commence"]][-1]
            close[f["ticker"]].update(start_ts=ref["commence"], start_from="sample", venue_bid=last - 0.01, venue_ask=last + 0.01, settled_ts=(parse_iso(ref["commence"]) + timedelta(hours=3)).isoformat())
    _uids(rows, _SAME)
    save(store, {"venue": "kalshi", "fills": rows, "cash": [], "results": {}}, "Sample data", is_demo=True)
    for market, facts in close.items():
        put_market(store, "kalshi", market, **facts)


def markets(store: Any) -> Dict[str, Dict[str, Any]]:
    return {r["market_id"]: dict(r) for r in store.query("SELECT * FROM trade_markets")}


def forget(store: Any) -> None:
    """Delete the whole imported history, the older fill reports included."""
    with store.tx() as c:
        for sql in ("DELETE FROM trade_fills", "DELETE FROM trade_cash", "DELETE FROM trade_markets", "DELETE FROM imported_fills", "DELETE FROM import_batches"):
            c.execute(sql)


# ------------------------------------------------------------------ results, starts and closing prices, from the venue that holds them
# On a "plus" spread (asc-...-pos-1pt5) the public API's long side is the other side of the export's "yes": its settlement was the
# opposite of the file's in all 32 checked on 15 December 2026, and the same in the other 141 markets of every kind.
_FLIPPED = re.compile(r"^asc-.*-pos-")


def fetch_markets(store: Any, settings: Any, http: Any = None, pause: float = 0.25, progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, Any]:
    """Ask each venue, once per market, how it settled, when its game started, and the last quote at least one minute before that start.
    A market that could not be read stays unknown and is asked for again next time."""
    if not sources.direct_venue_allowed(settings):
        return {"fetched": 0, "failed": 0, "refused": sources.SOURCES["kalshi"].why}
    kalshi = Kalshi(settings.kalshi_base_url, http=http or Http(store, source="kalshi", settings=settings))
    poly = PolymarketUS(http or Http(store, source="polymarket_us", settings=settings))
    todo = store.query("SELECT DISTINCT m.*, f.sport, f.market_type, f.event FROM trade_markets m JOIN trade_fills f ON f.venue=m.venue AND f.market_id=m.market_id "
                       "WHERE f.is_demo=0 AND (m.fetched_at IS NULL OR m.payout_yes IS NULL)")
    done = failed = 0
    starts: Dict[str, Optional[str]] = {}
    listed: Dict[str, Dict[str, Any]] = {}
    tickers = [m["market_id"] for m in todo if m["venue"] == "kalshi"]
    for i in range(0, len(tickers), 40):
        try:
            listed.update(kalshi.past_markets(tickers[i:i + 40]))
        except (RuntimeError, HttpError, OSError):
            pass
        time.sleep(pause)
    for row in todo:
        m = dict(row)
        game = m["sport"] not in ("crypto", "not sport", "parlay") and m["market_type"] != "future"
        facts: Dict[str, Any] = {"start_ts": m["start_ts"]}
        try:
            if m["venue"] == "kalshi":
                k = listed[m["market_id"]]
                paid = {"yes": 1.0, "no": 0.0}.get(str(k.get("result") or "").lower(), k.get("settlement_value_dollars") if k.get("result") else None)
                facts.update(title=k.get("title"), payout_yes=None if paid is None else float(paid), settled_ts=k.get("close_time"), legs=len(k.get("mve_selected_legs") or []) or None)
                if game and not m["start_ts"]:
                    event = k.get("event_ticker") or m["event"]
                    if event not in starts:
                        starts[event] = kalshi.game_start(event)
                    facts.update(start_ts=starts[event], start_from="kalshi")
                venue: Any = kalshi
            else:
                venue = poly
                try:
                    p = poly.market(m["market_id"])
                except HttpError as e:
                    if e.status != 404:
                        raise
                    p = {}
                facts.update(title=p.get("question"), start_ts=p.get("gameStartTime") if game else None, start_from="polymarket")
                if m["payout_yes"] is None:
                    try:
                        long = poly.settlement(m["market_id"])
                        facts["payout_yes"] = 1.0 - long if long is not None and _FLIPPED.match(m["market_id"]) else long
                    except HttpError as e:
                        if e.status != 404:
                            raise
            if m["payout_yes"] is not None:
                facts.pop("payout_yes", None)                # the file's own settlement row stands
                facts.pop("settled_ts", None)
            elif facts.get("payout_yes") is not None:
                facts["result_from"] = m["venue"]
            if facts["start_ts"]:
                start = parse_iso(str(facts["start_ts"]))
                facts["start_ts"], end = start.isoformat(), int(start.timestamp()) - 60
                q = venue.last_quote(m["market_id"], end - 3540, end)
                if q and m["venue"] == "polymarket_us" and _FLIPPED.match(m["market_id"]):
                    q = (round(1.0 - q[1], 6), round(1.0 - q[0], 6), q[2])
                if q:
                    facts.update(venue_bid=q[0], venue_ask=q[1], venue_close_ts=datetime.fromtimestamp(q[2], timezone.utc).isoformat())
            else:
                facts.pop("start_from", None)
            if m["start_ts"]:
                facts.pop("start_from", None)
            put_market(store, m["venue"], m["market_id"], fetched_at=utcnow().isoformat(), **facts)
            done += 1
        except (KeyError, ValueError, RuntimeError, HttpError, OSError):
            failed += 1
        if progress:
            progress(done + failed, len(todo))
        time.sleep(pause)
    return {"fetched": done, "failed": failed, "refused": None}
