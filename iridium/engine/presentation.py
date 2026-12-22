"""
The investor presentation dataset: deterministic, synthetic, and confined to the `demo` environment of whatever
database it is pointed at. It is built from the demo provider's own seeded world (seed 7), so two machines produce
the same games and prices for the same clock, and it layers on top:
    a settled journal with losses and a drawdown (a fixed W/L pattern over the seeded past games)
    recorded prices that beat the Pinnacle close on most bets, so the Bet CLV panel has qualified rows
    pending bets sized so the per-event exposure cap binds on the current board
    a target-price watch and an eligibility watch on live board selections
Everything it writes carries the flag/note `presentation`, and reset() removes exactly those rows and nothing else;
a user's real journal (environment `live`) is never read or written here.
"""
from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Dict, List, Optional

from ..models import utcnow

VERSION = 1
PATTERN = "WLLLWWLWWLWWLW"          # bet outcomes in order: one three-loss drawdown early, net positive
PENDING_STAKE = 45.0                # with the default 5% event cap on a $1,000 bankroll ($50), a second pick on the same game can only take $5
FLAG = "presentation"


def status(store) -> Dict[str, Any]:
    raw = store.meta_get("presentation:seeded")
    if not raw:
        return {"seeded": False}
    try:
        d = json.loads(raw)
    except json.JSONDecodeError:
        return {"seeded": False}
    d["seeded"] = True
    return d


def reset(store) -> Dict[str, int]:
    """Remove the presentation rows only: journal bets flagged `presentation` in the demo environment, their corrections, and the
    watches noted `presentation`. Demo events and prices stay (they are the demo provider's and regenerate deterministically)."""
    ids = [r[0] for r in store.query("SELECT id FROM journal WHERE environment='demo' AND flags LIKE ?", (f'%"{FLAG}"%',))]
    for i in ids:
        store.execute("DELETE FROM journal_corrections WHERE journal_id=?", (i,))
        store.execute("DELETE FROM journal WHERE id=?", (i,))
    w = store.query("SELECT COUNT(*) FROM watches WHERE environment='demo' AND note=?", (FLAG,))[0][0]
    store.execute("DELETE FROM watches WHERE environment='demo' AND note=?", (FLAG,))
    store.execute("DELETE FROM meta WHERE key LIKE 'presentation:%'")
    return {"journal": len(ids), "watches": int(w)}


