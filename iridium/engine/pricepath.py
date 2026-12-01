"""
Price path: the recorded history behind the Research chart, for ONE exact selection (event, market, side).

build()     Every stored quote of that side from every book (each with the book's clock, Iridium's capture time and the
            time that price was first seen), Pinnacle's no-vig probability per capture, and every model forecast with the
            time it became available. Nothing is interpolated and nothing is back-filled: a value exists only from the
            moment Iridium had it. The chart, its tooltip and its observation table are all computed from this one payload.
load()      build() over the store: quotes from `quotes`, forecasts from `model_forecasts` (written by every scan) plus
            the older `decisions` rows (a forecast was only saved there when the selection made the board).
example()   Labelled fixture cases (made-up books and prices, never live) that run through the same build().

EV is not re-derived here. For each quote the pricing engine (markets.bridge._ev_and_plan, the one the board uses: venue
fees, tie rules, push refund) is evaluated at two probabilities; EV is linear in the probability, so the chart can
re-price that quote against any forecast with `ev = ev_slope * p + ev_icpt`, per 1 unit staked.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .. import sports
from ..core.odds import decimal_to_american
from ..markets import book_class, book_name, bridge
from ..markets import view as mview
from ..markets.contracts import push_probability, tie_probability
from ..models import Event, Quote, Snapshot, iso

BASIS = "P(win | decided)"


def _ev_line(vp, settings, p_tie: float, three_way: bool, p_push: float) -> Optional[Dict[str, float]]:
    """EV per unit as a line in the win probability, from the board's own pricing engine."""
    if not vp.decimal or vp.decimal <= 1.0 or not vp.fee_known:
        return None
    lo, hi = (float(bridge._ev_and_plan(mview.OutcomeView("", None, fair=p), vp, settings, p_tie, three_way, p_push)["ev"]) for p in (0.25, 0.75))
    slope = (hi - lo) / 0.5
    if slope <= 0:
        return None
    icpt = lo - 0.25 * slope
    return {"ev_slope": slope, "ev_icpt": icpt, "break_even": (1.0 / vp.decimal) if vp.raw_price is None else -icpt / slope}


def build(event: Event, history: List[Snapshot], forecasts: List[Dict[str, Any]], settings, market: str, side: str, data_label: str) -> Dict[str, Any]:
    spec = sports.get(event.sport)
    three_way = bool(spec.three_way and market == "h2h")
    p_tie = tie_probability(event.sport, market, three_way)
    quotes: List[Dict[str, Any]] = []
    captures: List[str] = []
    prev: Dict[Any, Dict[str, Any]] = {}          # (book, point) -> that book's observation in the PREVIOUS capture
    for s in history:
        mts = (event.commence - s.ts).total_seconds() / 60.0
        now: Dict[Any, Dict[str, Any]] = {}
        for q in s.quotes:
            if q.market != market or q.outcome != side:
                continue
            vp = bridge.venue_prices(mview.OutcomeView("", None, quotes=[q]), settings, s.ts, event.commence)[0]
            f = mview.freshness(q, s.ts, settings, mts)
            p_push = push_probability(event.sport, market, q.point)
            line = _ev_line(vp, settings, p_tie, three_way, p_push) if q.status == "open" else None
            before = prev.get((q.book, q.point))
            same = before is not None and before["decimal"] == q.decimal and before["status"] == q.status
            o = {"ts": s.ts.isoformat(), "book": q.book, "decimal": q.decimal, "american": decimal_to_american(q.decimal) if q.decimal > 1 else None,
                 "point": q.point, "status": q.status, "quote_status": f["status"], "verification": q.verification,
                 "source_ts": iso(q.source_ts), "first_seen": before["first_seen"] if before is not None and same else s.ts.isoformat(),
                 "stale_after_min": f["stale_after_min"], "clock_error": f["clock_error"],
                 "raw_price": vp.raw_price, "fee": vp.fee, "fee_known": vp.fee_known, "all_in_decimal": vp.decimal, "tie_rule": q.tie_rule,
                 "push_probability": p_push, **(line or {"ev_slope": None, "ev_icpt": None, "break_even": (1.0 / q.decimal if q.decimal > 1 else None)})}
            quotes.append(o)
            now[(q.book, q.point)] = o
        if now:
            captures.append(s.ts.isoformat())
        prev = now
    from .scan import _pinnacle_history
    bench = [{"ts": r["ts"], "fair": r[side], "point": r.get(f"{side}__point"), "decimal": r.get(f"{side}__pin"), "source_ts": r.get(f"{side}__src")}
             for r in _pinnacle_history(history, settings.devig_method, spec.three_way).get(market, []) if r.get(side) is not None]
    last_view = mview.build(history[-1], market, settings.devig_method, three_way) if history else None
    default_line = last_view.outcomes[side].point if last_view and side in last_view.outcomes else None
    books: Dict[str, Dict[str, Any]] = {}
    for o in quotes:
        b = books.setdefault(o["book"], {"book": o["book"], "name": book_name(o["book"]), "class": book_class(o["book"]), "observations": 0})
        b["observations"] += 1
    return {
        "selection": {"event_id": event.id, "sport": event.sport, "home": event.home, "away": event.away, "commence": event.commence.isoformat(),
                      "market": market, "side": side, "period": "Full game", "three_way": three_way},
        "data_label": data_label, "default_line": default_line, "captures": captures, "quotes": quotes, "books": list(books.values()),
        "benchmark": {"label": "Pinnacle No-Vig", "source": "pinnacle", "method": settings.devig_method, "points": bench,
                      "note": "Pinnacle's two-sided price with the vig removed. A market reference, not an Iridium forecast."},
        "forecasts": sorted(forecasts, key=lambda f: (f.get("available_ts") or "", f.get("scan_id") or 0)),
        "settlement": {"tie_probability": p_tie, "push_rule": "A push refunds the stake at a sportsbook; a venue contract settles by its own declared rule.",
                       "fees": "Sportsbook prices carry no fee. Prediction-market prices are all-in for one contract at the venue's taker fee."},
    }


