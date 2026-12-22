"""
The Opportunities board: qualified prices and a clearly separate watch list.

Every side with evidence becomes a *decision snapshot*: the exact selection, the quote it was priced
at (venue, price, line, clocks, verification), the reference probability, the net EV at the intended
size, the approved stake and an ELIGIBILITY state with machine-readable reason codes:

  eligible       positive net EV at a fresh, verified price at a venue you can use; stake > 0
  watch_price    the evidence is there but the price is not (EV <= 0, no usable quote, too little depth)
  watch_data     inputs missing or too little price history to judge
  stale          the offer or the reference is past its freshness limit: no stake until re-verified
  unverified     no clock, an indicative venue price, an unknown fee, or a contract that does not match
  expired        the quote is far past the limit, or the game started
  suspended      the market is suspended
  research_only  synthetic (demo) data: never a real recommendation

Tiers are EVIDENCE grades, not permission to bet:
  A  eligible with EV >= TIER_A_MIN_EV and strong confluence
  B  eligible with a smaller positive EV (or an elite Pinnacle move at a positive-EV price)
  C  watch list (decent evidence, price not there)

There is no negative-EV acceptance and no "minimum picks" filler: an empty board is an honest product
state. Kelly stake 0 stays 0. The stored decision never changes; `project_status()` overlays what the
same snapshot looks like NOW (ages, kickoff) whenever it is read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..config import Settings
from ..markets import book_class, bridge
from ..markets.contracts import TIE_PAYOUT, sportsbook_contract, tie_probability
from ..markets.view import MarketView, age_status, clock_error, freshness_limits
from ..models import Event, Pick, Signal, parse_iso, utcnow
from ..signals import signal_label
from ..signals.scoring import Confluence
from ..sports.base import ModelOutput, SportSpec
from . import explain as explain_mod

POLICY_VERSION = "decision-policy/6"     # /6 (22 December 2026): no stake against a fallback reference or an exchange with an unread fee, a venue tie graded by the contract's rule. /5 (21 December 2026): the settlement verdict holds through the re-quote, unread exposure sizes nothing, a stake fits its final venue. /4 (19 December 2026): settlement basis, US venue scope, group tripwire
EXPIRE_CODES = {"quote_expired", "reference_expired", "event_started"}
STALE_CODES = {"quote_stale", "reference_stale", "source_failed"}
UNVERIFIED_CODES = {"quote_clock_unknown", "quote_clock_error","quote_unverified", "reference_clock_unknown", "fee_unknown", "contract_mismatch", "settlement_unknown", "settlement_basis", "settlement_suspect", "exposure_unknown", "no_pinnacle_reference"}
PRICE_CODES = {"nonpositive_net_ev", "no_price", "no_price_at_my_books", "insufficient_depth", "below_minimum", "exposure_limit"}


@dataclass
class Board:
    picks: List[Pick]
    tier_counts: Dict[str, int] = field(default_factory=dict)
    note: str = ""
    eligibility_counts: Dict[str, int] = field(default_factory=dict)
    policy_version: str = POLICY_VERSION
    portfolio: Dict[str, Any] = field(default_factory=dict)

    @property
    def eligible(self) -> List[Pick]:
        return [p for p in self.picks if p.eligibility == "eligible"]

    @property
    def watch(self) -> List[Pick]:
        return [p for p in self.picks if p.eligibility != "eligible"]

    def to_dict(self) -> Dict[str, Any]:
        return {"picks": [p.to_dict() for p in self.picks], "tier_counts": self.tier_counts, "note": self.note,
                "eligibility_counts": self.eligibility_counts, "policy_version": self.policy_version,
                "n_eligible": len(self.eligible), "n_watch": len(self.watch), "portfolio": self.portfolio}


def eligibility_from(reasons: List[str], started: bool, has_price: bool, stake: float, ev: float) -> str:
    rs = set(reasons)
    if started or rs & EXPIRE_CODES:
        return "expired"
    if "market_suspended" in rs:
        return "suspended"
    if rs & STALE_CODES:
        return "stale"
    if rs & UNVERIFIED_CODES:
        return "unverified"
    if "missing_inputs" in rs:
        return "watch_data"
    if not has_price or stake <= 0 or ev <= 0 or rs & PRICE_CODES:
        return "watch_price"
    return "eligible"


def build_picks(event: Event, spec: SportSpec, views: Dict[str, MarketView], confs: List[Confluence], signals: List[Signal],
                settings: Settings, model_out: Optional[ModelOutput] = None, now: Optional[datetime] = None, environment: str = "live") -> List[Pick]:
    now = now or utcnow()
    picks: List[Pick] = []
    for c in confs:
        mv = views.get(c.market)
        if not mv or c.side not in mv.outcomes:
            continue
        ov = mv.outcomes[c.side]
        if ov.fair is None:
            continue
        if c.point is not None and ov.point is not None and abs(float(c.point) - float(ov.point)) > 1e-9:
            continue                                      # evidence about another line is not evidence about this contract
        three_way = spec.three_way and c.market == "h2h"
        pricing = bridge.best_for(ov, settings, now, event.commence, event.sport, three_way)
        best = pricing["best"]
        side_sigs = [s for s in signals if s.market == c.market and s.side == c.side and (s.point is None or ov.point is None or abs(float(s.point) - float(ov.point)) < 1e-9)]
        psr = max([s.score for s in side_sigs if s.family == "pinnacle"], default=0.0)
        ev, reasons, stake, elig = _decide(pricing, event.commence <= now, environment)
        tier = _tier(c.score, psr, ev, elig, settings)
        if tier is None:
            continue
        conflicts = []
        for s in signals:
            if s.market == c.market and s.side != c.side and s.side != "*" and s.score >= 45:
                conflicts.append(f"{signal_label(s.family, s.type)} favours {s.side} ({s.score:.0f})")
        # the model probability is stored on the SAME basis as the reference and the calibration scorer: P(win | decided).
        # For a spread or total the unconditional P(win) is lower than that by exactly the push mass; win=.50/loss=.40/push=.10 -> 55.56%.
        model_prob = decided_prob(model_out, c.market, c.side, event.home, event.away)
        contract = sportsbook_contract(event, c.market, c.side, ov.point, three_way).to_dict()
        contract["tie_probability"] = tie_probability(event.sport, c.market, three_way)
        contract["push_probability"] = pricing.get("push_probability", 0.0)
        contract["settlement"] = pricing.get("settlement") or {"status": "sportsbook"}
        if best is not None and best.raw_price is not None:
            contract["venue_contract"] = {"venue": best.venue, "contract_id": best.contract, "tie_rule": best.tie_rule,
                                          "tie_payout": TIE_PAYOUT.get(best.tie_rule or "loss"), "rules_verified": bool(best.tie_rule) and (contract["tie_probability"] + contract["push_probability"] == 0 or best.tie_rule is not None),
                                          "comparable": "settlement_unknown" not in reasons}
        p = Pick(
            event=event, market=c.market, side=c.side, point=ov.point, fair_prob=ov.fair, fair_source=ov.fair_source,
            best_venue=best, ev=ev if best is not None else 0.0, edge=(pricing["edge"] or 0.0), kelly_pct=pricing["kelly_pct"] if elig in ("eligible", "research_only") else 0.0, stake=stake,
            tier=tier, confluence=c.score, psr=psr, families=c.families_for, signals=side_sigs, explanation=[],
            all_venues=pricing["all"], model_prob=model_prob, model_status=(model_out.status if model_out is not None else "missing"), conflicts=conflicts,
            best_anywhere=pricing.get("best_anywhere"), ev_anywhere=pricing.get("ev_anywhere"), price_note=pricing.get("price_note") or "",
            eligibility=elig, reason_codes=sorted(set(reasons)), min_price_decimal=pricing.get("min_price_decimal"), policy_version=POLICY_VERSION,
            freshness=pricing.get("freshness") or {}, contract=contract,
            portfolio={"full_kelly": pricing.get("full_kelly", 0.0), "unconstrained_stake": stake, "approved_stake": stake, "quantity": pricing.get("quantity"), "binding": None},
            maker_plan=pricing.get("maker_plan") or {}, settlement_warnings=pricing.get("settlement_warnings") or [],
            model_prob_basis="P(win | decided)",
        )
        p.explanation = explain_mod.explain(p)
        if pricing.get("stake_note"):
            p.explanation.insert(-1, "Note: " + pricing["stake_note"])
        if pricing.get("price_note"):
            p.explanation.insert(-1, "Price: " + pricing["price_note"])
        picks.append(p)
    return picks


def _decide(pricing: Dict[str, Any], started: bool, environment: str) -> tuple:
    """From one priced side to its state: (net EV, reason codes, stake, eligibility). The scan and the read-time scope
    projection both go through here, so a contract is judged by one rule whichever venue set priced it."""
    best = pricing["best"]
    ev = pricing["ev"] if pricing["ev"] is not None else 0.0
    reasons: List[str] = list(pricing["reasons"])
    if started:
        reasons.append("event_started")
    if environment != "live":
        reasons.append("synthetic_data")
    stake = pricing["stake"] if best is not None else 0.0
    elig = eligibility_from(reasons, started, best is not None, stake, ev)
    if best is not None and elig == "watch_price" and ev <= 0 and "nonpositive_net_ev" not in reasons:
        reasons.append("nonpositive_net_ev")
    if elig != "eligible":
        stake = 0.0                                   # a non-actionable state never carries a suggested stake
    if environment != "live" and elig == "eligible":
        elig = "research_only"
    return ev, reasons, stake, elig


def decided_prob(model_out, market: str, side: str, home: str, away: str) -> Optional[float]:
    """The model's P(win | decided) for one exact side: its win leg over win + loss, None when the model has no leg for it."""
    if model_out is None:
        return None
    tri = model_out.side_triple(market, side, home, away)
    if tri is None or tri.win is None:
        return None
    dec = float(tri.win) + float(tri.loss or 0.0)
    return (float(tri.win) / dec) if dec > 0 else None


