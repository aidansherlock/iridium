"""
Kalshi order-book and trade logger. Research data only: it reads Kalshi's PUBLIC market data (no account, no key) and
writes to its own file, data/orderbook.db. It places nothing and contains no order code of any kind.

What it keeps, for the game-winner markets of the configured leagues:

  series      each series' fee settings as the API reports them (fee_type, fee_multiplier)
  markets     one row per Kalshi market (one per team per game) and the Iridium game it is matched to, or why it is not
  snapshots   the order book, the 10 best bids per side EXACTLY as received, plus the total resting size per side
  trades      every public trade, keyed by Kalshi's trade id so a repeated poll never stores a trade twice
  gaps        every window that was missed (a failed request, a rate limit, the logger not running), never skipped silently

The book has BIDS only. An ask is the other side's bid seen from across: a YES ask at price X is a NO bid at 1 - X, same
size. Raw bids are stored; `asks()` derives the asks when the data is read. Prices are dollar strings ("0.3900") and
sizes are decimal strings ("96.00"), as Kalshi sends them (checked against the live API on 2026-11-27).

Matching is strict. A Kalshi game event is matched to an Iridium game only when both of its sides name the two teams of
exactly ONE tracked game of that league whose start agrees with Kalshi's. Anything else stays unmatched, with the
reason, and is shown on the status panel. Nothing is guessed.

Kalshi's start time is the `start_date` of the game's milestone (GET /events?with_milestones=true), which Kalshi keeps
current when a game is moved. A market itself carries only expected_expiration_time, which is usually the start + 3 h
but not always (2026-11-27: 48 of 79 open college football games, 23 of 26 NFL games, 165 of 168 college basketball
games; the NFL misses were flexed games whose expiration had not been updated). It is the fallback when no milestone exists.

Cadence: a snapshot and a trade poll every KALSHI_SNAP_FAR_SEC while the game is more than KALSHI_NEAR_WINDOW_HOURS away,
every KALSHI_SNAP_NEAR_SEC inside that window, stopping at the scheduled start (pregame only).
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ..models import parse_iso, utcnow

log = logging.getLogger("iridium.orderbook")

LEVELS = 10                 # best bids kept per side
BATCH = 100                 # tickers per GET /markets/orderbooks (the documented maximum)
TICK_S = 10.0               # how often the loop looks for work
TRADE_BUDGET_S = 20.0       # wall-clock spent on trade polls in one pass before going back to snapshots
RETRY_S = 60.0              # a market whose request failed is not asked again sooner than this
STANDBY_S = 30.0            # a logger standing by looks again this often
HEARTBEAT_S = 90.0          # another logger with a heartbeat younger than this owns the file
START_TOL_MIN = 90.0        # a tracked game matches when its start is within this many minutes of Kalshi's published start
KALSHI_GAME_HOURS = 3.0     # no milestone: the start is estimated as expected_expiration_time - 3 h (the usual case, not a rule)
START_WINDOW_H = (1.0, 6.0)  # no milestone: a tracked game matches when the expected expiration is this many hours after its start

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (series TEXT PRIMARY KEY, sport TEXT, title TEXT, fee_type TEXT, fee_multiplier REAL, checked_ts TEXT);
CREATE TABLE IF NOT EXISTS markets (
  ticker TEXT PRIMARY KEY, event_ticker TEXT NOT NULL, series TEXT NOT NULL, sport TEXT NOT NULL, title TEXT, side_name TEXT,
  est_start TEXT, start_source TEXT, expected_expiration TEXT, status TEXT, fee_type TEXT, fee_multiplier REAL,
  match_status TEXT NOT NULL DEFAULT 'unmatched', match_reason TEXT, iridium_event_id TEXT, iridium_side TEXT, commence TEXT, matched_ts TEXT,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, final_trades_ts TEXT);
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, ts TEXT NOT NULL, yes_bids TEXT NOT NULL, no_bids TEXT NOT NULL,
  yes_total REAL NOT NULL, no_total REAL NOT NULL, yes_levels INTEGER NOT NULL, no_levels INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS snapshots_ticker_ts ON snapshots(ticker, ts);
CREATE TABLE IF NOT EXISTS trades (
  trade_id TEXT PRIMARY KEY, ticker TEXT NOT NULL, created_time TEXT NOT NULL, yes_price TEXT, no_price TEXT, count TEXT,
  taker_side TEXT, is_block INTEGER, logged_ts TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS trades_ticker_time ON trades(ticker, created_time);
CREATE TABLE IF NOT EXISTS gaps (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, ticker TEXT, n_markets INTEGER, from_ts TEXT, to_ts TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, snapshots INTEGER NOT NULL DEFAULT 0, trades INTEGER NOT NULL DEFAULT 0, gaps INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


# ------------------------------------------------------------------ settings
def allowed(settings: Any) -> Tuple[bool, str]:
    """May this build call Kalshi at all? Never in demo mode (demo makes no network calls), and, in a build that has the
    licence gate, only in personal mode (Kalshi's own API is not for a paid build without written permission)."""
    if getattr(settings, "demo", False):
        return False, "demo mode makes no network calls"
    try:
        from ..data.sources import direct_venue_allowed
    except ImportError:
        return True, ""
    return (True, "") if direct_venue_allowed(settings) else (False, "direct venue APIs are off in this licence mode")


def enabled(settings: Any) -> bool:
    """Does `serve` start the logger? KALSHI_LOGGER_ENABLED (default true), and only with live games to match."""
    return bool(getattr(settings, "kalshi_logger_enabled", True)) and settings.mode() == "live" and allowed(settings)[0]


def db_path(settings: Any) -> Path:
    return Path(getattr(settings, "orderbook_db", None) or (Path(settings.db_path).parent / "orderbook.db"))


def series_map(settings: Any) -> List[Tuple[str, str]]:
    """KALSHI_LOGGER_SERIES, e.g. "nba:KXNBAGAME,nhl:KXNHLGAME": (Iridium sport, Kalshi series). Adding MLB is adding "mlb:KXMLBGAME"."""
    out = []
    for part in getattr(settings, "kalshi_logger_series", None) or []:
        sport, _, series = str(part).partition(":")
        if sport.strip() and series.strip():
            out.append((sport.strip().lower(), series.strip().upper()))
    return out


# ------------------------------------------------------------------ the book
def _dec(v: Any) -> Decimal:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def asks(yes_bids: Iterable[Iterable[Any]], no_bids: Iterable[Iterable[Any]]) -> Dict[str, List[List[str]]]:
    """Asks implied by the bids, best (lowest) first. A YES ask at X is a NO bid at 1 - X with the same size, and the reverse."""
    def flip(bids: Iterable[Iterable[Any]]) -> List[List[str]]:
        out = [[str(Decimal(1) - _dec(b[0])), str(b[1])] for b in (list(x) for x in bids) if len(b) >= 2]
        return sorted(out, key=lambda a: Decimal(a[0]))
    return {"yes": flip(no_bids), "no": flip(yes_bids)}


def top_of_book(raw: Any) -> Dict[str, Any]:
    """One side's bids as received (ascending price) -> the best LEVELS of them, still exactly as received, and the totals."""
    levels = [list(x) for x in (raw or []) if isinstance(x, (list, tuple)) and len(x) >= 2]
    return {"bids": levels[-LEVELS:], "total": float(sum(_dec(x[1]) for x in levels)), "n": len(levels)}


# ------------------------------------------------------------------ matching
def _toks(name: str) -> List[str]:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii").lower()
    toks = re.sub(r"[^a-z0-9 ]", " ", s).split()
    return [("state" if (t == "st" and i > 0) else t) for i, t in enumerate(toks)]     # "Ohio St." is "Ohio State"; "St. Louis" stays


# words that make "X <word> ..." a different school from "X": Ohio / Ohio State, Virginia / Virginia Tech, Kansas / Kansas City
QUALIFIERS = {"state", "tech", "university", "college", "city", "southern", "northern", "eastern", "western", "central", "international", "atlantic",
              "coastal", "coast", "valley", "christian", "poly", "baptist", "wesleyan", "methodist", "upstate", "marymount", "chicago"}


def team_matches(kalshi_name: str, team: str) -> bool:
    """Does Kalshi's short name ("Miami", "Los Angeles C", "Ohio St.") name this full team ("Miami Heat", "Los Angeles Clippers")?
    The short name must be the START of the full name, and what is left must be a nickname of one or two words: never a
    word that makes it another school, never a two-letter code ("Miami (OH)"). A trailing single letter is the nickname's initial."""
    k, t = _toks(kalshi_name), _toks(team)

    def rest_ok(rest: List[str], initial: Optional[str]) -> bool:
        if not rest:
            return initial is None
        if len(rest) > 2 or any(w in QUALIFIERS or len(w) <= 2 for w in rest):
            return False
        return initial is None or rest[0].startswith(initial)

    if not k or not t:
        return False
    if t[:len(k)] == k and rest_ok(t[len(k):], None):
        return True
    if len(k) >= 2 and len(k[-1]) == 1:
        head = k[:-1]
        return t[:len(head)] == head and rest_ok(t[len(head):], k[-1])
    return False


def match_event(sides: List[str], sport: str, expected_expiration: Optional[str], games: List[Dict[str, Any]],
                start: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], Dict[str, str], str]:
    """(the one tracked game this Kalshi event is, {side name: "home" | "away"}, reason). No game = unmatched, with the reason.
    `start` is Kalshi's published start (the milestone). Without it the expected expiration is used, with a wide window."""
    if len(sides) != 2 or not all(sides) or sides[0] == sides[1]:
        return None, {}, "not a two-sided game market"
    try:
        kstart = parse_iso(start) if start else None
        exp = parse_iso(expected_expiration) if expected_expiration else None
    except ValueError:
        return None, {}, "Kalshi's start or expiration time is unreadable"
    if kstart is None and exp is None:
        return None, {}, "Kalshi gave no start time and no expected expiration time"
    a, b = sides
    hits: List[Tuple[Dict[str, Any], Dict[str, str]]] = []
    for g in games:
        if g["sport"] != sport:
            continue
        commence = parse_iso(g["commence"])
        if kstart is not None:
            if abs((commence - kstart).total_seconds()) > START_TOL_MIN * 60:
                continue
        elif exp is not None:
            hours = (exp - commence).total_seconds() / 3600.0
            if not START_WINDOW_H[0] <= hours <= START_WINDOW_H[1]:
                continue
        one = team_matches(a, g["home"]) and team_matches(b, g["away"])
        two = team_matches(a, g["away"]) and team_matches(b, g["home"])
        if one and two:
            return None, {}, "both sides fit both teams"
        if one:
            hits.append((g, {a: "home", b: "away"}))
        elif two:
            hits.append((g, {a: "away", b: "home"}))
    if len(hits) == 1:
        return hits[0][0], hits[0][1], "teams and start time"
    if hits:
        return None, {}, f"{len(hits)} tracked games fit (same teams, close start times)"
    return None, {}, "no tracked game with these two teams near this start time"


