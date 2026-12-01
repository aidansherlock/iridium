"""
Kalshi direct market lookup (public, no auth for market data).

The Odds API already carries Kalshi prices in its `us_ex` region, matched to each game: that is the
primary path. This adapter binds a game to its Kalshi CONTRACT (ticker) and reads the order book, so
the bridge can price an executable ask with a size rather than a displayed price:

  * bind: both team names in the market text AND the market's close/expiration time within six hours
    of our start time (a doubleheader or two dates never bind to the wrong one; ambiguity = no bind);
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
from .http import Http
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

    def find_game(self, home: str, away: str, markets: Optional[List[Dict[str, Any]]] = None, commence: Optional[datetime] = None,
                  sibling_events: int = 1, read_book: bool = True, event: Optional[Event] = None) -> List[Quote]:
        """Quotes for a game's moneyline from its bound Kalshi contract: executable asks (book read) or indicative list prices."""
        markets = markets if markets is not None else self.open_sports_markets()
        cands = self.candidates(home, away, markets)
        if not cands:
            return []
        if commence is None and event is not None:
            commence = event.commence
        if commence is not None:
            chosen, why = bind(cands, Event("tmp", "", "", home, away, commence), sibling_events)
        else:
            chosen, why = (cands[0], "bound_without_start_time") if len(cands) == 1 and sibling_events <= 1 else (None, "ambiguous")
        if chosen is None:
            log.info("kalshi: %s @ %s not bound (%s)", away, home, why)
            return []
        m = chosen["market"]
        ticker = str(m.get("ticker") or "")
        yes_side = m.get("yes_sub_title") or ""
        is_home, is_away = nm.contains_team(yes_side, home), nm.contains_team(yes_side, away)
        if is_home and is_away:
            log.info("kalshi: %s @ %s: ambiguous side (%r names both teams)", away, home, yes_side)
            return []
        side = home if is_home else (away if is_away else None)
        if side is None and str(yes_side).strip():
            log.info("kalshi: %s @ %s: ambiguous side (%r names neither team)", away, home, yes_side)
            return []
        if side is None:
            t = str(m.get("title") or "")
            side = home if nm.contains_team(t, home) and not nm.contains_team(t, away) else None
        if side is None:
            return []
        fee_rate = _fee_rate(m)
        listed_at = self.list_fetched_at or utcnow()
        quotes: List[Quote] = []
        no_name = no_proposition(side, home, away, event)
        book = self.orderbook(ticker) if (read_book and ticker) else None
        if book:
            read_at = utcnow()
            for s_name, which, rule in ((side, "yes", TIE_LOSS), (no_name, "no", TIE_WIN)):
                asks = kalshi_asks(book, which)
                if not asks:
                    continue
                best = asks[0]
                quotes.append(Quote("kalshi", "h2h", s_name, 1.0 / best[0], None, None, read_at, "open", "book_read",
                                    sum(q for _p, q in asks), ticker, rule, fee_rate, [list(a) for a in asks]))
            return quotes
        yes_ask, no_ask = _price(m, "yes_ask"), _price(m, "no_ask")
        if yes_ask and 0 < yes_ask < 1:
            quotes.append(Quote("kalshi", "h2h", side, 1.0 / yes_ask, None, None, listed_at, "open", "indicative", None, ticker, TIE_LOSS, fee_rate))
        if no_ask and 0 < no_ask < 1:
            quotes.append(Quote("kalshi", "h2h", no_name, 1.0 / no_ask, None, None, listed_at, "open", "indicative", None, ticker, TIE_WIN, fee_rate))
        return quotes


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
