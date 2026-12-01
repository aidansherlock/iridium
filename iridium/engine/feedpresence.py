"""
Feed presence: which books and which prop markets the feed carried for each game, sweep after sweep, and what came and went.

  feed_presence   one row per game, book and market: how many outcomes it had, when it was first seen and when it was
                  last seen. A book that leaves is not carried forward: its last_seen stays where it was.
  feed_events     `disappeared`   a book (or one of a book's markets) that was in the last sweep of a game is absent now,
                                  with when it was last present and when it was first found absent.
                  `market opened` a market key the league has never carried before appears.

The provider drops a suspended market from its answers after about fifteen minutes, so a disappearance reads
"suspended?" while it is younger than 15 minutes and "removed" after that; if the book quotes again it reads
"returned". A market that a sweep did not ask for is never called disappeared: only markets that some book still
quotes in this sweep (so they were certainly requested) are compared. A book that is gone from every game of a league
is flagged ("BetMGM removed").
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..data.store import Store
from ..markets import book_name
from ..models import Event, parse_iso, utcnow

SUSPENDED_MIN = 15.0


def league_of(event: Event) -> str:
    return event.sport if (event.environment or "live") != "demo" else f"{event.sport} (demo)"


def observe(store: Store, event: Event, rows: List[Dict[str, Any]], captured: datetime, sweep_id: str) -> Dict[str, int]:
    """Record what this sweep carried for the game and log what changed since the game's previous sweep. Idempotent per sweep time."""
    at, league = captured.isoformat(), league_of(event)
    now_have: Dict[tuple, int] = {}
    for r in rows:
        k = (r["book"], r["market_key"])
        now_have[k] = now_have.get(k, 0) + 1
    if not now_have:
        return {"disappeared": 0, "opened": 0}
    prev_rows = [dict(r) for r in store.query("SELECT book, market_key, last_seen FROM feed_presence WHERE event_id=?", (event.id,))]
    earlier = [r["last_seen"] for r in prev_rows if r["last_seen"] < at]
    prev_at = max(earlier) if earlier else None
    prev = {(r["book"], r["market_key"]) for r in prev_rows if prev_at and r["last_seen"] == prev_at}
    books_now = {b for b, _m in now_have}
    markets_now = {m for _b, m in now_have}
    out = {"disappeared": 0, "opened": 0}
    with store.tx() as c:
        # ---- gone: a whole book, or one market of a book that is still here. Only markets this sweep certainly asked for.
        gone_books: Dict[str, List[str]] = {}
        for b, m in sorted(prev):
            if (b, m) in now_have or m not in markets_now:
                continue
            if b not in books_now:
                gone_books.setdefault(b, []).append(m)
            else:
                cur = c.execute("INSERT OR IGNORE INTO feed_events(kind, league, event_id, book, market_key, last_seen, at, note) VALUES('disappeared',?,?,?,?,?,?,?)",
                                (league, event.id, b, m, prev_at, at, f"{book_name(b)} no longer quotes {m} for this game"))
                out["disappeared"] += cur.rowcount
        for b, ms in sorted(gone_books.items()):
            cur = c.execute("INSERT OR IGNORE INTO feed_events(kind, league, event_id, book, market_key, last_seen, at, note) VALUES('disappeared',?,?,?,'*',?,?,?)",
                            (league, event.id, b, prev_at, at, f"{book_name(b)} is gone from this game (it quoted {', '.join(ms)})"))
            out["disappeared"] += cur.rowcount
        # ---- new to the league: a market key no earlier sweep of any game in this league carried
        if c.execute("SELECT 1 FROM feed_presence WHERE league=? AND first_seen<? LIMIT 1", (league, at)).fetchone():
            for m in sorted(markets_now):
                if not c.execute("SELECT 1 FROM feed_presence WHERE league=? AND market_key=? AND first_seen<? LIMIT 1", (league, m, at)).fetchone():
                    b = sorted(bk for bk, mk in now_have if mk == m)[0]
                    cur = c.execute("INSERT OR IGNORE INTO feed_events(kind, league, event_id, book, market_key, last_seen, at, note) VALUES('market opened',?,?,?,?,NULL,?,?)",
                                    (league, event.id, b, m, at, f"{m} appears for the first time in this league (first at {book_name(b)})"))
                    out["opened"] += cur.rowcount
        # ---- presence itself
        for (b, m), n in sorted(now_have.items()):
            c.execute("INSERT INTO feed_presence(league, event_id, book, market_key, n_outcomes, first_seen, last_seen, sweep_id) VALUES(?,?,?,?,?,?,?,?) "
                      "ON CONFLICT(event_id, book, market_key) DO UPDATE SET n_outcomes=excluded.n_outcomes, sweep_id=excluded.sweep_id, league=excluded.league, "
                      "last_seen=MAX(feed_presence.last_seen, excluded.last_seen), first_seen=MIN(feed_presence.first_seen, excluded.first_seen)", (league, event.id, b, m, n, at, at, sweep_id))
    return out


