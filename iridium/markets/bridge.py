"""
The Venue Bridge: every pick is priced at EVERY venue we can see, then at the venues you use.

  * Sportsbook prices come from The Odds API with the bookmaker's own clock. Prediction-market
    prices are EXECUTABLE only when an order book was read (an ask with a size); a displayed
    price from a market list is indicative and never carries a stake.
  * Costs are solved at the intended size: Kelly proposes a stake, the stake becomes a quantity,
    the quantity is filled across the asks, the venue fee is charged once for that order, the
    all-in cost per share re-prices the EV and Kelly, and the loop repeats until it settles.
    A partial fill or an unknown fee is reported, never papered over.
  * Freshness is checked on BOTH sides: the offer (price age on the source clock and the time
    since its availability was verified) and the reference estimate. Anything stale, expired,
    suspended, unverified or without a clock has no actionable stake.
  * A venue contract is compared with the selection only when it settles in the same states; a
    declared tie rule that differs (an NFL tie) is carried as its own cash flow.
  * Kelly says 0 at or below the fair price. Zero stays zero. Iridium never swaps a zero for a
    "flat unit".
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import Settings
from ..core import ev as ev_mod
from ..core import kelly
from ..markets import EXCHANGES, PREDICTION_MARKETS, US_BOOKS, US_MARKETS, book_class, book_name, venue_group
from ..markets.contracts import TIE_PAYOUT, fill_cost, push_probability, tie_probability
from ..markets.contracts import settlement_divergence_warnings
from ..markets.consensus import devigged_consensus_reference
from ..markets.fees import polymarket_us_fee
from . import settlement
from ..markets.view import OutcomeView, age_status, freshness, freshness_limits
from ..models import VenuePrice, utcnow

MAX_PARTIAL_SHORTFALL = 0.25     # a fill covering less than 75% of the intended quantity is "insufficient depth"


def contract_fee(venue: str, price: float, settings: Settings, contracts: float = 1.0, fee_rate: Optional[float] = None) -> Optional[float]:
    """Total fee for an ORDER of `contracts` at `price`, in the venue's own rounding. None = unknown."""
    if venue == "kalshi":
        return ev_mod.kalshi_fee(price, contracts, fee_rate if fee_rate is not None else settings.kalshi_fee_rate)
    if venue == "polymarket":
        rate = fee_rate if fee_rate is not None else settings.polymarket_fee_rate
        return ev_mod.polymarket_fee(price, contracts, rate)
    if venue == "polymarket_us":
        return polymarket_us_fee(price, contracts, fee_rate if fee_rate is not None else settings.polymarket_us_fee_rate)
    return 0.0


def _minutes_to_start(now: datetime, commence: Optional[datetime]) -> Optional[float]:
    return (commence - now).total_seconds() / 60.0 if commence else None


def venue_prices(ov: OutcomeView, settings: Settings, now: Optional[datetime] = None, commence: Optional[datetime] = None,
                 quantity: Optional[float] = None) -> List[VenuePrice]:
    """One VenuePrice per venue, best effective payout first. `quantity` (contracts) prices prediction markets at size."""
    now = now or utcnow()
    mts = _minutes_to_start(now, commence)
    out: List[VenuePrice] = []
    seen = set()
    for q in ov.quotes:
        if q.book in seen:
            continue
        seen.add(q.book)
        f = freshness(q, now, settings, mts)
        cls = book_class(q.book)
        if cls == "prediction":
            price = 1.0 / q.decimal
            qty = max(1.0, float(quantity or 1.0))
            fill_qty, partial, avg = qty, False, price
            if q.depth:
                fl = fill_cost(q.depth, qty)
                if fl:
                    fill_qty, partial, avg = fl.quantity, fl.partial, fl.avg_price
            elif q.size is not None:
                fill_qty = min(qty, q.size)
                partial = fill_qty + 1e-9 < qty
            fee = contract_fee(q.book, avg, settings, max(1.0, fill_qty), q.fee_rate)
            fee_known = fee is not None
            cost = avg + ((fee or 0.0) / max(1.0, fill_qty))
            eff = (1.0 / cost) if cost > 0 else 0.0
            vp = VenuePrice(q.book, eff, avg, fee or 0.0, q.contract_id, None, q.source_ts, q.captured_ts, q.point, f["status"], q.verification,
                            q.size, fill_qty, partial, q.tie_rule, fee_known, f["price_age_min"], f["verified_age_min"], "", q.depth, q.fee_rate)
        else:
            # an exchange takes a commission the feed does not carry and whose schedule has not been read: unknown, never "no fee"
            vp = VenuePrice(q.book, q.decimal, None, 0.0, None, None, q.source_ts, q.captured_ts, q.point, f["status"], q.verification,
                            None, None, False, None, q.book not in EXCHANGES, f["price_age_min"], f["verified_age_min"])
        vp.clock_error = str(f.get("clock_error") or "")
        vp.status_reason = _status_reason(vp, f)
        out.append(vp)
    out.sort(key=lambda v: v.decimal, reverse=True)
    return out