def load(store, settings, event_id: str, market: str, side: str, data_label: str) -> Dict[str, Any]:
    event = store.get_event(event_id)
    if event is None:
        raise KeyError(event_id)
    fc = [{"available_ts": r["created"], "issued_ts": r["created"], "prob": r["prob"], "point": r["point"], "basis": r["basis"] or BASIS, "status": r["status"],
           "confidence": r["confidence"], "version": r["version"], "source": "scan", "scan_id": r["scan_id"]} for r in store.forecasts(event_id, market, side)]
    seen = {f["scan_id"] for f in fc}
    # before forecasts were stored per scan, one was kept only when the selection made the board
    for r in store.query("SELECT created, scan_id, point, model_prob, policy_version FROM decisions WHERE event_id=? AND market=? AND side=? AND environment=? AND model_prob IS NOT NULL ORDER BY id",
                         (event_id, market, side, event.environment)):
        if r["scan_id"] not in seen:
            fc.append({"available_ts": r["created"], "issued_ts": r["created"], "prob": r["model_prob"], "point": r["point"], "basis": BASIS, "status": None,
                       "confidence": None, "version": r["policy_version"], "source": "saved decision", "scan_id": r["scan_id"]})
    return build(event, store.snapshots(event_id), fc, settings, market, side, data_label)


# ---------------------------------------------------------------- labelled fixture cases (never live)
T0 = datetime(2026, 11, 10, 17, 0, tzinfo=timezone.utc)
HOME, AWAY = "Example Home", "Example Away"
EXAMPLES = {
    "fixed51": "Constant 51% Forecast · Quote Moves −110, +100, +105",
    "forecast_only": "Forecast-Only Update · Quote Unchanged",
    "late_quote": "Late-Arriving Quote",
    "suspended": "Suspended Market",
    "line_change": "Exact-Line Change · Over 8.5 To Over 9",
    "novig_only": "No-Vig Benchmark · No Model Forecast",
    "single": "Single Snapshot · Undated Forecast",
}
_AM = lambda a: 1.0 + (a / 100.0 if a > 0 else 100.0 / -a)     # American odds -> exact decimal


