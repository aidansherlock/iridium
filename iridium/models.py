"""
Shared data shapes used across Iridium.

Three clocks travel with every price (the audit's "timestamp round trip"):
  source_ts    when the bookmaker last updated the price (the provider's clock)
  captured_ts  when Iridium fetched it (one capture time per snapshot)
  ingested_ts  when it was written to the store (recorded by the store)
An old price that is re-confirmed by a fresh fetch keeps its old source_ts and gets a new
captured_ts; a cached price can never look "fresh" just because it was read again.

Every bet is identified by one canonical selection key: event, market, side and the SIGNED
line for that side (Home -1.5 and Home +1.5 are different contracts; Away +1.5 is the mirror
of Home -1.5). Changing the line invalidates every price comparison made at the old line.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def parse_iso(s: str) -> datetime:
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


ENVIRONMENTS = ("live", "demo", "replay", "paper")


def fmt_line(market: str, point: Optional[float]) -> str:
    """Signed line text for a selection key: spreads keep their sign, totals are plain, moneylines have none."""
    if point is None or market == "h2h":
        return ""
    if market == "spreads":
        return f"{point:+g}"
    return f"{point:g}"


def selection_key(event_id: str, market: str, side: str, point: Optional[float]) -> str:
    """Canonical identity of one bet: `event|market|side|signed line`."""
    return f"{event_id}|{market}|{side}|{fmt_line(market, point)}"


@dataclass
class Event:
    id: str
    sport: str               # iridium sport key: mlb, nfl, ...
    league: str              # odds-api sport key e.g. baseball_mlb / soccer_epl
    home: str
    away: str
    commence: datetime
    environment: str = "live"          # live | demo | replay
    provider_ids: Dict[str, Any] = field(default_factory=dict)   # {"odds_api": ..., "mlb_game_pk": ..., "espn": ...}
    game_number: Optional[int] = None  # doubleheader game number when known

    def label(self) -> str:
        return f"{self.away} @ {self.home}"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["commence"] = iso(self.commence)
        return d


VERIFICATIONS = ("feed", "book_read", "indicative", "cached")
# feed       the bookmaker's price with its own update clock (The Odds API)
# book_read  a venue order book read live: the price is an executable ask with a size
# indicative a venue's displayed price (last trade / midpoint / market-list price): not an offer
# cached     re-read from a cached list; the clocks are the cache's, never "now"


@dataclass
class Quote:
    """One price from one book for one outcome of one market, with its clocks."""
    book: str
    market: str              # h2h | spreads | totals
    outcome: str             # team name | Draw | Over | Under
    decimal: float
    point: Optional[float] = None
    source_ts: Optional[datetime] = None      # provider's last-update time (None = provider gave none)
    captured_ts: Optional[datetime] = None    # when Iridium fetched it
    status: str = "open"                      # open | suspended
    verification: str = "feed"               # see VERIFICATIONS
    size: Optional[float] = None              # contracts available at this ask (order books only)
    contract_id: Optional[str] = None         # venue contract / token id when known
    tie_rule: Optional[str] = None            # declared tie handling of a venue contract (markets.contracts)
    fee_rate: Optional[float] = None          # venue taker fee rate when the venue published one for this market
    depth: Optional[List[Any]] = None         # order-book asks [(price, size), ...] cheapest first (book reads only)

    @property
    def implied(self) -> float:
        return 1.0 / self.decimal

    @property
    def ts(self) -> Optional[datetime]:
        """The provider clock when known, else the capture clock (kept for older call sites)."""
        return self.source_ts or self.captured_ts

    def age_minutes(self, now: datetime) -> Optional[float]:
        t = self.ts
        return None if t is None else max(0.0, (now - t).total_seconds() / 60.0)


@dataclass
class Snapshot:
    """All quotes for one event captured at one moment (captured_ts == ts)."""
    event: Event
    ts: datetime
    quotes: List[Quote] = field(default_factory=list)
    ingested_ts: Optional[datetime] = None

    def books(self) -> List[str]:
        return sorted({q.book for q in self.quotes})

    def for_book(self, book: str) -> List[Quote]:
        return [q for q in self.quotes if q.book == book]

    def market(self, market: str) -> List[Quote]:
        return [q for q in self.quotes if q.market == market]


@dataclass
class Signal:
    """One thing Iridium noticed. Family tells you which *kind* of evidence it is.

    `score` is a DESCRIPTIVE score (how notable the observation was); it is not a probability
    and not a proven edge. Probability estimates live on Pick / Decision objects."""
    family: str              # pinnacle | market | trend | matchup | model | situational
    type: str                # e.g. psr, value_gap, stat_edge, model_edge ...
    sport: str
    event_id: str
    market: str              # h2h | spreads | totals
    side: str                # outcome name the signal favours
    point: Optional[float]   # the SIDE's own signed line
    strength: float          # 0..1 within its family
    score: float             # 0..100 descriptive score (movement score for the pinnacle family)
    tier: str                # EXCEPTIONAL / ELITE / STRONG / NOTABLE / WEAK
    evidence: Dict[str, Any] = field(default_factory=dict)
    explanation: List[str] = field(default_factory=list)
    fired_at: datetime = field(default_factory=utcnow)
    freshness: Optional[float] = None    # for stat-based signals
    id: Optional[int] = None

    @property
    def selection(self) -> str:
        return selection_key(self.event_id, self.market, self.side, self.point)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["fired_at"] = iso(self.fired_at)
        d["selection_key"] = self.selection
        return d


@dataclass
class VenuePrice:
    venue: str               # kalshi | polymarket | draftkings ...
    decimal: float           # effective decimal: payout per 1 unit of ALL-IN cost at the intended size (fees included)
    raw_price: Optional[float] = None    # contract price in dollars (prediction markets): the best ask, or the average fill price
    fee: float = 0.0                     # total fee for the intended order
    contract: Optional[str] = None       # ticker / token id
    url: Optional[str] = None
    source_ts: Optional[datetime] = None
    captured_ts: Optional[datetime] = None
    point: Optional[float] = None        # the line this price was quoted at (must equal the selection's line)
    quote_status: str = "fresh"          # fresh | stale | expired | unknown
    verification: str = "feed"           # feed | book_read | indicative | cached
    size: Optional[float] = None         # contracts available on the book (None = the venue publishes no limit)
    fill_qty: Optional[float] = None     # contracts the intended order would fill
    partial: bool = False                # the book cannot fill the intended quantity
    tie_rule: Optional[str] = None       # declared tie handling (venue contracts)
    fee_known: bool = True               # False when the venue's fee for this market is unknown (never assumed zero)
    price_age_min: Optional[float] = None      # minutes since the price last changed (source clock)
    verified_age_min: Optional[float] = None   # minutes since availability was last verified (capture clock)
    status_reason: str = ""              # why the offer is not usable, in plain words
    depth: Optional[List[Any]] = None    # order-book asks [[price, size], ...] as read (so a stake can be re-quoted at another size)
    fee_rate: Optional[float] = None     # the venue's published taker rate for this market, when known
    clock_error: str = ""                # set when the book clock is later than our capture / evaluation time, or the capture is after the evaluation time
    settlement_basis: str = ""           # incl_ot | regulation | unknown (markets/settlement.py); "" when the market was not looked up
    not_sized: str = ""                  # the reason code when this price is shown but never sized (settlement_basis | settlement_suspect); "" otherwise


# Eligibility states for a recommendation (the audit's economic eligibility)
ELIGIBILITY = ("eligible", "watch_price", "watch_data", "stale", "unverified", "expired", "suspended", "research_only")
REASON_TEXT = {
    "nonpositive_net_ev": "The best usable price is at or below the fair price: no expected value, so no stake.",
    "no_price_at_my_books": "None of your sportsbooks price this side right now.",
    "no_price": "No price on this side right now.",
    "quote_expired": "The offer is older than the freshness limit; re-scan to refresh it.",
    "quote_stale": "The offer is older than the freshness limit for this feed and time to start; no stake until it is re-verified.",
    "quote_clock_unknown": "The feed did not say when this price was last updated, so its freshness cannot be verified.",
    "quote_clock_error": "The book's price time is later than our capture time or the current time, or our capture time is later than the time being evaluated. That is a data error, so the price is not treated as current.",
    "quote_unverified": "The venue price is indicative (a displayed price, not an executable offer with size).",
    "reference_stale": "The reference price is older than the freshness limit, so the estimate is not current.",
    "reference_expired": "The reference price is far too old to estimate from.",
    "reference_clock_unknown": "The reference feed gave no update time for its price.",
    "insufficient_depth": "The order book cannot fill the intended quantity at an acceptable price.",
    "fee_unknown": "The venue's fee for this market is unknown; Iridium never assumes it is zero.",
    "contract_mismatch": "The venue contract does not settle in the same states as the selection, so it is not comparable.",
    "event_started": "The game has started.",
    "insufficient_history": "Not enough price history to judge the move.",
    "unvalidated_model": "The model estimate is experimental and is not used for stakes.",
    "missing_inputs": "Required inputs are missing for this game.",
    "synthetic_data": "Demo data: research only, never a real recommendation.",
    "exposure_limit": "Portfolio exposure limit reached for this event, team or venue.",
    "no_pinnacle_reference": "Pinnacle has no price on this line. The reference shown is a fallback (other sharp books, or the average of all books), so no stake is sized against it.",
    "exposure_unknown": "Your open bets or your saved limits could not be read, so the room under your limits is unknown and no stake is sized.",
    "settlement_basis": "This venue settles the bet on a different period of play than the reference price (regulation time only against overtime included), or its rule has not been read. The two prices are different bets, so no stake is shown.",
    "settlement_suspect": "Three or more venues of one group all price this side far above the reference price. That pattern usually means they settle the bet by a different rule, so no stake is shown until the rule is read.",
    "settlement_unknown": "How the venue contract settles a tie or push is not known for this line, so the two prices cannot be compared.",
    "source_failed": "The data source for this league failed on the last scan; this is the last valid observation, kept and marked stale.",
    "line_changed": "The line changed after the price was captured; the comparison is no longer valid.",
    "market_suspended": "The market is suspended at the book.",
    "below_minimum": "The approved stake is below the venue's minimum order.",
}


@dataclass
class Pick:
    """One priced recommendation (a *decision snapshot* once saved).

    Every displayed quantity refers to the same quote: best_venue carries the quote's clocks and line."""
    event: Event
    market: str
    side: str
    point: Optional[float]
    fair_prob: float                     # devigged Pinnacle (or consensus fallback) = market reference probability
    fair_source: str                     # pinnacle | semi_sharp | consensus
    best_venue: Optional[VenuePrice]
    ev: float                            # per unit at best venue (after fees); 0 when unpriced
    edge: float                          # prob points
    kelly_pct: float                     # recommended fraction of bankroll (0 = no stake)
    stake: float                         # currency; 0 stays 0 (never replaced by a flat unit)
    tier: str                            # A / B / C  (evidence grade; see eligibility for whether it is playable)
    confluence: float                    # 0..100 descriptive
    psr: float                           # best Pinnacle movement score on this side (descriptive)
    families: List[str]                  # signal families agreeing
    signals: List[Signal]
    explanation: List[str]
    all_venues: List[VenuePrice] = field(default_factory=list)
    model_prob: Optional[float] = None
    model_status: str = "experimental"   # experimental | validated | missing
    conflicts: List[str] = field(default_factory=list)
    best_anywhere: Optional[VenuePrice] = None   # best price across every book we see (may not be one of yours)
    ev_anywhere: Optional[float] = None
    price_note: str = ""
    eligibility: str = "watch_price"
    reason_codes: List[str] = field(default_factory=list)
    min_price_decimal: Optional[float] = None    # the price at which EV turns positive (fair odds)
    policy_version: str = "decision-policy/5"
    decision_id: Optional[int] = None
    freshness: Dict[str, Any] = field(default_factory=dict)    # offer / reference status, ages and the limits that applied
    portfolio: Dict[str, Any] = field(default_factory=dict)    # unconstrained Kelly vs approved stake, binding constraint, budget left
    contract: Dict[str, Any] = field(default_factory=dict)     # the exact proposition (period, tie rule, overtime) and venue contract id
    model_prob_basis: str = "P(win | decided)"                # what model_prob is a probability OF (the same basis the reference uses)
    maker_plan: Dict[str, Any] = field(default_factory=dict)   # the resting-bid plan beside the taker price (markets.bridge.maker_plan)
    settlement_warnings: List[Dict[str, str]] = field(default_factory=list)   # where the venue contract and the sportsbook line settle differently

    @property
    def selection(self) -> str:
        return selection_key(self.event.id, self.market, self.side, self.point)

    def to_dict(self) -> Dict[str, Any]:
        from .markets import book_name
        from .core.odds import decimal_to_american

        def venue(v: Optional[VenuePrice]) -> Optional[Dict[str, Any]]:
            if not v:
                return None
            d = asdict(v)
            d["source_ts"], d["captured_ts"] = iso(v.source_ts), iso(v.captured_ts)
            d["name"] = book_name(v.venue)
            d["american"] = decimal_to_american(v.decimal) if v.decimal and v.decimal > 1 else None
            return d

        return {
            "event": self.event.to_dict(),
            "selection_key": self.selection,
            "market": self.market,
            "side": self.side,
            "point": self.point,
            "fair_prob": self.fair_prob,
            "fair_source": self.fair_source,
            "best_venue": venue(self.best_venue),
            "best_anywhere": venue(self.best_anywhere),
            "ev_anywhere": self.ev_anywhere,
            "price_note": self.price_note,
            "all_venues": [venue(v) for v in self.all_venues],
            "ev": self.ev,
            "edge": self.edge,
            "kelly_pct": self.kelly_pct,
            "stake": self.stake,
            "tier": self.tier,
            "confluence": self.confluence,
            "psr": self.psr,
            "families": self.families,
            "signals": [s.to_dict() for s in self.signals],
            "explanation": self.explanation,
            "model_prob": self.model_prob,
            "model_prob_basis": self.model_prob_basis,
            "model_status": self.model_status,
            "conflicts": self.conflicts,
            "eligibility": self.eligibility,
            "reason_codes": self.reason_codes,
            "reasons": [REASON_TEXT.get(c, c) for c in self.reason_codes],
            "min_price_decimal": self.min_price_decimal,
            "min_price_american": (decimal_to_american(self.min_price_decimal) if self.min_price_decimal and self.min_price_decimal > 1 else None),
            "policy_version": self.policy_version,
            "decision_id": self.decision_id,
            "freshness": self.freshness,
            "portfolio": self.portfolio,
            "contract": self.contract,
            "commence": iso(self.event.commence),
            "maker_plan": self.maker_plan,
            "settlement_warnings": self.settlement_warnings,
        }