def _status_reason(v: VenuePrice, f: Dict[str, Any]) -> str:
    if v.quote_status == "fresh":
        return ""
    if v.quote_status == "unverified":
        return "indicative price, no executable offer" if v.verification == "indicative" else "cached price, not re-verified"
    if v.clock_error:
        return f"clock error: {v.clock_error}, so the price is not treated as current"
    if v.quote_status == "unknown":
        return "feed gave no update time"
    if v.quote_status == "suspended":
        return "market suspended"
    age = v.price_age_min if v.price_age_min is not None else v.verified_age_min
    return f"{v.quote_status}: {age:.0f} min old (limit {f['stale_after_min']:.0f})" if age is not None else v.quote_status


def my_books(settings: Settings) -> List[str]:
    """The sportsbooks the user has accounts with (set in the dashboard); empty = no restriction."""
    return [b.lower() for b in (getattr(settings, "my_books", None) or [])]


def limited_books(settings: Settings) -> List[str]:
    """Books the user marked as having limited their account (Settings > Profile): never a usable price, never a stake."""
    return [b.lower() for b in (getattr(settings, "limited_books", None) or [])]


def allowed(venues: List[VenuePrice], settings: Settings) -> List[VenuePrice]:
    limited = set(limited_books(settings))
    if limited:
        venues = [v for v in venues if v.venue.lower() not in limited]
    mine = set(my_books(settings))
    if mine:
        return [v for v in venues if v.venue.lower() in mine]
    # no list of your own: a stake (and so a sealed paper order) needs a venue a reader in the United States can use, the
    # same set the board reads with by default (engine.board.resolve_scope). The best price anywhere is still recorded.
    if not getattr(settings, "all_venues", False):       # set only by the board's read-time "All Global" scope: a view, never sealed
        venues = [v for v in venues if v.venue.lower() in US_MARKETS | US_BOOKS]
    allow = set(settings.venues)
    if "all" in allow or not allow:
        return venues
    if "sportsbooks" in allow:
        return [v for v in venues if book_class(v.venue) != "prediction" or v.venue in allow]
    return [v for v in venues if v.venue in allow]


# The tripwire, for a rule nobody has read yet: when this many books of ONE venue group each price the same side of the same
# line more than this far above the reference's no-vig price, the group is probably pricing a different bet. Aidan chose the
# gap on 19 December 2026 from docs/audit/SETTLEMENT-BASIS-2026-12.md (it is a frozen rule: ask before changing it).
TRIPWIRE_GAP, TRIPWIRE_BOOKS = 0.03, 3
GROUP_LABELS = {"us_markets": "US market", "us_books": "US sportsbook", "offshore": "offshore", "international": "international"}


def suspect_groups(ov: OutcomeView) -> set:
    """Venue groups whose books sit together, far above a Pinnacle reference, on this side of this line."""
    if ov.fair is None or ov.fair_source != "pinnacle":
        return set()
    far = {q.book for q in ov.quotes if q.status == "open" and q.decimal * float(ov.fair) - 1.0 > TRIPWIRE_GAP}
    groups = [venue_group(b) for b in far]
    return {g for g in set(groups) if groups.count(g) >= TRIPWIRE_BOOKS}


