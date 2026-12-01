"""
Polymarket direct market lookup: Gamma (market list) + CLOB (order book).

Gamma's `outcomePrices` are DISPLAYED prices (midpoint / last trade), not what a buyer pays; the
bridge treats them as indicative. The price you can actually get is the CLOB book's asks for the
outcome's token, read per game when the market binds:

  * bind: both team names in the question AND `gameStartTime` / `endDate` within six hours of our
    start (no time at the venue: only a single candidate for a single event binds);
  * book: `GET {clob}/book?token_id=` -> asks [{price, size}], `timestamp` (ms) = the book's own clock,
    `tick_size`, `min_order_size`;
  * fees: the venue's published rate for the market when present (`feeRateBps` or similar), else the
    configured POLYMARKET_FEE_RATE, else UNKNOWN (never assumed zero);
  * rules: a sports moneyline that can end level is declared `half` (50-50 resolution) until the exact
    contract's rule text is checked; the contract carries `rules_verified=False`.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..markets.contracts import TIE_HALF, TIE_LOSS, bind, polymarket_asks
from ..models import Event, Quote, parse_iso, utcnow
from . import names as nm
from .http import Http
from .store import Store

log = logging.getLogger("iridium.polymarket")
CLOB = "https://clob.polymarket.com"


class Polymarket:
    def __init__(self, base_url: str = "https://gamma-api.polymarket.com", store: Optional[Store] = None, http: Optional[Http] = None, clob_url: str = CLOB,
                 fee_rate: Optional[float] = None):
        self.base = base_url.rstrip("/")
        self.clob = clob_url.rstrip("/")
        self.http = http or Http(store, source="polymarket")
        self.fee_rate = fee_rate
        self.list_fetched_at: Optional[datetime] = None

    def active_markets(self, limit: int = 500, pages: int = 2) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for p in range(pages):
            try:
                data = self.http.get_json(f"{self.base}/markets", {"closed": "false", "active": "true", "limit": limit, "offset": p * limit, "order": "volume24hr", "ascending": "false"})
            except Exception as e:
                log.debug("polymarket markets page %s: %s", p, e)
                break
            if not isinstance(data, list) or not data:
                break
            out.extend(data)
        self.list_fetched_at = utcnow()
        return out

    def book(self, token_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self.http.get_json(f"{self.clob}/book", {"token_id": token_id})
        except Exception as e:
            log.debug("polymarket book %s: %s", token_id, e)
            return None

    @staticmethod
    def _list(v: Any) -> List[Any]:
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            try:
                x = json.loads(v)
                return x if isinstance(x, list) else []
            except json.JSONDecodeError:
                return []
        return []

    @staticmethod
    def _start(m: Dict[str, Any]) -> Optional[datetime]:
        for k in ("gameStartTime", "startDate", "endDate"):
            if m.get(k):
                try:
                    return parse_iso(str(m[k]).replace(" ", "T"))
                except ValueError:
                    continue
        return None

    def _fee_rate(self, m: Dict[str, Any]) -> Optional[float]:
        for k in ("takerFeeBps", "feeRateBps", "fee_rate_bps", "takerBaseFee"):
            if m.get(k) is not None:
                try:
                    return float(m[k]) / 10000.0
                except (TypeError, ValueError):
                    continue
        return self.fee_rate

    def candidates(self, home: str, away: str, markets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for m in markets:
            q = str(m.get("question") or "")
            if nm.contains_team(q, home) and nm.contains_team(q, away):
                out.append({"market": m, "start": self._start(m)})
        return out

    def find_game(self, home: str, away: str, markets: Optional[List[Dict[str, Any]]] = None, commence: Optional[datetime] = None,
                  sibling_events: int = 1, read_book: bool = True, event: Optional[Event] = None) -> List[Quote]:
        markets = markets if markets is not None else self.active_markets()
        cands = self.candidates(home, away, markets)
        if not cands:
            return []
        if commence is None and event is not None:
            commence = event.commence
        # one game lists a moneyline, spreads and totals that all name both teams: the EVENT is bound through its
        # moneyline market (exactly one inside the window); its spread and total markets are then their own contracts
        by_type: Dict[str, List[Dict[str, Any]]] = {}
        for c in cands:
            by_type.setdefault(str(c["market"].get("sportsMarketType") or "moneyline").lower(), []).append(c)
        ml = by_type.get("moneyline", [])
        if commence is not None:
            chosen, why = bind(ml, Event("tmp", "", "", home, away, commence), sibling_events)
        else:
            chosen, why = (ml[0], "bound_without_start_time") if len(ml) == 1 and sibling_events <= 1 else (None, "ambiguous" if ml else "unbound")
        if chosen is None:
            log.info("polymarket: %s @ %s not bound (%s)", away, home, why)
            return []
        from ..markets.contracts import BIND_WINDOW
        others = [c["market"] for t in ("spreads", "totals") for c in by_type.get(t, [])
                  if commence is not None and (c["start"] is None or abs(c["start"] - commence) <= BIND_WINDOW)]
        quotes: List[Quote] = []
        for m in [chosen["market"]] + others:
            quotes.extend(self._quotes(m, home, away, read_book))
        return quotes

    def _quotes(self, m: Dict[str, Any], home: str, away: str, read_book: bool) -> List[Quote]:
        outcomes = self._list(m.get("outcomes"))
        prices = self._list(m.get("outcomePrices"))
        tokens = self._list(m.get("clobTokenIds"))
        if len(outcomes) != len(prices) or not outcomes:
            return []
        mtype = str(m.get("sportsMarketType") or "moneyline").lower()
        market = {"moneyline": "h2h", "spreads": "spreads", "totals": "totals"}.get(mtype, "h2h")
        fee_rate = self._fee_rate(m)
        tie_rule = TIE_HALF if market == "h2h" else TIE_LOSS
        listed_at = self.list_fetched_at or utcnow()
        quotes: List[Quote] = []
        for i, (o, p) in enumerate(zip(outcomes, prices)):
            try:
                shown = float(p)
            except (TypeError, ValueError):
                continue
            name = str(o)
            side = home if nm.contains_team(name, home) else (away if nm.contains_team(name, away) else name)
            if market != "h2h" and side not in (home, away) and name.lower() not in ("over", "under"):
                continue
            label = side if market != "totals" else name.title()
            token = str(tokens[i]) if i < len(tokens) else None
            line = m.get("line")
            try:
                line = float(line) if line not in (None, "") else None
            except (TypeError, ValueError):
                line = None
            book = self.book(token) if (read_book and token) else None
            if book:
                asks = polymarket_asks(book)
                if asks:
                    ts = book.get("timestamp")
                    try:
                        src = datetime.fromtimestamp(float(ts) / 1000.0, tz=timezone.utc) if ts else None
                    except (TypeError, ValueError):
                        src = None
                    quotes.append(Quote("polymarket", market, label, 1.0 / asks[0][0], line, src, utcnow(), "open", "book_read",
                                        sum(q for _p, q in asks), token, tie_rule, fee_rate, [list(a) for a in asks]))
                    continue
            if 0 < shown < 1:
                quotes.append(Quote("polymarket", market, label, 1.0 / shown, line, None, listed_at, "open", "indicative", None, token, tie_rule, fee_rate))
        return quotes
