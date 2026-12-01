"""
Contract registry: the exact thing a price is for, and whether two prices are for the SAME thing.

A sportsbook line and a prediction-market share can only be compared when they pay out in the same
states. "Eagles win" at a sportsbook (two-way, a tie is a push) and "YES Eagles" on Kalshi (a tie
resolves NO) are different propositions; the gap is small but it is not zero, so it is carried as an
explicit cash flow instead of being ignored. "NO Eagles" is kept as its own proposition ("Eagles do
not win": Cowboys win OR tie), never silently relabelled "Cowboys".

    Contract(venue, contract_id, event_id, sport, league, home, away, start, game_number,
             market, side, point, period, tie_rule, overtime, resolution_source, url, ...)

Binding a venue market to one of our events demands the two team names AND agreement on the start
time when the venue publishes one. When it does not, the match is accepted only if it is the only
candidate for those teams at the venue and the only event for those teams in our scan window:
two dates or a doubleheader with the same participants stay unbound (reason `ambiguous`).

Order books: `fill_cost()` walks the asks for a proposed quantity and reports the average price,
how much was available, and whether the fill would be partial. Kalshi publishes bids only; the YES
asks are the mirror of the NO bids (ask_yes = 1 - bid_no).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import Event, fmt_line

# tie / draw handling of a proposition when the game can end level in regulation (NFL, NCAAF, soccer 2-way lines, ...)
TIE_PUSH = "push"        # stake refunded (sportsbook two-way moneyline, integer lines)
TIE_LOSS = "loss"        # the share loses (a YES "X wins" share on a tie)
TIE_WIN = "win"          # the share wins (a NO "X wins" share on a tie)
TIE_HALF = "half"        # resolves 50-50 (declared venue rule)
TIE_NA = "na"            # a tie is impossible or is its own side (three-way markets)
TIE_PAYOUT = {TIE_PUSH: None, TIE_LOSS: 0.0, TIE_WIN: 1.0, TIE_HALF: 0.5, TIE_NA: None}

# sports whose regulation game can end level AND whose main moneyline is two-way
TIE_POSSIBLE = {"nfl": 0.003, "ncaaf": 0.0}   # ncaaf uses overtime until decided; kept explicit at 0
BIND_WINDOW = timedelta(hours=6)


@dataclass
class Contract:
    venue: str
    contract_id: Optional[str]          # ticker (Kalshi), token/condition id (Polymarket), None for a sportsbook line
    event_id: Optional[str]             # our canonical event once bound
    sport: str
    league: Optional[str]
    home: str
    away: str
    start: Optional[datetime]
    game_number: Optional[int]
    market: str                         # h2h | spreads | totals
    side: str                           # outcome name; "not <team>" for a NO share
    point: Optional[float]              # the side's own signed line
    period: str = "full_game"
    tie_rule: str = TIE_PUSH
    overtime: bool = True               # overtime / extra periods count
    resolution_source: str = "official score"
    url: Optional[str] = None
    rules_verified: bool = False        # True only when the rule text was checked for this exact contract
    fee_rate: Optional[float] = None    # venue taker fee rate when known (fraction)
    tick: Optional[float] = None
    min_qty: Optional[float] = None
    bind_reason: str = "bound"          # bound | ambiguous | unbound | no_start_time
    prop: Optional[Any] = None          # a player prop's canonical proposition (markets.propositions.Proposition); None for game markets

    @property
    def selection_key(self) -> str:
        return f"{self.event_id or 'unbound'}|{self.market}|{self.side}|{fmt_line(self.market, self.point)}"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["start"] = self.start.isoformat() if self.start else None
        d["selection_key"] = self.selection_key
        return d


def sportsbook_contract(event: Event, market: str, side: str, point: Optional[float], three_way: bool) -> Contract:
    """The proposition behind a sportsbook quote (the settlement rules of iridium.signals.ledger.grade_side)."""
    if market == "h2h":
        tie = TIE_NA if three_way or event.sport not in TIE_POSSIBLE else TIE_PUSH
    else:
        tie = TIE_PUSH                                              # integer lines push; half lines never tie
    return Contract("sportsbook", None, event.id, event.sport, event.league, event.home, event.away, event.commence, event.game_number,
                    market, side, point, "full_game", tie, True, "official score", None, True)


def tie_probability(sport: str, market: str, three_way: bool) -> float:
    if market != "h2h" or three_way:
        return 0.0
    return TIE_POSSIBLE.get(sport, 0.0)


def push_probability(sport: str, market: str, point: Optional[float]) -> float:
    """Estimated push mass of an integer line from the sport's margin / total spread (0 for half lines and moneylines).
    The mass of a normal distribution within half a point of its centre: 0.3989 / sd. Key numbers are not modelled."""
    if market not in ("spreads", "totals") or point is None or abs(float(point) - round(float(point))) > 1e-9:
        return 0.0
    from .. import sports
    try:
        spec = sports.get(sport)
    except KeyError:
        return 0.0
    sd = spec.margin_sd if market == "spreads" else spec.total_sd
    return (0.3989 / sd) if sd else 0.0


# ------------------------------------------------------------------ where a venue contract and a sportsbook line part ways
RULES_DISCLAIMER = "General contract summary only; verify the full exchange rulebook before trading."
OVERTIME_LEAGUES = ("nfl", "nhl", "nba")
_TIE_WORDS = {TIE_LOSS: "a loss for this side", "split": "a 50-50 split", TIE_HALF: "a 50-50 split", "50-50": "a 50-50 split", TIE_WIN: "a win for this side"}


def settlement_divergence_warnings(sport: str, market: str, tie_rule: Optional[str], three_way: bool = False) -> List[Dict[str, str]]:
    """The known ways a Kalshi sports contract can settle differently from the sportsbook line it is compared with, for this
    sport, market and declared tie rule. A short catalogue of general information, read from rule summaries: it is not the
    contract's own text and not advice, and every entry carries RULES_DISCLAIMER. `tie_rule` None means the rule was not read."""
    def w(code: str, severity: str, title: str, detail: str) -> Dict[str, str]:
        return {"code": code, "severity": severity, "title": title, "detail": detail, "disclaimer": RULES_DISCLAIMER}

    out: List[Dict[str, str]] = []
    sport = (sport or "").lower()
    if sport == "mlb":
        out.append(w("mlb_postponement", "warn", "Postponed games settle differently",
                     "A sportsbook usually voids a bet on a game that is not played inside its own window. A Kalshi sports contract may stay open for the "
                     "rescheduled game, or settle at a last fair market price under the exchange's postponement rules once the delay passes about 48 hours. "
                     "A hedge across the two can end with one leg voided and the other still open."))
    if sport == "soccer" or three_way:
        out.append(w("soccer_regulation_draw", "warn", "Draws and extra time",
                     "A sportsbook moneyline settles on regulation time and the draw is its own outcome. A Kalshi two-way or three-way contract may count "
                     "extra time, or settle a draw by its own rule. Unless both legs treat a draw the same way, a hedge can lose on both when the match ends level."))
    p_tie = tie_probability(sport, market, three_way)
    if p_tie > 0 and tie_rule is None:
        out.append(w("tie_rule_unknown", "warn", "Tie rule not declared",
                     "This game can end level and the venue's rule for a tie was not read. An unknown tie rule blocks EV sizing: no maker bid and no cancel "
                     "trigger is shown until the rule is known."))
    elif tie_rule in _TIE_WORDS and (p_tie > 0 or sport in OVERTIME_LEAGUES):
        out.append(w("tie_rule_differs", "warn", "A tie settles differently here",
                     f"The contract settles a tie as {_TIE_WORDS[tie_rule]}; a sportsbook two-way moneyline refunds the stake. The tie is priced as its own "
                     "cash flow, so the two prices are not like for like."))
    elif tie_rule is None and sport in OVERTIME_LEAGUES and market == "h2h":
        out.append(w("overtime_rule_unverified", "info", "Overtime rule not read",
                     "Sportsbooks count overtime on a moneyline in this league. The venue's own rule for overtime and ties was not read for this contract; "
                     "check that overtime counts before comparing prices."))
    out.append(w("summary_not_full_rules", "info", "A rule summary is not the full contract",
                 "The summary an exchange app shows can leave out edge cases in the filed contract terms: the approved result source, how a postponed or "
                 "rescheduled game is handled, and partial settlement when a named player does not take part."))
    return out