def usable(v: VenuePrice) -> bool:
    return v.quote_status == "fresh" and v.fee_known


def _reference(ov: OutcomeView, settings: Settings, now: datetime, mts: Optional[float]) -> Dict[str, Any]:
    cls = "sharp" if ov.fair_source == "pinnacle" else "soft"
    stale, expire = freshness_limits(settings, cls, "feed", mts)
    age = (now - ov.ref_ts).total_seconds() / 60.0 if ov.ref_ts else None
    status = age_status(age, stale, expire, ov.ref_clock_known and ov.ref_ts is not None) if ov.fair is not None else "missing"
    return {"status": status, "age_min": (round(age, 1) if age is not None else None), "source": ov.fair_source, "stale_after_min": round(stale, 1), "expire_after_min": round(expire, 1)}


def _ev_and_plan(ov: OutcomeView, v: VenuePrice, settings: Settings, p_tie: float, three_way: bool, p_push: float = 0.0) -> Dict[str, Any]:
    """Net EV per unit staked and the UNCONSTRAINED Kelly plan at this venue's all-in price, with the contract's own tie / push
    cash flows. The reference is P(win | decided). A sportsbook refunds a push, so the EV scales by the decided mass and Kelly's
    decided-probability formulation is unchanged. A venue CONTRACT settles its tie / push state by its declared rule (a YES share
    loses on an NFL tie; an integer-line contract may pay nothing on a push), so that state is a third cash flow with the
    contract's own payout: with P(win | decided) = .55, push mass .10, all-in cost .52 and a zero push payout the EV is -4.81%."""
    if ov.fair is None:
        raise ValueError("a side with no reference probability cannot be priced")
    p = float(ov.fair)                                  # the reference: P(win | decided)
    p_kelly = p
    if v.raw_price is not None:                         # binary share: payout 1 on a win, all-in cost per share
        cost = 1.0 / v.decimal if v.decimal > 0 else 10.0
        tie_pay = TIE_PAYOUT.get(v.tie_rule or "loss")
        tie_pay = cost if tie_pay is None else tie_pay  # a declared push refunds the cost
        p_void = min(1.0, p_tie + p_push)               # every state that is neither a win nor a loss of the proposition
        p_win = p * (1.0 - p_void)
        ev_unit = ev_mod.contract_cashflow_ev(p_win, cost, p_void, tie_pay)
        edge = p - cost
        payout_dec = 1.0 / cost
        if p_void > 0 and tie_pay != cost:              # a tie that is not a refund is a real outcome for Kelly
            p_kelly = p_win + p_void * (tie_pay / 1.0)  # ponytail: a half payout counted as half a win; exact multi-outcome Kelly if ties ever matter
    else:
        r = ev_mod.expected_value(p, v.decimal) if v.decimal > 1.0 else None
        ev_unit = (r.ev_per_unit * (1.0 - p_push)) if r else -1.0        # cash flow with the push refunded: EV = P(win)(d-1) - P(loss)
        edge = (r.edge if r else p - 1.0)
        payout_dec = v.decimal
    try:
        plan = kelly.plan(p_kelly, payout_dec, settings.bankroll, settings.kelly_fraction, settings.max_stake_pct) if payout_dec > 1.0 and ev_unit > 0 else None
    except ValueError:
        plan = None
    return {"ev": ev_unit, "edge": edge, "plan": plan}


