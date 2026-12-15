"""
Kalshi direct market lookup (public, no auth for market data).

The Odds API already carries Kalshi prices in its `us_ex` region, matched to each game: that is the
primary path. This adapter binds a game to its Kalshi CONTRACT (ticker) and reads the order book, so
the bridge can price an executable ask with a size rather than a displayed price:

  * bind: both team names in the market text AND the close/expiration time within six hours of our start time. What is
    bound is the venue EVENT (one game lists a market per team, plus a tie market in soccer); every market of that event
    is then its own contract. A doubleheader or two dates never bind to the wrong one; ambiguity = no bind;
  * book: Kalshi publishes bids per side; the YES asks are the mirror of the NO bids;
  * clocks: a book read is verified at ITS fetch time; a price from the cached market list is
    indicative, keeps the list's fetch time, and is never stamped "now";
  * rules: a YES "<team> wins" share loses on a tie (declared, not verified per contract); NO is kept
    as its own proposition ("not <team>") and is never relabelled as the opponent.

Prices: newer responses carry `*_dollars` fixed-point strings; older ones carry integer cents.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..markets.contracts import TIE_LOSS, TIE_WIN, bind, kalshi_asks, tie_probability
from ..models import Event, Quote, parse_iso, utcnow
from . import names as nm
from .http import Http, HttpError
from .store import Store

log = logging.getLogger("iridium.kalshi")
SERIES_HINTS = ["KXMLBGAME", "KXNFLGAME", "KXNBAGAME", "KXNHLGAME", "KXNCAAFGAME", "KXNCAABGAME", "KXWNBAGAME", "KXEPLGAME", "KXMLSGAME", "KXUCLGAME"]
BASE_FEE_RATE = 0.07


def _price(m: Dict[str, Any], key: str) -> Optional[float]:
    v = m.get(f"{key}_dollars")
    if v is not None:
        try:
            return float(v)
        except (TypeError, ValueError):
            pass
    v = m.get(key)
    if v is not None:
        try:
            return float(v) / 100.0
        except (TypeError, ValueError):
            pass
    return None


def _start(m: Dict[str, Any]) -> Optional[datetime]:
    for k in ("expected_expiration_time", "close_time", "expiration_time"):
        if m.get(k):
            try:
                return parse_iso(str(m[k]))
            except ValueError:
                continue
    return None


def _fee_rate(m: Dict[str, Any]) -> Optional[float]:
    """Kalshi's standard taker schedule is 7% x P x (1-P); some series carry a multiplier. None when not stated."""
    mult = m.get("fee_multiplier")
    if mult is None:
        return None
    try:
        return BASE_FEE_RATE * float(mult)
    except (TypeError, ValueError):
        return None