def equivalent(a: Contract, b: Contract) -> Tuple[bool, List[str]]:
    """Do the two contracts pay out in the same states? Returns (equivalent, differences)."""
    if a.prop is not None or b.prop is not None:
        # player props: the same statement about the same player, or the reason they differ ("push state differs" for a
        # whole-number sportsbook line against a venue rung). Game markets below are unchanged.
        if a.prop is None or b.prop is None:
            return False, ["different proposition"]
        from .propositions import compare
        return compare(a.prop, b.prop)
    diffs: List[str] = []
    if (a.event_id or "") != (b.event_id or "") or not a.event_id:
        diffs.append("different or unbound event")
    if a.market != b.market or a.side != b.side:
        diffs.append("different proposition")
    if (a.point is None) != (b.point is None) or (a.point is not None and b.point is not None and abs(float(a.point) - float(b.point)) > 1e-9):
        diffs.append("different line")
    if a.period != b.period:
        diffs.append("different period")
    if a.overtime != b.overtime:
        diffs.append("overtime treated differently")
    if a.tie_rule != b.tie_rule and tie_probability(a.sport, a.market, a.tie_rule == TIE_NA) > 0:
        diffs.append(f"tie rule differs ({a.tie_rule} vs {b.tie_rule})")
    return (not diffs), diffs