def seed(store, settings, journal, state: Optional[Dict[str, Any]] = None, sports: Optional[List[str]] = None) -> Dict[str, Any]:
    from . import scan as scan_mod
    from . import watch as watch_mod
    from .research import qualified_close
    from .. import sports as sports_mod
    from ..signals.ledger import grade_side
    removed = reset(store)
    sp = sports or list(settings.sports)
    prov = scan_mod.make_provider("demo", store, settings)
    if isinstance(prov, scan_mod.DemoProvider) and not store.events(environment="demo"):
        prov.seed_history(sp, per_sport=10)
        from . import backtest as bt
        bt.run(store, settings, hours_before=0.25, environment="demo", run_id="demo")
    now = utcnow()
    # 1. the settled past: one bet per seeded past game, outcome chosen by PATTERN, price set against the Pinnacle close
    past = [e for e in store.events(environment="demo", until=now) if store.get_result(e.id)]
    past.sort(key=lambda e: e.commence)
    settled: List[Dict[str, Any]] = []
    for i, ev in enumerate(past[:len(PATTERN)]):
        hs, as_ = store.get_result(ev.id)
        if hs == as_:
            continue
        want = PATTERN[i]
        winner, loser = (ev.home, ev.away) if hs > as_ else (ev.away, ev.home)
        side = winner if want == "W" else loser
        probe = {"event_id": ev.id, "market": "h2h", "side": side, "point": None, "venue": "draftkings", "odds_decimal": 2.0, "created": (ev.commence - timedelta(hours=2)).isoformat()}
        close = qualified_close(store, probe, settings.close_window_min, settings.devig_method)
        fair = close.get("close_fair")
        if not fair:
            continue
        beat = i % 4 != 3                                                     # three of four recorded prices beat the close, one does not
        odds = round((1.0 / float(fair)) * (1.04 if beat else 0.97), 3)
        row = journal.add({"sport": ev.sport, "event_id": ev.id, "event_label": f"{ev.away} at {ev.home}", "commence": ev.commence.isoformat(), "market": "h2h", "side": side,
                           "odds_decimal": odds, "stake": 25.0 if want == "W" else 30.0, "venue": "draftkings", "placed_on": (ev.commence - timedelta(hours=2)).date().isoformat(),
                           "fair_prob": float(fair), "flags": [FLAG], "environment": "demo", "notes": "Demo: synthetic presentation bet", "price_source": "book_quote"})
        store.execute("UPDATE journal SET placed_at=? WHERE id=?", ((ev.commence - timedelta(hours=2)).isoformat(), int(row["id"])))      # the synthetic bet was "made" two hours before the start
        res = grade_side("h2h", side, None, ev.home, ev.away, hs, as_, sports_mod.get(ev.sport).three_way)
        settled.append(journal.settle(int(row["id"]), res or "VOID", by="presentation", note="Demo: settled from the synthetic result"))
    # 2. the current board, then pending bets that make the event cap bind, then the board again so the limit shows
    res = scan_mod.run_scan(settings, store, sp, "demo", provider=prov)
    actionable = ("eligible", "research_only")                                    # demo picks are research_only: synthetic data never reads as a live recommendation
    picks = [p for p in res.board.picks if p.eligibility in actionable and p.stake > 0 and p.best_venue] or [p for p in res.board.picks if p.best_venue]
    pending: List[Dict[str, Any]] = []
    seen = set()
    for p in picks:
        if p.event.id in seen or len(pending) >= 3 or p.best_venue is None:
            continue
        seen.add(p.event.id)
        pending.append(journal.add({"sport": p.event.sport, "event_id": p.event.id, "event_label": f"{p.event.away} at {p.event.home}", "commence": p.event.commence.isoformat(),
                                    "market": p.market, "side": p.side, "point": p.point, "odds_decimal": float(p.best_venue.decimal), "stake": PENDING_STAKE,
                                    "venue": p.best_venue.venue, "fair_prob": p.fair_prob, "flags": [FLAG], "environment": "demo", "notes": "Demo: pending presentation bet",
                                    "price_source": "book_quote", "decision_id": None}))
    res = scan_mod.run_scan(settings, store, sp, "demo", provider=prov)
    last = res.to_dict()
    if state is not None:
        state["last"] = last
    # 3. watches on live board selections: a target price 3% better than today's best, and an eligibility watch on a priced-out row
    watches: List[Dict[str, Any]] = []
    board = last["board"]["picks"]
    top = next((p for p in board if p.get("eligibility") in actionable and p.get("best_venue")), None) or next((p for p in board if p.get("best_venue")), None)
    if top:
        watches.append(watch_mod.create(store, "demo", top["selection_key"], "target_price", round(float(top["best_venue"]["decimal"]) * 1.03, 3), note=FLAG, pick=top))
    blocked = next((p for p in board if p.get("eligibility") in ("watch_price", "stale") and p.get("best_venue")), None)
    if blocked:
        watches.append(watch_mod.create(store, "demo", blocked["selection_key"], "eligibility", note=FLAG, pick=blocked))
    elig = last["board"].get("eligibility_counts") or {}
    binding = (last["board"].get("portfolio") or {}).get("binding_counts") or {}
    features = {"settled_bets": len(settled), "losses": sum(1 for r in settled if r["result"] == "LOSS"), "pending_bets": len(pending),
                "watches": len(watches), "binding_limits": binding, "stale_quotes": int(elig.get("stale") or 0), "eligible": int(elig.get("eligible") or 0)}
    info = {"version": VERSION, "seeded_at": now.isoformat(), "clock": now.isoformat(), "sports": sp, "label": "Demo (synthetic data)", "features": features, "removed": removed}
    store.meta_set("presentation:seeded", json.dumps(info))
    return info