def best_for(ov: OutcomeView, settings: Settings, now: Optional[datetime] = None, commence: Optional[datetime] = None,
             sport: str = "", three_way: bool = False) -> Dict[str, Any]:
    """Best price anywhere, best USABLE price (fresh, verified, fee known, at the venues you use), EV, stake, reasons.

    The stake is the unconstrained quarter-Kelly amount at the verified all-in cost at size; the portfolio step
    (engine.portfolio) may lower it afterwards and records why."""
    now = now or utcnow()
    mts = _minutes_to_start(now, commence)
    p_tie = tie_probability(sport, ov_market(ov), three_way) if sport else 0.0
    p_push = push_probability(sport, ov_market(ov), ov.point) if sport else 0.0
    reasons: List[str] = []
    result: Dict[str, Any] = {"all": [], "allowed": [], "best": None, "best_anywhere": None, "ev": None, "edge": None, "kelly_pct": 0.0, "stake": 0.0,
                                 "stake_note": "", "price_note": "", "ev_anywhere": None, "reasons": reasons,
                                 "min_price_decimal": (1.0 / ov.fair) if ov.fair else None, "freshness": {"reference": _reference(ov, settings, now, mts)},
                                 "full_kelly": 0.0, "quantity": None}
    result["maker_plan"] = maker_plan(ov, settings, result["freshness"]["reference"]["status"], p_tie, p_push, now, mts)
    result["settlement_warnings"] = settlement_divergence_warnings(sport, ov_market(ov), result["maker_plan"]["tie_rule"], three_way) if sport else []
    all_v = venue_prices(ov, settings, now, commence)
    result["all"], result["best_anywhere"] = all_v, (all_v[0] if all_v else None)
    market = ov_market(ov)
    # a venue that settles on another period of play than the reference prices a different bet: shown, never sized. The verdict
    # is written on the price itself (not_sized), so the allocator's re-quote, the ticket and the Lens all read this one answer.
    suspect = suspect_groups(ov)
    for v in all_v:
        v.settlement_basis = settlement.basis(v.venue, sport, market) if sport else ""
        v.not_sized = ("settlement_basis" if sport and not settlement.comparable(v.venue, sport, market) else
                       "settlement_suspect" if venue_group(v.venue) in suspect else "")
    in_scope = allowed(all_v, settings)
    mine = [v for v in in_scope if not v.not_sized]
    other_rule = [v for v in in_scope if v not in mine]
    result["allowed"] = mine
    if result["best_anywhere"] is not None and ov.fair is not None and ov.fair_source == "pinnacle" and result["best_anywhere"].decimal > 1.0 and not result["best_anywhere"].not_sized:
        result["ev_anywhere"] = _ev_and_plan(ov, result["best_anywhere"], settings, p_tie, three_way, p_push)["ev"]
    good = [v for v in mine if usable(v)]
    if other_rule and other_rule[0].decimal > (good[0].decimal if good else 0.0):
        top = other_rule[0]
        read_rule = top.not_sized != "settlement_basis"
        what = {settlement.REGULATION: "settles on regulation time only", settlement.INCL_OT: "counts overtime"}.get(top.settlement_basis, "has not had its settlement rule read")
        result["price_note"] = (f"{TRIPWIRE_BOOKS} or more {GROUP_LABELS[venue_group(top.venue)]} venues all price this side more than {100 * TRIPWIRE_GAP:.0f}% above the reference: "
                                f"possibly a different settlement rule, so {book_name(top.venue)} is not compared." if read_rule else
                                f"{book_name(top.venue)} shows a higher price, but it {what} and the reference price does not: a different bet, so it is not compared.")
    if not good:
        best_any = result["best_anywhere"]
        if other_rule and not mine:
            reasons.append(other_rule[0].not_sized)
            result["best"] = other_rule[0]
            result["stake_note"] = result["price_note"]
        elif mine:
            top = mine[0]
            code = {"stale": "quote_stale", "expired": "quote_expired", "unknown": "quote_clock_unknown", "unverified": "quote_unverified", "suspended": "market_suspended"}.get(top.quote_status, "quote_stale")
            if top.clock_error:
                code = "quote_clock_error"
            if not top.fee_known:
                code = "fee_unknown"
            reasons.append(code)
            result["best"] = top
            result["freshness"]["offer"] = {"status": top.quote_status, "price_age_min": top.price_age_min, "verified_age_min": top.verified_age_min, "verification": top.verification, "clock_error": top.clock_error or None}
            result["stake_note"] = {"quote_stale": "The best price at your books is past the freshness limit for this feed; re-scan before betting.",
                                    "quote_expired": "Every price at your books is far past the freshness limit; re-scan before betting.",
                                    "quote_clock_unknown": "The feed did not say when this price was last updated.",
                                    "quote_clock_error": "A price or capture time is later than it can be (after our capture time or the time being evaluated), a data error; re-scan before betting.",
                                    "quote_unverified": "The venue shows a price but no executable offer was read.",
                                    "market_suspended": "The market is suspended.", "fee_unknown": "The venue's fee for this market is unknown; set it before trading."}[code]
        elif best_any is not None and (my_books(settings) or limited_books(settings)):
            reasons.append("no_price_at_my_books")
            result["stake_note"] = f"None of your sportsbooks price this side right now. Best price anywhere is {book_name(best_any.venue)}" + (", which you marked as limited." if best_any.venue.lower() in limited_books(settings) else ".")
        elif best_any is not None:
            reasons.append("no_price_at_my_books")
            result["stake_note"] = f"No US venue prices this side right now. Best price anywhere is {book_name(best_any.venue)}; add it under My Venues to have it sized."
        else:
            reasons.append("no_price")
            result["stake_note"] = "No price on this side right now."
        return result
    if ov.fair is None:
        reasons.append("missing_inputs")
        return result
    ref = result["freshness"]["reference"]
    best = good[0]
    # ---- a fallback reference (other sharp books, or the average) is context, never a basis for a stake ----
    if ov.fair_source != "pinnacle":
        reasons.append("no_pinnacle_reference")
        result["best"] = best
        result["stake_note"] = "Pinnacle has no price on this line, so the reference shown is a fallback and no stake is sized against it."
        return result
    # ---- a venue contract is comparable only when its tie / push settlement is declared for this line ----
    if best.raw_price is not None and (p_tie > 0 or p_push > 0) and not best.tie_rule:
        reasons.append("settlement_unknown")
        result["best"] = best
        result["settlement"] = {"tie_probability": p_tie, "push_probability": p_push, "venue_tie_rule": None, "status": "unknown"}
        result["freshness"]["offer"] = {"status": best.quote_status, "price_age_min": best.price_age_min, "verified_age_min": best.verified_age_min, "verification": best.verification, "clock_error": best.clock_error or None}
        result["stake_note"] = "The venue has not declared how this contract settles a tie or push, so it cannot be compared with the sportsbook line."
        return result
    # ---- solve size, fill, fee and EV together (prediction markets) ----
    if best.raw_price is not None:
        qty = None
        for _ in range(5):
            cur = venue_prices(ov, settings, now, commence, qty)
            cand = [v for v in cur if v.venue == best.venue]
            if not cand:
                break
            best = cand[0]
            ep = _ev_and_plan(ov, best, settings, p_tie, three_way, p_push)
            stake = ep["plan"].stake if ep["plan"] else 0.0
            new_qty = max(1.0, round(stake / best.raw_price)) if stake > 0 and best.raw_price else 1.0
            if qty is not None and abs(new_qty - qty) < 1:
                break
            qty = new_qty
        result["quantity"] = qty
    ep = _ev_and_plan(ov, best, settings, p_tie, three_way, p_push)
    result["best"] = best
    result["push_probability"], result["tie_probability"] = p_push, p_tie
    result["ev"], result["edge"] = ep["ev"], ep["edge"]
    plan = ep["plan"]
    result["freshness"]["offer"] = {"status": best.quote_status, "price_age_min": best.price_age_min, "verified_age_min": best.verified_age_min, "verification": best.verification, "clock_error": best.clock_error or None}
    best_any = result["best_anywhere"]
    if best_any is not None and best_any.venue != best.venue and best_any.decimal > best.decimal + 1e-9 and usable(best_any) and not result["price_note"]:
        gap = (best_any.decimal - best.decimal) / best.decimal
        result["price_note"] = f"{book_name(best_any.venue)} has a better price ({gap*100:.1f}% more payout); it is not one of your books."
    result["settlement"] = {"tie_probability": p_tie, "push_probability": p_push, "venue_tie_rule": best.tie_rule if best.raw_price is not None else "push",
                            "status": ("declared" if best.raw_price is not None and (p_tie > 0 or p_push > 0) else ("equivalent" if best.raw_price is not None else "sportsbook"))}
    if plan is None or plan.stake <= 0 or ep["ev"] <= 0:
        reasons.append("nonpositive_net_ev")
        result["stake_note"] = "Price is at or below the fair price after fees: Kelly stake is 0."
        return result
    result["full_kelly"] = plan.full_kelly
    if ref["status"] != "fresh":
        reasons.append({"stale": "reference_stale", "expired": "reference_expired"}.get(ref["status"], "reference_clock_unknown"))
        result["stake_note"] = "The reference price behind the estimate is not current; no stake until it is refreshed."
        return result
    if best.partial and (best.fill_qty or 0) < (result["quantity"] or 1) * (1 - MAX_PARTIAL_SHORTFALL):
        reasons.append("insufficient_depth")
        result["stake_note"] = f"Only {best.fill_qty:g} of {result['quantity']:g} contracts are on offer at an acceptable price."
        return result
    stake = plan.stake
    if best.raw_price is not None and best.fill_qty is not None and best.partial:
        stake = round(best.fill_qty * best.raw_price, 2)       # size to what the book can actually fill
    min_qty = float(getattr(settings, f"{best.venue}_min_qty", 0) or 0)
    if best.raw_price is not None and min_qty and (result["quantity"] or 0) < min_qty:
        reasons.append("below_minimum")
        result["stake_note"] = f"The approved size ({result['quantity']:g} contracts) is below the venue minimum of {min_qty:g}."
        return result
    if stake < float(getattr(settings, "min_stake", 1.0)):
        reasons.append("below_minimum")
        result["stake_note"] = f"The Kelly stake ({stake:.2f}) is below the minimum bet of {float(getattr(settings, 'min_stake', 1.0)):.2f}: not a genuine order."
        return result
    result["kelly_pct"], result["stake"] = plan.recommended, stake
    if plan.capped:
        result["stake_note"] = f"Stake capped at {100*settings.max_stake_pct:.0f}% of bankroll."
    return result