def _snap(ev: Event, minute: int, rows: List[tuple]) -> Snapshot:
    """rows: (book, market, outcome, american, point, source_minute or None for two minutes before capture, status)."""
    ts = T0 + timedelta(minutes=minute)
    return Snapshot(ev, ts, [Quote(b, m, o, _AM(a), pt, T0 + timedelta(minutes=(minute - 2 if src is None else src)), ts, st) for b, m, o, a, pt, src, st in rows])


def _fc(minute: Optional[int], prob: float, point: Optional[float] = None) -> Dict[str, Any]:
    t = (T0 + timedelta(minutes=minute)).isoformat() if minute is not None else None
    return {"available_ts": t, "issued_ts": t, "prob": prob, "point": point, "basis": BASIS, "status": "fixture", "confidence": 1.0, "version": "fixture forecast", "source": "fixture", "scan_id": None}


def example(case: str, settings) -> Dict[str, Any]:
    if case not in EXAMPLES:
        raise KeyError(case)
    ev = Event(f"fixture-pricepath-{case}", "mlb", "baseball_mlb", HOME, AWAY, T0 + timedelta(hours=6), environment="demo")
    pin = lambda minute, h=-108, a=-102: [("pinnacle", "h2h", HOME, h, None, None, "open"), ("pinnacle", "h2h", AWAY, a, None, None, "open")]
    book = lambda am, src=None, st="open", away=-110: [("example_book", "h2h", HOME, am, None, src, st), ("example_book", "h2h", AWAY, away, None, src, st)]
    market, side = "h2h", HOME
    if case == "fixed51":
        snaps = [_snap(ev, m, pin(m) + book(am)) for m, am in ((0, -110), (30, 100), (60, 105))]
        fc = [_fc(-5, 0.51)]
    elif case == "forecast_only":      # the quote never changes (its book clock stays at the first update), the forecast does
        snaps = [_snap(ev, m, pin(m) + book(100, src=-2)) for m in (0, 30, 60, 90)]
        fc = [_fc(-5, 0.51), _fc(45, 0.535)]
    elif case == "late_quote":         # +110 was posted at minute 20 by the book's clock but Iridium first saw it at minute 60
        snaps = [_snap(ev, 0, pin(0) + book(-105)), _snap(ev, 30, pin(30) + book(-105, src=-2)), _snap(ev, 60, pin(60) + book(110, src=20))]
        fc = [_fc(-5, 0.51)]
    elif case == "suspended":
        snaps = [_snap(ev, 0, pin(0) + book(-110)), _snap(ev, 30, pin(30) + book(-110, src=-2, st="suspended")), _snap(ev, 60, pin(60) + book(100)), _snap(ev, 90, pin(90) + book(100, src=58))]
        fc = [_fc(-5, 0.51)]
    elif case == "line_change":
        market, side = "totals", "Over"
        tot = lambda pt, o, u: [(b, "totals", "Over", o, pt, None, "open") for b in ("pinnacle", "example_book")] + [(b, "totals", "Under", u, pt, None, "open") for b in ("pinnacle", "example_book")]
        snaps = [_snap(ev, 0, tot(8.5, -110, -110)), _snap(ev, 30, tot(8.5, -115, -105)), _snap(ev, 60, tot(9.0, -105, -115)), _snap(ev, 90, tot(9.0, 100, -120))]
        fc = [_fc(-5, 0.51, 8.5), _fc(61, 0.47, 9.0)]
    elif case == "novig_only":
        snaps = [_snap(ev, m, pin(m, h, a) + book(am)) for m, am, h, a in ((0, -110, -108, -102), (30, -105, -112, 102), (60, 100, -115, 105))]
        fc = []
    else:                              # single
        snaps = [_snap(ev, 0, pin(0) + book(100))]
        fc = [_fc(None, 0.51)]
    out = build(ev, snaps, fc, settings, market, side, "fixture")
    out["example"] = {"case": case, "title": EXAMPLES[case], "book": "example_book", "cases": [{"case": k, "title": v} for k, v in EXAMPLES.items()],
                      "note": "Fixture: made-up books, prices and forecasts for checking the chart. Never live, never a performance claim."}
    return out
