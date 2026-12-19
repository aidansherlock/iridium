"""
MarketView: one snapshot, organised for analysis.

For every market (moneyline / spread / total) and every outcome it works out:
  * Pinnacle's price and Pinnacle's devigged FAIR probability (the market reference),
  * the soft-book consensus (devigged, averaged),
  * the best available price anywhere, and the best at a soft book,
  * what Kalshi / Polymarket are charging,
  * whether any book is offering a better NUMBER (e.g. +3.5 instead of +3),
  * how old each price is (the provider clock), so a stale quote never poses as live.

If Pinnacle has not priced a market, the fair probability falls back to the
semi-sharp books, then to the consensus of everyone, and says so.

Contract identity
-----------------
A book's spread market is keyed by the HOME team's signed line, so
"Home -1.5 / Away +1.5" and "Home +1.5 / Away -1.5" are two different markets
that never share a price group (the old abs(point) key merged them). Totals
are keyed by the total; moneylines have no line.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..core import devig as devig_mod
from ..models import Event, Quote, Snapshot
from . import PREDICTION_MARKETS, SEMI_SHARP_BOOKS, SHARP_BOOKS, book_class


@dataclass
class OutcomeView:
    name: str
    point: Optional[float]                  # this SIDE's own signed line
    pinnacle: Optional[Quote] = None
    fair: Optional[float] = None
    fair_source: str = "none"               # pinnacle | semi_sharp | consensus | none
    consensus_soft: Optional[float] = None  # devigged average across soft books
    best: Optional[Quote] = None
    best_soft: Optional[Quote] = None
    prediction: Dict[str, Quote] = field(default_factory=dict)
    quotes: List[Quote] = field(default_factory=list)
    better_numbers: List[Quote] = field(default_factory=list)
    n_books: int = 0
    ref_ts: Optional[datetime] = None       # the source clock of the price(s) behind `fair` (the OLDEST contributor)
    ref_clock_known: bool = True            # False when a contributor carried no provider clock
    ref_books: List[Tuple[Quote, Quote]] = field(default_factory=list)   # (this side, other side) per sportsbook at the main line

    @property
    def edge_at_best(self) -> Optional[float]:
        if self.fair is None or self.best is None:
            return None
        return self.fair - self.best.implied

    @property
    def edge_at_best_soft(self) -> Optional[float]:
        if self.fair is None or self.best_soft is None:
            return None
        return self.fair - self.best_soft.implied


@dataclass
class MarketSide:
    """A book's complete two/three-way market at one line."""
    book: str
    quotes: List[Quote]

    def implied(self) -> List[float]:
        return [q.implied for q in self.quotes]

    def fair(self, method: str) -> List[float]:
        return devig_mod.devig(self.implied(), method)

    def hold(self) -> float:
        return sum(self.implied()) - 1.0


@dataclass
class MarketView:
    market: str
    outcomes: Dict[str, OutcomeView]
    main_point: Optional[float]                  # canonical line: the HOME side's signed spread, or the total
    pinnacle_hold: Optional[float] = None
    books_at_main: int = 0
    three_way: bool = False
    line_key: Optional[float] = None             # same as main_point (kept explicit for readers)

    def sides(self) -> List[OutcomeView]:
        return list(self.outcomes.values())


def canonical_line(q: Quote, event: Event) -> Optional[float]:
    """The line that identifies a book's market: home-signed spread, plain total, None for moneyline."""
    if q.point is None or q.market == "h2h":
        return None
    if q.market == "spreads":
        return q.point if q.outcome == event.home else -q.point
    return q.point


def _pair_key(q: Quote, event: Event) -> Optional[float]:
    return canonical_line(q, event)


DRAW_LABELS = {"draw", "tie", "x"}      # how a feed names the third outcome of a regulation-time line