def bind(candidates: Sequence[Dict[str, Any]], event: Event, sibling_events: int = 1) -> Tuple[Optional[Dict[str, Any]], str]:
    """Pick the one venue market that is this event. `candidates` already name both teams; each may carry `start`.

    sibling_events: how many events in our scan window share these two teams (a doubleheader = 2)."""
    with_time = [c for c in candidates if c.get("start")]
    if with_time:
        near = [c for c in with_time if abs(c["start"] - event.commence) <= BIND_WINDOW]
        if len(near) == 1:
            return near[0], "bound"
        return None, ("ambiguous" if len(near) > 1 else "no_match_at_start_time")
    if len(candidates) == 1 and sibling_events <= 1:
        return candidates[0], "bound_without_start_time"
    return None, ("ambiguous" if candidates else "unbound")


# ------------------------------------------------------------------ order books and fills
def kalshi_asks(book: Dict[str, Any], side: str) -> List[Tuple[float, float]]:
    """Asks for `side` ("yes" | "no") from a Kalshi order book, cheapest first. Kalshi lists BIDS per side;
    an ask on YES is a bid on NO at the mirror price (ask_yes = 1 - bid_no).

    Two payload shapes are accepted (docs.kalshi.com/getting_started/orderbook_responses, read 2026-10-31):
      * fixed point: {"yes_dollars": [["0.4200", "13.00"], ...], "no_dollars": [...]}: dollar prices and contract counts as
        STRINGS (subpenny prices and fractional contracts allowed), ascending by price, best bid last;
      * legacy: {"yes": [[42, 13], ...], "no": [...]}: integer cents and whole contracts.
    A level that is not a [price, quantity] pair, a price outside (0, 1) or a non-positive quantity is dropped; a book that
    has neither shape yields no asks (never a guessed price)."""
    other = "no" if side == "yes" else "yes"
    book = book or {}
    if isinstance(book.get("orderbook_fp"), dict) or isinstance(book.get("orderbook"), dict):
        book = book.get("orderbook_fp") or book.get("orderbook") or {}
    fp = other + "_dollars"
    levels = book.get(fp) if book.get(fp) is not None else (book.get(other) or [])
    cents = book.get(fp) is None
    out: List[Tuple[float, float]] = []
    for lv in levels or []:
        try:
            price = float(lv[0])
            qty = float(lv[1])
        except (TypeError, ValueError, IndexError):
            continue
        if cents and price > 1.0:       # legacy integer cents
            price /= 100.0
        if 0.0 < price < 1.0 and qty > 0:
            out.append((round(1.0 - price, 6), qty))
    out.sort(key=lambda x: x[0])
    return out


def polymarket_asks(book: Dict[str, Any]) -> List[Tuple[float, float]]:
    """Asks from a Polymarket CLOB book ({"asks": [{"price": "0.52", "size": "100"}, ...]}), cheapest first."""
    out: List[Tuple[float, float]] = []
    for lv in (book or {}).get("asks") or []:
        try:
            price, qty = float(lv.get("price")), float(lv.get("size"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0.0 < price < 1.0 and qty > 0:
            out.append((price, qty))
    out.sort(key=lambda x: x[0])
    return out


@dataclass
class Fill:
    quantity: float               # contracts the fill covers
    avg_price: float              # average price paid per contract
    available: float              # total contracts on offer across the book
    partial: bool                 # True when the book cannot fill the requested quantity
    levels_used: List[Tuple[float, float]] = field(default_factory=list)


def fill_cost(asks: Sequence[Tuple[float, float]], quantity: float) -> Optional[Fill]:
    """Average fill price for `quantity` contracts walking the asks. None when the book is empty."""
    if not asks or quantity <= 0:
        return None
    left, cost, used = float(quantity), 0.0, []
    for price, qty in asks:
        take = min(left, qty)
        cost += take * price
        used.append((price, take))
        left -= take
        if left <= 1e-9:
            break
    filled = quantity - max(0.0, left)
    available = sum(q for _p, q in asks)
    return Fill(filled, (cost / filled) if filled > 0 else asks[0][0], available, left > 1e-9, used)


def best_ask(asks: Sequence[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
    return asks[0] if asks else None