# ------------------------------------------------------------------ the maker desk: a resting bid on Kalshi, planned beside the taker price
def maker_plan(ov: OutcomeView, settings: Settings, reference_status: str, p_tie: float = 0.0, p_push: float = 0.0,
               now: Optional[datetime] = None, mts: Optional[float] = None) -> Dict[str, Any]:
    """The resting-bid plan for a YES share of this side on Kalshi, for a series with no maker fee (`maker_zero`) and for one
    that charges it (`maker_fee_tier`), at the user's default order size and edge buffer (core.ev.maker_limit_plan).

    Nothing is read from Kalshi: the inputs are Pinnacle's no-vig probability and Kalshi's published fee schedule, so this
    works in commercial licence mode with no Kalshi quote at all. It is "unknown" with a reason, never a number, when the
    reference is missing, not Pinnacle's or not fresh, or when the line can tie or push and no tie rule is declared.

    When Pinnacle is missing or not fresh, a gated consensus of at least three fresh low-hold books (markets.consensus) may
    stand in. It is labelled `sharp_consensus`, never Pinnacle, and the required edge is one point wider."""
    from dataclasses import asdict
    contracts = float(getattr(settings, "maker_default_contracts", 0) or 100.0)
    min_ev = float(getattr(settings, "maker_min_ev_pct", 1.5)) / 100.0
    tie_rule = next((q.tie_rule for q in ov.quotes if q.book == "kalshi" and q.tie_rule in TIE_PAYOUT and q.tie_rule != "na"), None)
    out: Dict[str, Any] = {"status": "unknown", "reason": None, "venue": "kalshi", "contracts": contracts, "min_ev": min_ev, "fair_prob": ov.fair,
                           "fair_source": ov.fair_source, "tie_rule": tie_rule, "p_tie": p_tie, "p_push": p_push, "maker_zero": None, "maker_fee_tier": None,
                           "reference_kind": "pinnacle", "reference_books": None}
    if now is not None and (ov.fair_source != "pinnacle" or reference_status != "fresh"):
        states = [(a, o, freshness(a, now, settings, mts), freshness(o, now, settings, mts)) for a, o in ov.ref_books
                  if book_class(a.book) != "sharp" and "indicative" not in (a.verification, o.verification)]
        cons = devigged_consensus_reference([{"book": a.book, "d_side": a.decimal, "d_other": o.decimal, "clock_error": fa.get("clock_error") or fo.get("clock_error"),
                                              "status": "fresh" if fa["status"] == fo["status"] == "fresh" else "stale"} for a, o, fa, fo in states])
        if cons is not None:
            ov = OutcomeView(ov.name, ov.point, fair=cons["p_fair"], fair_source="pinnacle", quotes=ov.quotes)     # priced below as the reference, labelled as a consensus
            reference_status, min_ev = "fresh", min_ev + cons["extra_sigma_buffer"]
            out.update({"fair_prob": cons["p_fair"], "fair_source": "consensus", "min_ev": min_ev, "reference_kind": cons["reference_kind"], "reference_books": cons["n_books"]})
    if ov.fair is None or not 0.0 < float(ov.fair) < 1.0:
        out["reason"] = "missing_inputs"
    elif ov.fair_source != "pinnacle":
        out["reason"] = "no_pinnacle_reference"
    elif reference_status != "fresh":
        out["reason"] = {"stale": "reference_stale", "expired": "reference_expired"}.get(reference_status, "reference_clock_unknown")
    elif (p_tie > 0 or p_push > 0) and tie_rule is None:
        out["reason"] = "settlement_unknown"
    else:
        for key, mult in (("maker_zero", 0.0), ("maker_fee_tier", 1.0)):
            out[key] = asdict(ev_mod.maker_limit_plan(float(ov.fair), contracts, min_ev, mult, taker_rate=settings.kalshi_fee_rate,
                                                      tie_rule=tie_rule, p_tie=p_tie, p_push=p_push))
        out["status"] = "ok"
    return out