class Kalshi:
    def __init__(self, base_url: str = "https://api.elections.kalshi.com/trade-api/v2", store: Optional[Store] = None, http: Optional[Http] = None):
        self.base = base_url.rstrip("/")
        self.http = http or Http(store, source="kalshi")
        self.list_fetched_at: Optional[datetime] = None

    def markets(self, series_ticker: Optional[str] = None, status: str = "open", limit: int = 200, cursor: Optional[str] = None) -> Dict[str, Any]:
        params: Dict[str, Any] = {"limit": limit, "status": status}
        if series_ticker:
            params["series_ticker"] = series_ticker
        if cursor:
            params["cursor"] = cursor
        return self.http.get_json(f"{self.base}/markets", params)

    def open_sports_markets(self, max_pages: int = 3) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for series in SERIES_HINTS:
            cursor = None
            for _ in range(max_pages):
                try:
                    data = self.markets(series, cursor=cursor)
                except Exception as e:
                    log.debug("kalshi series %s: %s", series, e)
                    break
                out.extend(data.get("markets", []))
                cursor = data.get("cursor")
                if not cursor:
                    break
        self.list_fetched_at = utcnow()
        return out

    def orderbook(self, ticker: str, depth: int = 10) -> Optional[Dict[str, Any]]:
        try:
            data = self.http.get_json(f"{self.base}/markets/{ticker}/orderbook", {"depth": depth})
        except Exception as e:
            log.debug("kalshi orderbook %s: %s", ticker, e)
            return None
        return (data or {}).get("orderbook") or (data or {}).get("orderbook_fp") or data

    # ------------------------------------------------------------------ binding
    def candidates(self, home: str, away: str, markets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for m in markets:
            title = " ".join(str(m.get(k) or "") for k in ("title", "yes_sub_title", "subtitle", "event_ticker"))
            if nm.contains_team(title, home) and nm.contains_team(title, away):
                out.append({"market": m, "start": _start(m)})
        return out

    @staticmethod
    def event_key(m: Dict[str, Any]) -> str:
        """The venue EVENT a market belongs to: its event_ticker, else its ticker without the last segment."""
        et = str(m.get("event_ticker") or "")
        if et:
            return et
        t = str(m.get("ticker") or "")
        return t.rsplit("-", 1)[0] if "-" in t else t

    def bind_event(self, home: str, away: str, markets: List[Dict[str, Any]], commence: Optional[datetime] = None, sibling_events: int = 1,
                   event: Optional[Event] = None) -> Tuple[Optional[str], List[Dict[str, Any]], str]:
        """(event key, that event's markets, why). One game at Kalshi is ONE event that lists a market per team (and a tie
        market in soccer). The siblings share a title and a close time, so binding a single market always found two or
        three near candidates and answered "ambiguous". The EVENT is what must be unique inside the bind window."""
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for c in self.candidates(home, away, markets):
            groups.setdefault(self.event_key(c["market"]), []).append(c)
        events = [{"event": k, "markets": [c["market"] for c in g], "start": next((c["start"] for c in g if c["start"]), None)} for k, g in sorted(groups.items())]
        if not events:
            return None, [], "unbound"
        if commence is None and event is not None:
            commence = event.commence
        if commence is not None:
            chosen, why = bind(events, Event("tmp", "", "", home, away, commence), sibling_events)
        else:
            chosen, why = (events[0], "bound_without_start_time") if len(events) == 1 and sibling_events <= 1 else (None, "ambiguous")
        if chosen is None:
            return None, [], why
        return chosen["event"], chosen["markets"], why

    @staticmethod
    def market_family(m: Dict[str, Any]) -> Optional[str]:
        """h2h for a game-winner series (two-way or three-way), from the market-type registry; None for a series this
        method does not quote (spreads, totals, periods and player props have their own shapes)."""
        from ..markets.registry import kalshi_series
        series = str(m.get("series_ticker") or str(m.get("ticker") or "").split("-")[0])
        info = kalshi_series(series)
        if info is None:
            return "h2h" if series.endswith("GAME") else None
        return "h2h" if info["comparator"] in ("h2h", "three_way") else None

    @staticmethod
    def yes_side(m: Dict[str, Any], home: str, away: str, single: bool) -> Optional[str]:
        """Which outcome the YES share is: a team, "Draw", or None when the label names both teams or neither (ambiguous side)."""
        label = str(m.get("yes_sub_title") or "").strip()
        if nm.normalize(label) in ("tie", "draw"):
            return "Draw"
        is_home, is_away = nm.contains_team(label, home), nm.contains_team(label, away)
        if is_home != is_away:
            return home if is_home else away
        if label or not single:
            log.info("kalshi: %s @ %s: ambiguous side (%r names %s)", away, home, label, "both teams" if is_home else "neither team")
            return None
        t = str(m.get("title") or "")
        return home if nm.contains_team(t, home) and not nm.contains_team(t, away) else None

    def find_game(self, home: str, away: str, markets: Optional[List[Dict[str, Any]]] = None, commence: Optional[datetime] = None,
                  sibling_events: int = 1, read_book: bool = True, event: Optional[Event] = None) -> List[Quote]:
        """Quotes for a game's winner markets from its bound Kalshi EVENT: every market of the event is its own contract
        (YES per team, YES on the tie in soccer), each with executable asks (book read) or indicative list prices."""
        markets = markets if markets is not None else self.open_sports_markets()
        key, bound, why = self.bind_event(home, away, markets, commence, sibling_events, event)
        if key is None:
            if why != "unbound":
                log.info("kalshi: %s @ %s not bound (%s)", away, home, why)
            return []
        quotes: List[Quote] = []
        for m in bound:
            market = self.market_family(m)
            if market is None:
                continue
            side = self.yes_side(m, home, away, single=len(bound) == 1)
            if side is None:
                continue
            quotes.extend(self._quotes(m, market, side, home, away, event, read_book))
        return quotes

    def _quotes(self, m: Dict[str, Any], market: str, side: str, home: str, away: str, event: Optional[Event], read_book: bool) -> List[Quote]:
        ticker = str(m.get("ticker") or "")
        fee_rate = _fee_rate(m)
        listed_at = self.list_fetched_at or utcnow()
        no_name = "not Draw" if side == "Draw" else no_proposition(side, home, away, event)
        quotes: List[Quote] = []
        book = self.orderbook(ticker) if (read_book and ticker) else None
        if book:
            read_at = utcnow()
            for s_name, which, rule in ((side, "yes", TIE_LOSS), (no_name, "no", TIE_WIN)):
                asks = kalshi_asks(book, which)
                if not asks:
                    continue
                best = asks[0]
                quotes.append(Quote("kalshi", market, s_name, 1.0 / best[0], None, None, read_at, "open", "book_read",
                                    sum(q for _p, q in asks), ticker, rule, fee_rate, [list(a) for a in asks]))
            return quotes
        yes_ask, no_ask = _price(m, "yes_ask"), _price(m, "no_ask")
        if yes_ask and 0 < yes_ask < 1:
            quotes.append(Quote("kalshi", market, side, 1.0 / yes_ask, None, None, listed_at, "open", "indicative", None, ticker, TIE_LOSS, fee_rate))
        if no_ask and 0 < no_ask < 1:
            quotes.append(Quote("kalshi", market, no_name, 1.0 / no_ask, None, None, listed_at, "open", "indicative", None, ticker, TIE_WIN, fee_rate))
        return quotes

    # ------------------------------------------------------------------ player props and settled results (the owner's machine only)
    def prop_markets(self, sport: str, max_pages: int = 3) -> List[Dict[str, Any]]:
        """Open markets of the player-prop series the registry lists as confirmed for a sport. Only reached in personal
        mode: the HTTP client refuses the request in commercial mode (data/sources.py)."""
        from ..markets.registry import CONFIRMED, series_for
        out: List[Dict[str, Any]] = []
        for series in series_for(sport, (CONFIRMED,), props_only=True):
            cursor = None
            for _ in range(max_pages):
                try:
                    data = self.markets(series, cursor=cursor)
                except Exception as e:
                    from .sources import SourceGated
                    if isinstance(e, SourceGated):
                        raise
                    log.debug("kalshi series %s: %s", series, e)
                    break
                out.extend(dict(x, series_ticker=x.get("series_ticker") or series) for x in data.get("markets", []))
                cursor = data.get("cursor")
                if not cursor:
                    break
        return out

    @staticmethod
    def game_code(event_ticker: str) -> str:
        """"26NOV22BUFKC" from "KXNFLGAME-26NOV22BUFKC": the date-and-teams part that a game's prop events share."""
        parts = str(event_ticker).split("-")
        return parts[1] if len(parts) > 1 else ""

    def props_for_game(self, game_event_ticker: str, prop_markets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        code = self.game_code(game_event_ticker)
        return [m for m in prop_markets if code and self.game_code(self.event_key(m)) == code]

    # -------------------------------------------------- the owner's own past trades (engine/tradehistory.py)
    def past_markets(self, tickers: List[str]) -> Dict[str, Dict[str, Any]]:
        """{ticker: market} for up to 40 tickers: the live list first, then the archive Kalshi moves older markets to."""
        out: Dict[str, Dict[str, Any]] = {}
        for path in ("markets", "historical/markets"):
            left = [t for t in tickers if t not in out]
            if left:
                out.update({m["ticker"]: m for m in (self.http.get_json(f"{self.base}/{path}", {"tickers": ",".join(left), "limit": 200}) or {}).get("markets") or []})
        return out

    def game_start(self, event_ticker: str) -> Optional[str]:
        """The start of the game an event is about, or None when it is not a game. (A market's occurrence_datetime is the expected END.)"""
        for m in (self.http.get_json(f"{self.base}/milestones", {"limit": 5, "related_event_ticker": event_ticker}) or {}).get("milestones") or []:
            if str(m.get("type") or "").endswith(("_game", "_match", "_singles", "_doubles", "_multi_leg")) and m.get("start_date"):
                return m["start_date"]
        return None

    def last_quote(self, ticker: str, start_ts: int, end_ts: int) -> Optional[Tuple[float, float, int]]:
        """(Yes bid, Yes ask, time) at the last one-minute candle that ended inside the window."""
        params = {"start_ts": start_ts, "end_ts": end_ts, "period_interval": 1}
        try:
            data = self.http.get_json(f"{self.base}/series/{ticker.split('-')[0]}/markets/{ticker}/candlesticks", params)
        except HttpError as e:
            if e.status != 404:
                raise
            data = self.http.get_json(f"{self.base}/historical/markets/{ticker}/candlesticks", params)
        close = lambda c, side: next((float(c[side][k]) for k in ("close_dollars", "close") if (c.get(side) or {}).get(k) is not None), None)
        rows = [(close(c, "yes_bid"), close(c, "yes_ask"), int(c["end_period_ts"])) for c in (data or {}).get("candlesticks") or []]
        rows = [r for r in rows if r[0] is not None and r[1] is not None and start_ts <= r[2] <= end_ts]
        return max(rows, key=lambda r: r[2]) if rows else None

    def settled_result(self, ticker: str) -> Optional[str]:
        """"yes" / "no" for a settled market, else None. For the owner's own record: an outside check on a grade, never the stat."""
        try:
            data = self.http.get_json(f"{self.base}/markets/{ticker}")
        except Exception as e:
            from .sources import SourceGated
            if isinstance(e, SourceGated):
                raise
            return None
        m = (data or {}).get("market") or data or {}
        res = str(m.get("result") or "").lower()
        return res if res in ("yes", "no") else None


def no_proposition(side: str, home: str, away: str, event: Optional[Event]) -> str:
    """The NO share on "<side> wins" is "<side> does not win". When the sport cannot end level (NBA, NHL, MLB) that is
    exactly the opponent's moneyline and is labelled so; where a tie or draw exists it stays its own proposition."""
    opp = away if side == home else home
    if event is None:
        return f"not {side}"
    from .. import sports
    try:
        spec = sports.get(event.sport)
    except KeyError:
        return f"not {side}"
    return opp if (not spec.three_way and tie_probability(event.sport, "h2h", False) == 0) else f"not {side}"