def _tier(conf: float, psr: float, ev: float, elig: str, s: Settings) -> Optional[str]:
    playable = elig in ("eligible", "research_only")
    if playable and conf >= s.tier_a_confluence and ev >= s.tier_a_min_ev:
        return "A"
    if playable and (conf >= s.tier_b_confluence or psr >= s.tier_b_min_psr) and ev > 0:
        return "B"
    if conf >= 40 or psr >= 50:
        return "C"
    return None


def assemble(picks: List[Pick], settings: Settings, open_exposure: Optional[Dict[str, Any]] = None) -> Board:
    from . import portfolio as portfolio_mod
    order = {"A": 0, "B": 1, "C": 2}
    # one pick per exact selection (event, market, side, signed line): different lines are different contracts
    best: Dict[str, Pick] = {}
    for p in picks:
        k = f"{p.event.id}|{p.market}|{p.side}|{p.point if p.point is not None else ''}"
        if k not in best or (order[p.tier], -p.confluence) < (order[best[k].tier], -best[k].confluence):
            best[k] = p
    # one side per market line: the better side wins. The line is identified by its HOME-signed value, so Home -3.5 and
    # Away +3.5 are one market (mirror sides) while Home +3.5 is a different one (never merged by |point|).
    groups: Dict[str, Pick] = {}
    for p in best.values():
        if p.point is None:
            line = ""
        elif p.market == "spreads":
            line = f"{(p.point if p.side == p.event.home else -p.point):+g}"
        else:
            line = f"{p.point:g}"
        g = f"{p.event.id}|{p.market}|{line}"
        if g not in groups or (order[p.tier], -p.confluence) < (order[groups[g].tier], -groups[g].confluence):
            groups[g] = p
    ps = sorted(groups.values(), key=lambda p: (0 if p.eligibility in ("eligible", "research_only") else 1, order[p.tier], -p.ev, -p.confluence))
    summary = portfolio_mod.allocate(ps, settings, open_exposure or {})
    playable = [p for p in ps if p.eligibility in ("eligible", "research_only")]
    watch = [p for p in ps if p.eligibility not in ("eligible", "research_only")]
    chosen = playable[: settings.board_max_picks] + watch[: max(0, settings.board_max_picks)]
    note = ""
    if not playable:
        note = "No contract passes the price test right now. The watch list shows where the evidence is; prices move, so re-scan closer to game time."
    counts = {t: sum(1 for p in chosen if p.tier == t) for t in ("A", "B", "C")}
    ecounts: Dict[str, int] = {}
    for p in chosen:
        ecounts[p.eligibility] = ecounts.get(p.eligibility, 0) + 1
    return Board(chosen, counts, note, ecounts, POLICY_VERSION, summary)