def apply_inventory(plan: Dict[str, Any], exposure: float, cap: float, settings: Settings) -> None:
    """Lean an `ok` maker plan against the money already at risk on its game: the skewed resting bid (never above the plain
    target), the resting ask that would work a held share flat, and how full the game's cap is. Changes `plan` in place.
    The stake and its caps are untouched. An unknown stays unknown: no lean is applied to a plan that has no bid."""
    lean = ev_mod.inventory_lean_pts(float(exposure or 0.0), float(cap or 0.0))
    if plan.get("status") != "ok" or lean is None:
        return
    pts, reducing = lean
    p, void = float(plan["fair_prob"]), float(plan.get("p_tie") or 0.0) + float(plan.get("p_push") or 0.0)
    plan.update({"inventory_utilization": round(exposure / cap, 4), "reducing_risk": reducing, "inventory_lean_pts": pts, "game_exposure": round(exposure, 2), "game_cap": round(cap, 2)})
    for key, mult in (("maker_zero", 0.0), ("maker_fee_tier", 1.0)):
        x = plan.get(key) or {}
        target = x.get("target_maker_bid_cents")
        skewed = target
        if target is not None and pts > 0 and p - pts > 0:
            leaned = ev_mod.maker_limit_plan(p - pts, float(plan["contracts"]), float(plan["min_ev"]), mult, taker_rate=settings.kalshi_fee_rate,
                                             tie_rule=plan.get("tie_rule"), p_tie=float(plan.get("p_tie") or 0.0), p_push=float(plan.get("p_push") or 0.0)).target_maker_bid_cents
            skewed = None if leaned is None else min(target, leaned)
        x["skewed_maker_bid_cents"] = skewed
        # ponytail: the unwind ask is only worked out for a line that cannot tie or push; add the tie cash flow if such lines need it
        x["unwind_maker_ask_cents"] = ev_mod.unwind_maker_ask_cents(p, pts, reducing, float(plan["contracts"]), mult) if void <= 0 else None