def _book_markets(quotes: List[Quote], three_way: bool, event: Event) -> Dict[str, List[MarketSide]]:
    """Group a market's quotes by book and by canonical line, keeping only complete, consistent sides."""
    by_book: Dict[str, Dict[Optional[float], List[Quote]]] = {}
    for q in quotes:
        if q.status != "open":
            continue
        by_book.setdefault(q.book, {}).setdefault(_pair_key(q, event), []).append(q)
    out: Dict[str, List[MarketSide]] = {}
    for book, lines in by_book.items():
        for _pk, qs in lines.items():
            names = {x.outcome for x in qs}
            # A line is the same contract only when it has the same outcomes. A two-way market takes exactly two, neither of
            # them a draw: a book's regulation-time line (home, away, draw) pays on a narrower event than a line that includes
            # overtime, and beside a two-way no-vig price it reads as an edge that is not there. A three-way market takes three.
            if three_way:
                same_contract = len(names) == 3
            else:
                same_contract = len(names) == 2 and not any(str(n).strip().lower() in DRAW_LABELS for n in names)
            if same_contract:
                # keep one quote per outcome (latest source time wins)
                dedup: Dict[str, Quote] = {}
                for x in qs:
                    cur = dedup.get(x.outcome)
                    if cur is None or cur.ts is None or (x.ts is not None and x.ts >= cur.ts):
                        dedup[x.outcome] = x
                out.setdefault(book, []).append(MarketSide(book, list(dedup.values())))
    return out


def build(snapshot: Snapshot, market: str, devig_method: str = "power", three_way: bool = False) -> Optional[MarketView]:
    quotes = snapshot.market(market)
    if not quotes:
        return None
    event = snapshot.event
    books = _book_markets(quotes, three_way, event)
    if not books:
        return None

    # --- choose the main line: Pinnacle's, else the most common ---
    main_point: Optional[float] = None
    if "pinnacle" in books:
        main_point = _pair_key(books["pinnacle"][0].quotes[0], event)
    else:
        counts: Dict[Optional[float], int] = {}
        for sides in books.values():
            for s in sides:
                pk = _pair_key(s.quotes[0], event)
                counts[pk] = counts.get(pk, 0) + 1
        main_point = max(counts.items(), key=lambda kv: kv[1])[0] if counts else None

    # --- gather per-outcome data at the main line ---
    outcome_names: List[str] = []
    for sides in books.values():
        for s in sides:
            for q in s.quotes:
                if q.outcome not in outcome_names:
                    outcome_names.append(q.outcome)
    views: Dict[str, OutcomeView] = {n: OutcomeView(n, None) for n in outcome_names}

    fair_by_outcome: Dict[str, List[Tuple[str, float, Optional[datetime]]]] = {n: [] for n in outcome_names}
    pin_hold = None
    books_at_main = 0
    for book, sides in books.items():
        cls = book_class(book)
        for s in sides:
            at_main = _pair_key(s.quotes[0], event) == main_point
            if at_main:
                books_at_main += 1
                try:
                    fair = s.fair(devig_method)
                except ValueError:
                    fair = [None] * len(s.quotes)  # type: ignore
                if len(s.quotes) == 2 and cls != "prediction":
                    a, b = s.quotes
                    views[a.outcome].ref_books.append((a, b))
                    views[b.outcome].ref_books.append((b, a))
                for q, f in zip(s.quotes, fair):
                    v = views[q.outcome]
                    v.quotes.append(q)
                    v.point = q.point
                    v.n_books += 1
                    if cls == "sharp":
                        v.pinnacle = q
                        v.fair, v.fair_source = f, "pinnacle"
                        v.ref_ts, v.ref_clock_known = q.source_ts, q.source_ts is not None
                        pin_hold = s.hold()
                    elif cls == "prediction":
                        v.prediction[book] = q
                    if f is not None and q.verification != "indicative":    # a displayed venue price is not reference evidence
                        fair_by_outcome[q.outcome].append((cls, f, q.source_ts))
                    if v.best is None or q.decimal > v.best.decimal:
                        v.best = q
                    if cls == "soft" and (v.best_soft is None or q.decimal > v.best_soft.decimal):
                        v.best_soft = q
            else:
                # alternative line at this book: is the NUMBER better for either side?
                for q in s.quotes:
                    views[q.outcome].better_numbers.append(q)

    # --- consensus and fallbacks ---
    for n, v in views.items():
        softs = [f for cls, f, _t in fair_by_outcome[n] if cls == "soft"]
        if softs:
            v.consensus_soft = sum(softs) / len(softs)
        if v.fair is None:
            semi = [(f, t) for cls, f, t in fair_by_outcome[n] if cls == "semi_sharp"]
            allf = [(f, t) for _cls, f, t in fair_by_outcome[n]]
            use, src = (semi, "semi_sharp") if semi else ((allf, "consensus") if allf else ([], "none"))
            if use:
                v.fair, v.fair_source = sum(f for f, _t in use) / len(use), src
                clocks = [t for _f, t in use]
                v.ref_clock_known = all(t is not None for t in clocks)
                v.ref_ts = min(t for t in clocks if t is not None) if any(t is not None for t in clocks) else None
        # keep only genuinely better numbers (favourable point vs main line)
        if main_point is not None and v.point is not None:
            keep = []
            for q in v.better_numbers:
                if q.point is None:
                    continue
                if market == "spreads":
                    better = q.point > v.point            # more points for my side
                elif market == "totals":
                    better = (q.point < v.point) if n.lower() == "over" else (q.point > v.point)
                else:
                    better = False
                if better:
                    keep.append(q)
            v.better_numbers = keep
        else:
            v.better_numbers = []

    # suspended quotes stay visible on their side (status "suspended", never priced, never the best)
    for q in quotes:
        if q.status != "open" and q.outcome in views:
            views[q.outcome].quotes.append(q)
    return MarketView(market, views, main_point, pin_hold, books_at_main, three_way, main_point)