def recent(store: Store, now: Optional[datetime] = None, hours: float = 48.0, limit: int = 50) -> List[Dict[str, Any]]:
    """Recent feed events, newest first, each with its status NOW: suspended? (under 15 min), removed, returned, or market opened."""
    now = now or utcnow()
    out = []
    for r in store.query("SELECT * FROM feed_events WHERE at>=? AND at<=? ORDER BY at DESC, id DESC LIMIT ?", ((now - timedelta(hours=hours)).isoformat(), now.isoformat(), limit)):
        e = dict(r)
        gap = (now - parse_iso(e["at"])).total_seconds() / 60.0
        if e["kind"] == "disappeared":
            if e["market_key"] == "*":
                back = store.query("SELECT 1 FROM feed_presence WHERE event_id=? AND book=? AND last_seen>? AND last_seen<=? LIMIT 1", (e["event_id"], e["book"], e["at"], now.isoformat()))
            else:
                back = store.query("SELECT 1 FROM feed_presence WHERE event_id=? AND book=? AND market_key=? AND last_seen>? AND last_seen<=? LIMIT 1",
                                   (e["event_id"], e["book"], e["market_key"], e["at"], now.isoformat()))
            e["status"] = "returned" if back else ("suspended?" if gap < SUSPENDED_MIN else "removed")
        else:
            e["status"] = e["kind"]
        e["gap_min"] = round(gap, 1)
        e["text"] = f"{e['note']}: {e['status']}" + (f" (last present {e['last_seen']}, absent since {e['at']})" if e["kind"] == "disappeared" else f" (since {e['at']})")
        out.append(e)
    return out


def summary(store: Store, now: Optional[datetime] = None, hours: float = 48.0) -> Dict[str, Any]:
    """For /api/health and the Data Health panel: per league, the books and markets in each game's latest sweep, books gone
    from every game, and the recent disappearances and openings."""
    now = now or utcnow()
    since = (now - timedelta(hours=hours)).isoformat()
    leagues: Dict[str, Dict[str, Any]] = {}
    latest = {r["event_id"]: r["at"] for r in store.query("SELECT event_id, MAX(last_seen) AS at FROM feed_presence WHERE last_seen>=? GROUP BY event_id", (since,))}
    seen_before: Dict[str, set] = {}
    for r in store.query("SELECT league, event_id, book, market_key, last_seen FROM feed_presence WHERE last_seen>=?", (since,)):
        lg = leagues.setdefault(r["league"], {"events": set(), "books": set(), "markets": set()})
        lg["events"].add(r["event_id"])
        if r["last_seen"] == latest.get(r["event_id"]):
            lg["books"].add(r["book"])
            lg["markets"].add(r["market_key"])
        else:
            seen_before.setdefault(r["league"], set()).add(r["book"])
    out_leagues = {}
    for name, lg in sorted(leagues.items()):
        gone = sorted(b for b in seen_before.get(name, set()) if b not in lg["books"])
        out_leagues[name] = {"events": len(lg["events"]), "books": sorted(lg["books"]), "markets": sorted(lg["markets"]), "books_removed": [f"{book_name(b)} removed" for b in gone]}
    return {"leagues": out_leagues, "recent": recent(store, now, hours), "suspended_min": SUSPENDED_MIN}