def iridium_games(main_db: Path, now: datetime) -> List[Dict[str, Any]]:
    """Upcoming live games Iridium tracks, read from the main database READ-ONLY (never opened for writing, never migrated)."""
    main_db = Path(main_db)
    if not main_db.exists():
        return []
    con = sqlite3.connect(main_db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    try:
        rows = con.execute("SELECT id, sport, home, away, commence FROM events WHERE environment='live' AND commence > ? ORDER BY commence", ((now - timedelta(hours=1)).isoformat(),)).fetchall()
    except sqlite3.Error as e:
        log.warning("could not read Iridium's games: %s", e)
        rows = []
    finally:
        con.close()
    return [{"id": r[0], "sport": r[1], "home": r[2], "away": r[3], "commence": r[4]} for r in rows]


# ------------------------------------------------------------------ storage
def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    if "start_source" not in {r[1] for r in con.execute("PRAGMA table_info(markets)")}:      # a file made before the column existed: add it, change nothing else
        con.execute("ALTER TABLE markets ADD COLUMN start_source TEXT")
    return con


class tx:
    """BEGIN ... COMMIT, or ROLLBACK when the block raises."""

    def __init__(self, con: sqlite3.Connection):
        self.con = con

    def __enter__(self) -> sqlite3.Connection:
        self.con.execute("BEGIN")
        return self.con

    def __exit__(self, exc_type: Any, *a: Any) -> bool:
        self.con.execute("ROLLBACK" if exc_type else "COMMIT")
        return False


def _bump(con: sqlite3.Connection, now: datetime, snapshots: int = 0, trades: int = 0, gaps: int = 0) -> None:
    con.execute("INSERT INTO daily(day, snapshots, trades, gaps) VALUES(?,?,?,?) ON CONFLICT(day) DO UPDATE SET snapshots=snapshots+excluded.snapshots, "
                "trades=trades+excluded.trades, gaps=gaps+excluded.gaps", (now.date().isoformat(), snapshots, trades, gaps))


def add_gap(con: sqlite3.Connection, now: datetime, kind: str, reason: str, ticker: Optional[str] = None, n_markets: Optional[int] = None,
            from_ts: Optional[str] = None, to_ts: Optional[str] = None) -> None:
    con.execute("INSERT INTO gaps(ts, kind, ticker, n_markets, from_ts, to_ts, reason) VALUES(?,?,?,?,?,?,?)", (now.isoformat(), kind, ticker, n_markets, from_ts, to_ts, str(reason)[:300]))
    _bump(con, now, gaps=1)


def save_snapshot(con: sqlite3.Connection, ticker: str, ts: datetime, book: Dict[str, Any]) -> None:
    """One order book as received. `book` is Kalshi's orderbook object: {"yes_dollars": [[price, size], ...], "no_dollars": [...]}."""
    y, n = top_of_book(book.get("yes_dollars", book.get("yes"))), top_of_book(book.get("no_dollars", book.get("no")))
    con.execute("INSERT INTO snapshots(ticker, ts, yes_bids, no_bids, yes_total, no_total, yes_levels, no_levels) VALUES(?,?,?,?,?,?,?,?)",
                (ticker, ts.isoformat(), json.dumps(y["bids"], separators=(",", ":")), json.dumps(n["bids"], separators=(",", ":")), y["total"], n["total"], y["n"], n["n"]))
    _bump(con, ts, snapshots=1)


def save_trades(con: sqlite3.Connection, trades: Iterable[Dict[str, Any]], now: datetime) -> int:
    """Insert trades; one already stored (same trade id) is ignored. Returns how many were new."""
    new = 0
    for t in trades:
        if not t.get("trade_id") or not t.get("ticker"):
            continue
        cur = con.execute("INSERT OR IGNORE INTO trades(trade_id, ticker, created_time, yes_price, no_price, count, taker_side, is_block, logged_ts) VALUES(?,?,?,?,?,?,?,?,?)",
                          (t["trade_id"], t["ticker"], t.get("created_time") or "", _s(t.get("yes_price_dollars", t.get("yes_price"))), _s(t.get("no_price_dollars", t.get("no_price"))),
                           _s(t.get("count_fp", t.get("count"))), t.get("taker_side"), 1 if t.get("is_block_trade") else 0, now.isoformat()))
        new += cur.rowcount
    if new:
        _bump(con, now, trades=new)
    return new


def _s(v: Any) -> Optional[str]:
    return None if v is None else str(v)


def read_snapshot(row: Any) -> Dict[str, Any]:
    """A stored snapshot row with its bids parsed and its asks derived."""
    d = dict(row)
    d["yes_bids"], d["no_bids"] = json.loads(d["yes_bids"]), json.loads(d["no_bids"])
    d["asks"] = asks(d["yes_bids"], d["no_bids"])
    return d


# ------------------------------------------------------------------ Kalshi's public API
class Feed:
    """The four public calls the logger makes. `pause` spaces requests out; the HTTP client already waits on a 429 and retries."""

    def __init__(self, base: str, http: Any = None, pause: float = 0.25):
        if http is None:
            from ..data.http import Http
            http = Http(None, timeout=20, retries=2)
        self.base, self.http, self.pause = base.rstrip("/"), http, pause

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self.pause:
            time.sleep(self.pause)
        d = self.http.get_json(self.base + path, params)
        return d if isinstance(d, dict) else {}

    def series(self, series: str) -> Dict[str, Any]:
        return self._get(f"/series/{series}").get("series") or {}

    def events(self, series: str) -> List[Dict[str, Any]]:
        """Open events with their markets. Each event gains "start_date" when exactly one start is published for it (its milestone)."""
        out: List[Dict[str, Any]] = []
        starts: Dict[str, set] = {}
        cursor = None
        for _ in range(50):
            d = self._get("/events", {"series_ticker": series, "status": "open", "with_nested_markets": "true", "with_milestones": "true", "limit": 200, "cursor": cursor})
            out.extend(d.get("events") or [])
            for m in d.get("milestones") or []:
                if m.get("start_date"):
                    for et in (m.get("primary_event_tickers") or []) + (m.get("related_event_tickers") or []):
                        starts.setdefault(et, set()).add(m["start_date"])
            cursor = d.get("cursor")
            if not cursor:
                break
        for ev in out:
            s = starts.get(ev.get("event_ticker") or "")
            if s and len(s) == 1 and not ev.get("start_date"):
                ev["start_date"] = next(iter(s))
        return out

    def orderbooks(self, tickers: List[str]) -> Dict[str, Dict[str, Any]]:
        d = self._get("/markets/orderbooks", {"tickers": list(tickers)})
        return {o["ticker"]: (o.get("orderbook_fp") or o.get("orderbook") or {}) for o in d.get("orderbooks") or [] if o.get("ticker")}

    def trades(self, ticker: str, min_ts: Optional[int] = None, max_pages: int = 100) -> Iterable[List[Dict[str, Any]]]:
        """Pages of trades, newest first. Raises OverflowError after max_pages so a truncated backfill is logged, not hidden."""
        cursor = None
        for _ in range(max_pages):
            d = self._get("/markets/trades", {"ticker": ticker, "limit": 1000, "min_ts": min_ts, "cursor": cursor})
            page = d.get("trades") or []
            if page:
                yield page
            cursor = d.get("cursor")
            if not cursor or not page:
                return
        raise OverflowError(f"more than {max_pages} pages of trades")


# ------------------------------------------------------------------ discovery
def discover(con: sqlite3.Connection, feed: Feed, settings: Any, now: datetime, games: Optional[List[Dict[str, Any]]] = None) -> Dict[str, int]:
    """Find the open game markets of each configured series, store them, and match each to a tracked Iridium game or say why not."""
    games = iridium_games(settings.db_path, now) if games is None else games
    out = {"markets": 0, "matched": 0, "unmatched": 0}
    for sport, series in series_map(settings):
        try:
            s = feed.series(series)
            events = feed.events(series)
        except Exception as e:                              # noqa: BLE001  one league failing must not stop the others
            add_gap(con, now, "discovery", f"{series}: {e}")
            continue
        fee_type, fee_mult = s.get("fee_type"), s.get("fee_multiplier")
        con.execute("INSERT INTO series(series, sport, title, fee_type, fee_multiplier, checked_ts) VALUES(?,?,?,?,?,?) ON CONFLICT(series) DO UPDATE SET "
                    "sport=excluded.sport, title=excluded.title, fee_type=excluded.fee_type, fee_multiplier=excluded.fee_multiplier, checked_ts=excluded.checked_ts",
                    (series, sport, s.get("title"), fee_type, fee_mult, now.isoformat()))
        with tx(con):
            for ev in events:
                markets = [m for m in ev.get("markets") or [] if m.get("ticker")]
                sides = [str(m.get("yes_sub_title") or "") for m in markets]
                exp = next((m.get("expected_expiration_time") for m in markets if m.get("expected_expiration_time")), None)
                published = ev.get("start_date")
                game, side_of, reason = match_event(sides, sport, exp, games, start=published)
                est, source = None, None
                try:
                    if published:
                        est, source = parse_iso(published).isoformat(), "kalshi_milestone"
                    elif exp:
                        est, source = (parse_iso(exp) - timedelta(hours=KALSHI_GAME_HOURS)).isoformat(), "expiration_minus_3h"
                except ValueError:
                    pass
                for m in markets:
                    out["markets"] += 1
                    con.execute("INSERT INTO markets(ticker, event_ticker, series, sport, title, side_name, est_start, start_source, expected_expiration, status, fee_type, fee_multiplier, match_reason, first_seen, last_seen) "
                                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ticker) DO UPDATE SET title=excluded.title, side_name=excluded.side_name, est_start=excluded.est_start, start_source=excluded.start_source, "
                                "expected_expiration=excluded.expected_expiration, status=excluded.status, fee_type=excluded.fee_type, fee_multiplier=excluded.fee_multiplier, last_seen=excluded.last_seen, "
                                "match_reason=CASE WHEN markets.match_status='matched' THEN markets.match_reason ELSE excluded.match_reason END",
                                (m["ticker"], ev.get("event_ticker") or m.get("event_ticker") or "", series, sport, ev.get("title"), m.get("yes_sub_title"), est, source, exp, m.get("status"), fee_type, fee_mult,
                                 reason, now.isoformat(), now.isoformat()))
                    if game is not None:
                        # a match is stored once and kept; only the game's start time is refreshed, and only for the same game
                        con.execute("UPDATE markets SET match_status='matched', match_reason=?, iridium_event_id=?, iridium_side=?, commence=?, matched_ts=COALESCE(matched_ts, ?) "
                                    "WHERE ticker=? AND (iridium_event_id IS NULL OR iridium_event_id=?)",
                                    (reason, game["id"], side_of.get(str(m.get("yes_sub_title") or "")), game["commence"], now.isoformat(), m["ticker"], game["id"]))
    for r in con.execute("SELECT match_status, COUNT(*) AS n FROM markets WHERE COALESCE(commence, est_start) > ? GROUP BY match_status", (now.isoformat(),)):
        out[r["match_status"]] = r["n"]
    con.execute("INSERT INTO meta(key, value) VALUES('last_discovery', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (now.isoformat(),))
    return out


# ------------------------------------------------------------------ the loop
class Logger:
    def __init__(self, settings: Any, feed: Optional[Feed] = None, con: Optional[sqlite3.Connection] = None, now_fn: Callable[[], datetime] = utcnow):
        self.settings, self.now_fn = settings, now_fn
        self.con = con or connect(db_path(settings))
        self.feed = feed or Feed(getattr(settings, "kalshi_base_url", "https://api.elections.kalshi.com/trade-api/v2"), pause=float(getattr(settings, "kalshi_request_gap_sec", 0.25)))
        self.token = uuid.uuid4().hex
        self.far, self.near = float(getattr(settings, "kalshi_snap_far_sec", 900)), float(getattr(settings, "kalshi_snap_near_sec", 120))
        self.window_h = float(getattr(settings, "kalshi_near_window_hours", 3))
        self.discovery_s = float(getattr(settings, "kalshi_discovery_sec", 900))
        self.log_unmatched = bool(getattr(settings, "kalshi_log_unmatched", False))
        self.last_snap: Dict[str, datetime] = {r["ticker"]: parse_iso(r["ts"]) for r in self.con.execute("SELECT ticker, MAX(ts) AS ts FROM snapshots GROUP BY ticker")}
        self.last_try: Dict[str, datetime] = {}
        self.last_trade: Dict[str, Optional[str]] = {}
        self.trade_queue: Dict[str, datetime] = {}          # markets snapshotted and waiting for their trade poll -> game start
        self.last_discovery: Optional[datetime] = None
        self.backoff_until: Optional[datetime] = None
        self.backoff_s = 0.0

    # --- one writer at a time
    def own(self, now: datetime) -> bool:
        """True when this logger holds the file. A second logger (serve and the standalone command both running) stands by."""
        row = self.con.execute("SELECT value FROM meta WHERE key='heartbeat'").fetchone()
        if row:
            try:
                hb = json.loads(row["value"])
                if hb.get("token") != self.token and (now - parse_iso(hb["ts"])).total_seconds() < HEARTBEAT_S:
                    return False
            except (ValueError, KeyError, TypeError):
                pass
        self.beat(now)
        return True

    def beat(self, now: Optional[datetime] = None) -> None:
        """Say "still here". Also called between trade polls, so a long backfill never looks like a logger that died."""
        self.con.execute("INSERT INTO meta(key, value) VALUES('heartbeat', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (json.dumps({"token": self.token, "pid": os.getpid(), "ts": (now or self.now_fn()).isoformat()}),))

    def interval(self, start: datetime, now: datetime) -> float:
        return self.near if (start - now).total_seconds() <= self.window_h * 3600 else self.far

    def tracked(self, now: datetime) -> List[Dict[str, Any]]:
        """Markets to log now: matched ones before their game's start, and (only if asked) unmatched ones before Kalshi's estimated start."""
        rows = self.con.execute("SELECT ticker, match_status, commence, est_start FROM markets WHERE (match_status='matched' AND commence > ?) OR (match_status<>'matched' AND est_start > ?)",
                                (now.isoformat(), now.isoformat())).fetchall()
        out = []
        for r in rows:
            if r["match_status"] != "matched" and not self.log_unmatched:
                continue
            out.append({"ticker": r["ticker"], "start": parse_iso(r["commence"] if r["match_status"] == "matched" else r["est_start"])})
        return out

    def due(self, now: datetime) -> List[Dict[str, Any]]:
        out = []
        for m in self.tracked(now):
            t, every = m["ticker"], self.interval(m["start"], now)
            last, tried = self.last_snap.get(t), self.last_try.get(t)
            if tried and (now - tried).total_seconds() < RETRY_S:
                continue
            if last is None or (now - last).total_seconds() >= every - 1:
                out.append({**m, "every": every, "last": last})
        return out

    def _failed(self, now: datetime) -> None:
        self.backoff_s = min(300.0, max(15.0, self.backoff_s * 2))
        self.backoff_until = now + timedelta(seconds=self.backoff_s)

    def cycle(self, now: Optional[datetime] = None) -> Dict[str, int]:
        """One pass: discovery when it is due, then a snapshot and a trade poll for every market that is due. Never raises."""
        now = now or self.now_fn()
        out = {"snapshots": 0, "trades": 0, "gaps": 0}
        if self.backoff_until and now < self.backoff_until:
            return out
        if self.last_discovery is None or (now - self.last_discovery).total_seconds() >= self.discovery_s:
            self.last_discovery = now
            try:
                discover(self.con, self.feed, self.settings, now)
            except Exception as e:                          # noqa: BLE001
                add_gap(self.con, now, "discovery", str(e))
                out["gaps"] += 1
        due = self.due(now)
        # a window that passed with no snapshot (the logger was off, or fell behind) is written down once, not skipped
        late = [m for m in due if m["last"] is not None and (now - m["last"]).total_seconds() > 2 * max(m["every"], self.interval(m["start"], m["last"]))]
        if late:
            add_gap(self.con, now, "missed", "no snapshot for more than two intervals (logger not running, or behind)", n_markets=len(late),
                    from_ts=min(m["last"] for m in late).isoformat(), to_ts=now.isoformat())
            out["gaps"] += 1
        tickers = [m["ticker"] for m in due]
        starts = {m["ticker"]: m["start"] for m in due}
        for i in range(0, len(tickers), BATCH):
            chunk = tickers[i:i + BATCH]
            for t in chunk:
                self.last_try[t] = now
            try:
                books = self.feed.orderbooks(chunk)
                ts = self.now_fn()                          # when the response arrived
            except Exception as e:                          # noqa: BLE001  a 429 that outlasted the client's retries, or the network
                add_gap(self.con, now, "snapshot", str(e), n_markets=len(chunk))
                out["gaps"] += 1
                self._failed(now)
                break
            self.backoff_s = 0.0
            with tx(self.con):
                for t in chunk:
                    if t in books:
                        save_snapshot(self.con, t, ts, books[t])
                        self.last_snap[t] = ts
                        self.last_try.pop(t, None)
                        self.trade_queue[t] = starts[t]
                        out["snapshots"] += 1
                    else:
                        add_gap(self.con, now, "snapshot", "ticker missing from the batch response", ticker=t)
                        out["gaps"] += 1
        # trades are one request per market, so they are worked through nearest start first for at most TRADE_BUDGET_S a pass;
        # what is left waits for the next pass and the snapshots stay on schedule
        began = time.monotonic()
        for t in sorted(self.trade_queue, key=lambda k: self.trade_queue[k]):
            if time.monotonic() - began > TRADE_BUDGET_S:
                break
            self.beat()
            n = self.poll_trades(t, now)
            if n < 0:
                out["gaps"] += 1
                self._failed(now)
                break
            del self.trade_queue[t]
            out["trades"] += n
        else:
            out["trades"] += self.final_trades(now)
        return out

    def poll_trades(self, ticker: str, now: datetime) -> int:
        """New trades for one market since the last one stored (a few seconds of overlap; the trade id removes repeats). -1 on failure."""
        if ticker not in self.last_trade:
            row = self.con.execute("SELECT MAX(created_time) AS t FROM trades WHERE ticker=?", (ticker,)).fetchone()
            self.last_trade[ticker] = row["t"] if row else None
        last = self.last_trade[ticker]
        min_ts = None
        if last:
            try:
                min_ts = int(parse_iso(last).timestamp()) - 5
            except ValueError:
                min_ts = None
        new, newest = 0, last
        try:
            for page in self.feed.trades(ticker, min_ts):
                new += save_trades(self.con, page, now)
                top = max((t.get("created_time") or "") for t in page)
                newest = max(newest or "", top)
        except Exception as e:                              # noqa: BLE001
            add_gap(self.con, now, "trades", str(e), ticker=ticker)
            if newest:
                self.last_trade[ticker] = newest
            return -1
        self.last_trade[ticker] = newest
        return new

    def final_trades(self, now: datetime) -> int:
        """A market whose game has started gets one last trade poll, so every pregame trade is in, and is then finished."""
        rows = self.con.execute("SELECT ticker FROM markets WHERE final_trades_ts IS NULL AND ((match_status='matched' AND commence <= ?) OR (match_status<>'matched' AND est_start <= ?)) "
                                "AND EXISTS (SELECT 1 FROM snapshots s WHERE s.ticker = markets.ticker) LIMIT 50", (now.isoformat(), now.isoformat())).fetchall()
        total = 0
        for r in rows:
            n = self.poll_trades(r["ticker"], now)
            if n < 0:
                break
            total += n
            self.con.execute("UPDATE markets SET final_trades_ts=? WHERE ticker=?", (now.isoformat(), r["ticker"]))
        return total

    def run(self, stop: Optional[threading.Event] = None, max_seconds: Optional[float] = None, standby: bool = False) -> str:
        """Log until stopped. Only one logger writes a file at a time: a second one returns at once, or with `standby` waits
        and takes over when the first stops (so `serve` and a scheduled logger can both be running)."""
        stop = stop or threading.Event()
        started = time.monotonic()
        waiting = False
        while not stop.is_set():
            now = self.now_fn()
            if not self.own(now):
                if not standby:
                    return "another logger is already writing this file"
                if not waiting:
                    log.info("another logger is writing this file; standing by")
                    waiting = True
                if max_seconds is not None and time.monotonic() - started >= max_seconds:
                    return "stood by: another logger was writing this file"
                stop.wait(STANDBY_S)
                continue
            if waiting:
                log.info("the other logger stopped; this one is writing now")
                waiting = False
            try:
                r = self.cycle(now)
                if r["snapshots"] or r["trades"] or r["gaps"]:
                    log.info("orderbook logger: %s", r)
            except Exception as e:                          # noqa: BLE001  the loop outlives any single bad pass
                log.warning("orderbook logger pass failed: %s", e)
                try:
                    add_gap(self.con, now, "error", str(e))
                except sqlite3.Error:
                    pass
            if max_seconds is not None and time.monotonic() - started >= max_seconds:
                break
            stop.wait(TICK_S)
        return "stopped"


def start_background(settings: Any) -> Optional[threading.Thread]:
    """Called by `serve`. A daemon thread that can never take the dashboard down: any failure is logged and retried in a minute."""
    if not enabled(settings):
        return None

    def loop() -> None:
        while True:
            try:
                why = Logger(settings).run()
                log.info("orderbook logger: %s", why)
            except Exception as e:                          # noqa: BLE001
                log.warning("orderbook logger stopped: %s", e)
            time.sleep(60)
    t = threading.Thread(target=loop, name="iridium-orderbook", daemon=True)
    t.start()
    return t


# ------------------------------------------------------------------ status
def status(settings: Any, now: Optional[datetime] = None) -> Dict[str, Any]:
    """For the status panel. Reads the file read-only; an absent file is simply "nothing logged yet"."""
    now = now or utcnow()
    path = db_path(settings)
    out: Dict[str, Any] = {"enabled": enabled(settings), "file": path.name, "exists": path.exists(), "running": False, "last_snapshot": None, "markets_tracked": 0, "markets_logged": 0,
                           "unmatched": 0, "unmatched_list": [], "snapshots_today": 0, "trades_today": 0, "gaps_today": 0, "db_bytes": 0,
                           "log_unmatched": bool(getattr(settings, "kalshi_log_unmatched", False)), "day": now.date().isoformat()}
    out["mode"] = "all open game markets" if out["log_unmatched"] else "matched games only"
    out["why_none"] = "The logger has not run yet, so there is no file."
    if not path.exists():
        return out
    out["db_bytes"] = sum(p.stat().st_size for p in (path, Path(str(path) + "-wal")) if p.exists())
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    try:
        n = now.isoformat()
        out["last_snapshot"] = con.execute("SELECT ts FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
        out["last_snapshot"] = out["last_snapshot"]["ts"] if out["last_snapshot"] else None
        out["markets_tracked"] = con.execute("SELECT COUNT(*) FROM markets WHERE match_status='matched' AND commence > ?", (n,)).fetchone()[0]
        out["markets_logged"] = out["markets_tracked"] + (con.execute("SELECT COUNT(*) FROM markets WHERE match_status<>'matched' AND est_start > ?", (n,)).fetchone()[0] if out["log_unmatched"] else 0)
        out["unmatched"] = con.execute("SELECT COUNT(DISTINCT event_ticker) FROM markets WHERE match_status<>'matched' AND est_start > ?", (n,)).fetchone()[0]
        out["unmatched_list"] = [dict(r) for r in con.execute("SELECT event_ticker, sport, MAX(title) AS title, MAX(est_start) AS est_start, MAX(match_reason) AS reason FROM markets "
                                                              "WHERE match_status<>'matched' AND est_start > ? GROUP BY event_ticker, sport ORDER BY est_start LIMIT 25", (n,))]
        if out["markets_logged"]:
            out["why_none"] = ""
        elif not con.execute("SELECT 1 FROM markets WHERE COALESCE(commence, est_start) > ? LIMIT 1", (n,)).fetchone():
            out["why_none"] = "No open game market has been found yet for the configured leagues (the first discovery pass may not have finished)."
        else:
            out["why_none"] = ("No Kalshi game is matched to a game Iridium tracks, and only matched games are logged. A game is tracked once a live scan sees it. "
                               "KALSHI_LOG_UNMATCHED=true logs all open game markets instead.")
        day = con.execute("SELECT snapshots, trades, gaps FROM daily WHERE day=?", (out["day"],)).fetchone()
        if day:
            out["snapshots_today"], out["trades_today"], out["gaps_today"] = day["snapshots"], day["trades"], day["gaps"]
        hb = con.execute("SELECT value FROM meta WHERE key='heartbeat'").fetchone()
        if hb:
            out["running"] = (now - parse_iso(json.loads(hb["value"])["ts"])).total_seconds() < HEARTBEAT_S
        out["series"] = [dict(r) for r in con.execute("SELECT series, sport, fee_type, fee_multiplier FROM series ORDER BY series")]
    except (sqlite3.Error, ValueError, KeyError) as e:
        out["error"] = str(e)
    finally:
        con.close()
    return out