def all_markets(snapshot: Snapshot, devig_method: str = "power", three_way: bool = False) -> Dict[str, MarketView]:
    out = {}
    for m in ("h2h", "spreads", "totals"):
        mv = build(snapshot, m, devig_method, three_way and m == "h2h")
        if mv:
            out[m] = mv
    return out


def quote_age_minutes(q: Optional[Quote], now: datetime) -> Optional[float]:
    return q.age_minutes(now) if q else None


def quote_status(q: Optional[Quote], now: datetime, stale_after_min: float = 30.0, expire_after_min: float = 90.0) -> str:
    """fresh | stale | expired | unknown, from the provider clock (not the read time)."""
    if q is None:
        return "unknown"
    return age_status(q.age_minutes(now), stale_after_min, expire_after_min, q.source_ts is not None)


def age_status(age_min: Optional[float], stale_after_min: float, expire_after_min: float, clock_known: bool = True) -> str:
    if age_min is None or not clock_known:
        return "unknown"
    if age_min < -1.0:                    # a clock more than 60 s ahead of the evaluation time is a data error, never fresh
        return "unknown"
    if age_min > expire_after_min:
        return "expired"
    if age_min > stale_after_min:
        return "stale"
    return "fresh"


# ---------------------------------------------------------------- freshness policy
# Base limits (minutes) come from settings (QUOTE_STALE_MIN / QUOTE_EXPIRE_MIN, defaults 30 / 90) and are scaled by the
# feed and by how close the start is: prices move fastest in the last two hours, and prediction-market order books
# change faster than sportsbook lines. Totals and spreads use the same clock as moneylines; the LINE is checked separately.
FEED_SCALE = {"sharp": 1.0, "semi_sharp": 1.0, "soft": 1.0, "exchange": 0.5, "prediction": 0.5}
VERIFY_SCALE = {"feed": 1.0, "book_read": 0.5, "cached": 0.0, "indicative": 0.0}   # 0 = never fresh enough to act on