def ov_market(ov: OutcomeView) -> str:
    """The market an outcome view belongs to (totals name their sides Over/Under; spreads carry a line; else h2h)."""
    n = (ov.name or "").lower()
    if n in ("over", "under"):
        return "totals"
    return "spreads" if ov.point is not None else "h2h"


# ------------------------------------------------------------------ one reconciled quote at the FINAL size
def quote_at_size(v: VenuePrice, budget: float, settings: Settings, fair: float, p_tie: float = 0.0, p_push: float = 0.0) -> Dict[str, Any]:
    """The order that `budget` actually buys at this venue, solved so that quantity x price + fee <= budget:
    quantity, average price over the book, the venue fee at THAT quantity (nonlinear, rounded the venue's way), the total debit,
    the net EV and edge at the all-in cost per share, the shortfall when the book is thinner than the budget, and whether the
    quantity meets the venue minimum. Sportsbook prices have no size, no fee and a debit equal to the stake.
    Nothing here reads the bankroll: the budget IS the approved stake after exposure limits."""
    budget = max(0.0, float(budget))
    if v.raw_price is None:
        ev = ev_mod.expected_value(fair, v.decimal).ev_per_unit * (1.0 - p_push) if v.decimal > 1.0 and 0 < fair < 1 else None
        return {"venue": v.venue, "kind": "sportsbook", "quantity": round(budget, 2), "avg_price": None, "fee": 0.0, "fee_known": True, "total_debit": round(budget, 2), "budget": round(budget, 2),
                "fits_budget": True, "partial": False, "available": None, "ev": ev, "edge": (fair - 1.0 / v.decimal) if v.decimal > 1 else None, "decimal": v.decimal, "min_qty_ok": True}
    asks = [(float(a[0]), float(a[1])) for a in (v.depth or []) if len(a) >= 2 and float(a[1]) > 0] or ([(float(v.raw_price), float(v.size))] if v.size else [(float(v.raw_price), float("inf"))])
    asks.sort(key=lambda a: a[0])
    available = sum(q for _p, q in asks)
    tie_pay = TIE_PAYOUT.get(v.tie_rule or "loss")
    p_void = min(1.0, p_tie + p_push)
    # the largest whole quantity whose all-in debit fits: walk down from the depth-limited upper bound
    upper = min(available, budget / max(1e-9, asks[0][0]))
    qty = float(int(upper + 1e-9))                       # 1.2 / 0.2 is 5.999... in floating point: that is 6 contracts, and the debit check below still holds
    fee = None
    while qty >= 1.0:
        fl = fill_cost(asks, qty)
        avg = fl.avg_price if fl else asks[0][0]
        fee = contract_fee(v.venue, avg, settings, qty, v.fee_rate)
        debit = qty * avg + (fee or 0.0)
        if debit <= budget + 1e-9 and fee is not None:
            break
        if fee is None:
            break
        qty -= 1.0
    if qty < 1.0 or fee is None:
        return {"venue": v.venue, "kind": "contract", "quantity": 0.0, "avg_price": asks[0][0], "fee": fee, "fee_known": fee is not None, "total_debit": 0.0, "budget": round(budget, 2), "fits_budget": True,
                "partial": True, "available": available, "ev": None, "edge": None, "decimal": None, "min_qty_ok": False, "note": "fee unknown" if fee is None else "the budget does not buy one contract"}
    fl = fill_cost(asks, qty)
    avg = fl.avg_price if fl else asks[0][0]
    debit = qty * avg + fee
    cost = debit / qty                                   # all-in cost per share at THIS size
    tie_pay_eff = cost if tie_pay is None else tie_pay
    p_win = fair * (1.0 - p_void)
    ev = ev_mod.contract_cashflow_ev(p_win, cost, p_void, tie_pay_eff)
    min_qty = float(getattr(settings, f"{v.venue}_min_qty", 0) or 0)
    return {"venue": v.venue, "kind": "contract", "quantity": qty, "avg_price": round(avg, 4), "fee": round(fee, 4), "fee_known": True, "total_debit": round(debit, 2), "budget": round(budget, 2),
            "fits_budget": debit <= budget + 1e-9, "partial": available + 1e-9 < budget / avg, "available": available, "ev": round(ev, 6), "edge": round(fair - cost, 6), "decimal": round(1.0 / cost, 6),
            "cost_per_share": round(cost, 6), "levels": [list(x) for x in (fl.levels_used if fl else [])], "min_qty_ok": qty >= min_qty}