def offer_now(v: Dict[str, Any], settings: Settings, now: datetime, mts: Optional[float]) -> tuple:
    """One stored quote (a pick's venue or a game's book quote) as it stands at `now`: (offer, reason codes). Status and
    both ages are measured at the evaluation time, never copied from the scan, so a price from two days ago cannot read
    "just now". `v` carries venue (or book), verification, source_ts and captured_ts."""
    reasons: List[str] = []
    stale, expire = freshness_limits(settings, book_class(v.get("venue") or v.get("book") or ""), v.get("verification") or "feed", mts)
    src = parse_iso(v["source_ts"]) if v.get("source_ts") else None
    cap = parse_iso(v["captured_ts"]) if v.get("captured_ts") else None
    ages = [(now - t).total_seconds() / 60.0 for t in (src, cap) if t]
    cerr = clock_error(src, cap, now)
    if cerr:
        st = "unknown"                 # a book or capture clock after the evaluation time is a data error, never fresh
        reasons.append("quote_clock_error")
    elif (v.get("verification") or "feed") in ("indicative", "cached"):
        st = "unverified"
        reasons.append("quote_unverified")
    elif src is None and (v.get("verification") or "feed") != "book_read":
        st = "unknown"
        reasons.append("quote_clock_unknown")
    else:
        st = age_status(max(ages) if ages else None, stale, expire, True)
        if st == "stale":
            reasons.append("quote_stale")
        elif st == "expired":
            reasons.append("quote_expired")
        elif st == "unknown":
            reasons.append("quote_clock_unknown")
    if not v.get("fee_known", True):
        reasons.append("fee_unknown")
    age = lambda t: ((round((now - t).total_seconds() / 60.0, 1) if cerr else round(max(0.0, (now - t).total_seconds() / 60.0), 1)) if t else None)
    return {"status": st, "clock_error": cerr or None, "price_age_min": age(src), "verified_age_min": age(cap),
            "stale_after_min": round(stale, 1), "expire_after_min": round(expire, 1)}, reasons