def horizon_scale(minutes_to_start: Optional[float]) -> float:
    if minutes_to_start is None:
        return 1.0
    if minutes_to_start <= 0:
        return 0.0                        # at kickoff nothing pregame is current
    if minutes_to_start < 120:
        return 0.5
    if minutes_to_start > 24 * 60:
        return 2.0
    return 1.0


def freshness_limits(settings, book_cls: str, verification: str, minutes_to_start: Optional[float]) -> Tuple[float, float]:
    """(stale_after, expire_after) in minutes for one quote."""
    base_stale = float(getattr(settings, "quote_stale_min", 30.0))
    base_expire = float(getattr(settings, "quote_expire_min", 90.0))
    k = FEED_SCALE.get(book_cls, 1.0) * VERIFY_SCALE.get(verification, 1.0) * horizon_scale(minutes_to_start)
    return base_stale * k, base_expire * k


CLOCK_SKEW_SEC = 60.0     # a clock may run at most this far ahead of the evaluation time before it is a data error


def clock_error(source_ts: Optional[datetime], captured_ts: Optional[datetime], now: datetime) -> str:
    """'' when both clocks are plausible, else why it is a data error (DICTIONARY "Price age"): a price cannot have
    changed after we captured it or after the time we evaluate it at, and a quote captured after the evaluation time
    did not exist yet at that time (replay / fixed as_of) or our own clock is wrong (live). Such a quote is never fresh."""
    if source_ts is not None:
        if captured_ts is not None and (source_ts - captured_ts).total_seconds() > CLOCK_SKEW_SEC:
            return "book time is after our capture time"
        if (source_ts - now).total_seconds() > CLOCK_SKEW_SEC:
            return "book time is in the future"
    if captured_ts is not None and (captured_ts - now).total_seconds() > CLOCK_SKEW_SEC:
        return "capture time is in the future"
    return ""


def freshness(q: Quote, now: datetime, settings, minutes_to_start: Optional[float]) -> Dict[str, Any]:
    """Status and both ages of a quote: when the PRICE last changed (source clock) and when its AVAILABILITY was last
    verified (capture clock). Both must be inside the limits for the quote to be usable. A book clock later than our
    capture or evaluation time, or a capture time later than the evaluation time (beyond CLOCK_SKEW_SEC), is a data
    error: status "unknown" with `clock_error` set. Inside the skew both ages are clamped to 0, never negative."""
    cls = book_class(q.book)
    stale, expire = freshness_limits(settings, cls, q.verification, minutes_to_start)
    err = clock_error(q.source_ts, q.captured_ts, now)
    price_age = (now - q.source_ts).total_seconds() / 60.0 if q.source_ts else None
    if price_age is not None and not err:
        price_age = max(0.0, price_age)   # inside the skew allowance: "just now", never a negative age
    verified_age = (now - q.captured_ts).total_seconds() / 60.0 if q.captured_ts else None
    if verified_age is not None and not err:
        verified_age = max(0.0, verified_age)   # same skew allowance for our capture clock
    if err:
        status = "unknown"                # a data error never reads as fresh; the raw (negative) age is kept for the audit
    elif q.verification in ("indicative", "cached"):
        status = "unverified"
    elif q.status != "open":
        status = "suspended"
    elif q.source_ts is None and q.verification != "book_read":
        status = "unknown"                # the feed gave no clock: freshness cannot be shown, so it is not assumed
    else:
        age = max(x for x in (price_age, verified_age) if x is not None) if (price_age is not None or verified_age is not None) else None
        status = age_status(age, stale, expire, True)
    return {"status": status, "price_age_min": (round(price_age, 1) if price_age is not None else None),
            "verified_age_min": (round(verified_age, 1) if verified_age is not None else None),
            "stale_after_min": round(stale, 1), "expire_after_min": round(expire, 1), "verification": q.verification,
            "clock_error": err or None}