def venue_now(v: Optional[Dict[str, Any]], settings: Settings, now: datetime, mts: Optional[float]) -> Optional[Dict[str, Any]]:
    """A copy of a stored venue quote with its status and ages re-read at `now` (the scan's own status is kept as scan_status)."""
    if not v:
        return v
    o, _ = offer_now(v, settings, now, mts)
    key = "quote_status" if "quote_status" in v else "status"
    st = "suspended" if v.get(key) == "suspended" else o["status"]      # a suspension is the venue's state, not an age
    if st == "fresh" and mts is not None and mts <= 0:
        st = "expired"                                                  # at kickoff nothing pregame is current, however recent the capture
    out = {**v, key: st, "scan_status": v.get(key), "price_age_min": o["price_age_min"], "verified_age_min": o["verified_age_min"]}
    if "age_min" in v:
        out["age_min"] = o["price_age_min"] if o["price_age_min"] is not None else o["verified_age_min"]
    return out


def model_sides(e: Dict[str, Any]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """The model's estimate for every quoted side of a stored game, from that scan's own model record and on the ONE basis
    the no-vig reference uses: P(win | decided), with the push leg beside it. The Research table reads this, the board's
    model_prob and the model signal are built from the same legs, so one scan cannot show two different model numbers."""
    m = e.get("model")
    if not m:
        return {}
    from ..core.prob import Triple
    tri = lambda t: Triple(t["p_win"], t["p_loss"], t["p_push"]) if t else None
    mo = ModelOutput(home_prob=m.get("home_prob"), away_prob=m.get("away_prob"), draw_prob=m.get("draw_prob") or 0.0,
                     over_triple=tri(m.get("total_triple")), cover_triple=tri(m.get("spread_triple")))
    home, away = e["event"]["home"], e["event"]["away"]
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for market, mv in (e.get("markets") or {}).items():
        for side in mv.get("sides") or {}:
            prob = decided_prob(mo, market, side, home, away)
            t = mo.side_triple(market, side, home, away)
            if prob is None or t is None:
                continue
            out.setdefault(market, {})[side] = {"prob": prob, "p_win": t.win, "p_loss": t.loss, "p_push": t.push, "basis": "P(win | decided)"}
    return out


def project_event(e: Dict[str, Any], settings: Settings, now: Optional[datetime] = None) -> Dict[str, Any]:
    """What a stored game looks like NOW, for Research: whether it has started, every book quote's status and age at the
    evaluation time, and the model's sides on the reference's basis. The scan record is untouched. A fixture sample is read
    at its own fixed as_of (reproducible, labelled "sample"); every other game at the wall clock."""
    fixed = e.get("as_of") if e.get("data_label") == "fixture" else None
    now = now or (parse_iso(fixed) if fixed else utcnow())
    commence = parse_iso(e["event"]["commence"]) if e["event"].get("commence") else None
    mts = (commence - now).total_seconds() / 60.0 if commence else None
    markets: Dict[str, Any] = {}
    pins: List[Dict[str, Any]] = []
    for m, mv in (e.get("markets") or {}).items():
        sides = {}
        for name, s in (mv.get("sides") or {}).items():
            s2 = {**s, "pinnacle": venue_now(s.get("pinnacle"), settings, now, mts), "best": venue_now(s.get("best"), settings, now, mts)}
            for k in ("quotes", "better_numbers"):
                if s.get(k):
                    s2[k] = [venue_now(q, settings, now, mts) for q in s[k]]
            if s2["pinnacle"]:
                pins.append(s2["pinnacle"])
            sides[name] = s2
        markets[m] = {**mv, "sides": sides}
    fresh = dict(e.get("freshness") or {})
    aged = [q for q in pins if q.get("age_min") is not None]
    if aged:
        oldest = max(aged, key=lambda q: q["age_min"])
        fresh["pinnacle_age_min"], fresh["pinnacle_status"] = oldest["age_min"], oldest["status"]
    return {"markets": markets, "freshness": fresh, "model_sides": model_sides(e),
            "current": {"as_of": now.isoformat(), "clock": "sample" if fixed else "now", "minutes_to_start": (round(mts, 1) if mts is not None else None), "started": mts is not None and mts <= 0}}


# ---------------------------------------------------------------- read-time status projection
def project_status(d: Dict[str, Any], settings: Settings, now: Optional[datetime] = None) -> Dict[str, Any]:
    """What a stored decision looks like NOW: the snapshot is untouched; ages and kickoff are re-evaluated on read.
    `d` is a Pick.to_dict() payload."""
    now = now or utcnow()
    reasons: List[str] = []
    commence = parse_iso(d["commence"]) if d.get("commence") else (parse_iso(d["event"]["commence"]) if d.get("event", {}).get("commence") else None)
    mts = (commence - now).total_seconds() / 60.0 if commence else None
    started = mts is not None and mts <= 0
    if started:
        reasons.append("event_started")
    out: Dict[str, Any] = {"as_of": now.isoformat(), "minutes_to_start": (round(mts, 1) if mts is not None else None)}
    v = d.get("best_venue")
    if v:
        out["offer"], offer_reasons = offer_now(v, settings, now, mts)
        reasons += offer_reasons
        if str(v.get("venue") or "").lower() in (getattr(settings, "limited_books", None) or []):
            reasons.append("no_price_at_my_books")          # marked as limited since the scan: the stake comes off at once
    ref = ((d.get("freshness") or {}).get("reference")) or {}
    if ref:
        cls = "sharp" if d.get("fair_source") == "pinnacle" else "soft"
        stale, expire = freshness_limits(settings, cls, "feed", mts)
        base_age = ref.get("age_min")
        scan_at = parse_iso(d["scan_at"]) if d.get("scan_at") else None
        age = (base_age + (now - scan_at).total_seconds() / 60.0) if (base_age is not None and scan_at) else base_age
        rst = age_status(age, stale, expire, base_age is not None) if ref.get("status") != "missing" else "missing"
        if rst == "stale":
            reasons.append("reference_stale")
        elif rst == "expired":
            reasons.append("reference_expired")
        elif rst == "unknown":
            reasons.append("reference_clock_unknown")
        out["reference"] = {"status": rst, "age_min": (round(age, 1) if age is not None else None), "stale_after_min": round(stale, 1), "expire_after_min": round(expire, 1)}
    for code in d.get("reason_codes") or []:
        if code in PRICE_CODES or code in ("missing_inputs", "market_suspended", "settlement_unknown", "contract_mismatch", "settlement_basis", "settlement_suspect", "exposure_unknown", "no_pinnacle_reference"):
            reasons.append(code)                          # the last two are facts about the contract: time does not settle them
    elig = eligibility_from(reasons, started, bool(v), float(d.get("stake") or 0), float(d.get("ev") or 0))
    if elig == "eligible" and d.get("eligibility") == "research_only":
        elig = "research_only"
    out["eligibility"], out["reasons"] = elig, sorted(set(reasons))
    out["actionable"] = elig == "eligible"
    out["changed"] = elig != d.get("eligibility")
    return out


# ---------------------------------------------------------------- read-time venue scope
# The scan stores each contract with every venue's price and seals a stake only in the reader's own scope. Which venues count toward the plan is the reader's choice and can
# change after the scan, so the board is re-read for that choice from the stored prices: the best venue in scope, the stake
# at that price, the plan under the caps. Nothing is fetched and nothing stored is changed: the sealed decision is the scan's.
PROJECTED = ("best_venue", "ev", "edge", "kelly_pct", "stake", "tier", "eligibility", "reason_codes", "reasons", "price_note", "portfolio", "contract", "explanation")


def resolve_scope(scope: Optional[str], my_books: List[str]) -> str:
    from ..markets import SCOPES
    if scope in (None, "", "auto"):
        return "my_books" if my_books else "us_all"      # with no list of your own, the US venues: the cap is not spent on a book you cannot use
    if scope not in SCOPES:
        raise ValueError(f"unknown venue scope: {scope!r} (one of {', '.join(SCOPES)})")
    return str(scope)


def _stored_pick(d: Dict[str, Any], settings: Settings, now: datetime) -> Pick:
    """A stored contract priced again from its own stored quotes, for the venues `settings` allows."""
    from .. import sports
    from ..markets.view import OutcomeView
    from ..models import Quote
    e = d["event"]
    commence = parse_iso(e["commence"]) if e.get("commence") else parse_iso(d["commence"])
    event = Event(e["id"], e["sport"], e.get("league") or "", e["home"], e["away"], commence, e.get("environment") or "live")
    quotes = []
    for v in d.get("all_venues") or []:
        raw = v.get("raw_price")
        quotes.append(Quote(v["venue"], d["market"], d["side"], (1.0 / raw) if raw else float(v["decimal"]), v.get("point"),
                            parse_iso(v["source_ts"]) if v.get("source_ts") else None, parse_iso(v["captured_ts"]) if v.get("captured_ts") else None,
                            "suspended" if (v.get("scan_status") or v.get("quote_status")) == "suspended" else "open", v.get("verification") or "feed",
                            v.get("size"), v.get("contract"), v.get("tie_rule"), v.get("fee_rate"), v.get("depth")))
    ref = (d.get("freshness") or {}).get("reference") or {}
    age = ref.get("age_min")
    scan_at = parse_iso(d["scan_at"]) if d.get("scan_at") else now       # the reference is as old as the scan found it, plus the time since
    ov = OutcomeView(d["side"], d.get("point"), fair=d["fair_prob"], fair_source=d.get("fair_source") or "none", quotes=quotes,
                     ref_ts=(scan_at - timedelta(minutes=float(age))) if age is not None else None, ref_clock_known=age is not None)
    try:
        three_way = bool(sports.get(event.sport).three_way) and d["market"] == "h2h"
    except Exception:
        three_way = False
    pricing = bridge.best_for(ov, settings, now, commence, event.sport, three_way)
    best = pricing["best"]
    ev, reasons, stake, elig = _decide(pricing, commence <= now, event.environment)
    contract = dict(d.get("contract") or {})
    contract["push_probability"] = pricing.get("push_probability", contract.get("push_probability", 0.0))
    contract["settlement"] = pricing.get("settlement") or {"status": "sportsbook"}
    if best is not None and best.raw_price is not None:
        contract["venue_contract"] = {"venue": best.venue, "contract_id": best.contract, "tie_rule": best.tie_rule, "tie_payout": TIE_PAYOUT.get(best.tie_rule or "loss"),
                                      "rules_verified": bool(best.tie_rule), "comparable": "settlement_unknown" not in reasons}
    else:
        contract.pop("venue_contract", None)
    notes = [x for x in (d.get("explanation") or []) if not str(x).startswith(("Note: ", "Price: "))]      # the scan's own stake and price notes belong to its venue
    for label, key in (("Note: ", "stake_note"), ("Price: ", "price_note")):
        if pricing.get(key):
            notes.insert(max(0, len(notes) - 1), label + pricing[key])
    return Pick(event=event, market=d["market"], side=d["side"], point=d.get("point"), fair_prob=d["fair_prob"], fair_source=d.get("fair_source") or "none",
                best_venue=best, ev=ev if best is not None else 0.0, edge=(pricing["edge"] or 0.0), kelly_pct=pricing["kelly_pct"] if elig in ("eligible", "research_only") else 0.0,
                stake=stake, tier=_tier(float(d.get("confluence") or 0.0), float(d.get("psr") or 0.0), ev, elig, settings) or "C", confluence=float(d.get("confluence") or 0.0),
                psr=float(d.get("psr") or 0.0), families=list(d.get("families") or []), signals=[], explanation=notes, all_venues=pricing["all"],
                best_anywhere=pricing.get("best_anywhere"), price_note=pricing.get("price_note") or "", eligibility=elig, reason_codes=sorted(set(reasons)),
                min_price_decimal=d.get("min_price_decimal"), decision_id=d.get("decision_id"), freshness=pricing.get("freshness") or {}, contract=contract,
                portfolio={"full_kelly": pricing.get("full_kelly", 0.0), "unconstrained_stake": stake, "approved_stake": stake, "quantity": pricing.get("quantity"), "binding": None})


def project_board_scope(board_dict: Dict[str, Any], settings_now: Settings, store: Any, now: datetime, scope: Optional[str] = "auto") -> Dict[str, Any]:
    """The stored board as it reads for one venue scope: each contract's best venue among the venues in scope, its stake at
    that price, and the plan those stakes make under the risk caps. A new dict; `board_dict` and the database are not
    touched and no request is made. The scan itself seals a stake only at a venue in the reader's list, or with no list at a
    US venue; "all" re-reads the same stored prices with every venue in play.""" 
    import copy
    from ..markets import SCOPE_LABELS, SCOPES, books_for_scope
    from . import portfolio as portfolio_mod
    mine = [str(b).lower() for b in (getattr(settings_now, "my_books", None) or [])]
    eff = resolve_scope(scope, mine)
    out = dict(board_dict)
    out["scope"] = eff
    out["available_scopes"] = [{"key": k, "label": SCOPE_LABELS[k]} for k in SCOPES]
    allowed = books_for_scope(eff, mine)
    scoped = copy.copy(settings_now)
    scoped.my_books = sorted(allowed) if allowed is not None else []     # type: ignore[attr-defined]
    scoped.all_venues = allowed is None                  # type: ignore[attr-defined]  "All Global": every venue, as a view of the stored prices
    stored = list(board_dict.get("picks") or [])
    picks = [_stored_pick(d, scoped, now) for d in stored]
    order = {"A": 0, "B": 1, "C": 2}
    ranked = sorted(picks, key=lambda p: (0 if p.eligibility in ("eligible", "research_only") else 1, order[p.tier], -p.ev, -p.confluence))     # the order the scan plans in
    env = picks[0].event.environment if picks else "live"
    open_now = portfolio_mod.open_exposure(store, env) if store is not None else {}
    summary = portfolio_mod.allocate(ranked, scoped, open_now)
    rows = []
    for d, p in zip(stored, picks):
        pd = p.to_dict()
        offer = {k: v for k, v in (pd.get("freshness") or {}).items() if k == "offer"}        # the reference keeps the scan's own age: project_status ages it from there
        rows.append({**d, **{k: pd[k] for k in PROJECTED}, "freshness": {**{k: v for k, v in (d.get("freshness") or {}).items() if k != "offer"}, **offer}})
    for r in rows:                                       # the maker plan keeps the scan's prices; only its lean follows the journal as it is now
        if (r.get("maker_plan") or {}).get("status") == "ok":
            r["maker_plan"] = copy.deepcopy(r["maker_plan"])
            bridge.apply_inventory(r["maker_plan"], float((open_now.get("by_event") or {}).get((r.get("event") or {}).get("id"), 0.0)), summary["caps"]["event"], scoped)
    out["picks"], out["portfolio"] = rows, summary
    return out
