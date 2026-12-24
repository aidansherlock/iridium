"""
Iridium Lens: the data behind the decision workspace. Nothing here changes a stake or a record.

whatif()          Every venue quote the board saw for ONE exact contract, re-priced through the same pricing engine the
                  board used (markets.bridge._ev_and_plan): all-in cost, net EV, edge, unconstrained quarter-Kelly, and the
                  break-even cost at which EV is zero. Quotes for a different line or settlement rule are listed apart.
history()         The stored record for one selection: saved decisions and journal entries, for the timeline scrubber.
journal_context() One journal entry with the decision it came from and its Bet CLV, computed by the same qualification
                  as Performance > Execution (research.qualified_close: named reference, dated snapshot, exact line, basis).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..config import Settings
from ..core.odds import decimal_to_american
from ..markets import bridge, book_name, settlement
from ..markets.contracts import TIE_PAYOUT, push_probability
from ..markets.view import OutcomeView
from ..models import VenuePrice, parse_iso, utcnow


def _same_contract(pick: Dict[str, Any], v: Dict[str, Any]) -> bool:
    """Same exact proposition: the same line and, for a venue contract, the same settlement on a tie."""
    pt, vp = pick.get("point"), v.get("point")
    if pt is not None and vp is not None and abs(float(pt) - float(vp)) > 1e-9:
        return False
    if v.get("raw_price") is not None and v.get("tie_rule") and (pick.get("contract") or {}).get("tie_rule") and v["tie_rule"] != pick["contract"]["tie_rule"] and (pick["contract"].get("tie_probability") or 0) > 0:
        return False
    return True


def _breakeven_american(be: float) -> Optional[int]:
    """The American price of a break-even cost, rounded toward the bettor: the price shown is never one that still loses.
    1 / 0.430819 is +132.12, and +132 has a negative EV, so it reads +133."""
    if not 0.0 < be < 1.0:
        return None
    d = 1.0 / be
    return int(math.ceil(((d - 1.0) * 100.0 if d >= 2.0 else -100.0 / (d - 1.0)) - 1e-6))


def whatif(last: Dict[str, Any], settings: Settings, selection_key: str) -> Dict[str, Any]:
    from .. import sports
    pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == selection_key), None)
    if pick is None:
        raise KeyError(selection_key)
    sport = pick["event"]["sport"]
    three_way = sports.get(sport).three_way and pick["market"] == "h2h"
    p_tie = float((pick.get("contract") or {}).get("tie_probability") or 0.0)
    p_push = push_probability(sport, pick["market"], pick.get("point"))
    ov = OutcomeView(pick["side"], pick.get("point"), fair=pick["fair_prob"], fair_source=pick["fair_source"])
    p = float(pick["fair_prob"])
    mine = bridge.my_books(settings)
    rows: List[Dict[str, Any]] = []
    for v in pick.get("all_venues") or []:
        if str(v.get("venue") or "").lower() in bridge.limited_books(settings):
            continue                                        # a book that limited the user: no price, no stake, not in the ladder
        vp = VenuePrice(venue=v["venue"], decimal=float(v.get("decimal") or 0.0), raw_price=v.get("raw_price"), fee=float(v.get("fee") or 0.0), contract=v.get("contract"), url=v.get("url"),
                        source_ts=(parse_iso(v["source_ts"]) if v.get("source_ts") else None), captured_ts=(parse_iso(v["captured_ts"]) if v.get("captured_ts") else None), point=v.get("point"),
                        quote_status=v.get("quote_status") or "fresh", verification=v.get("verification") or "feed", size=v.get("size"), fill_qty=v.get("fill_qty"), partial=bool(v.get("partial")),
                        tie_rule=v.get("tie_rule"), fee_known=bool(v.get("fee_known", True)), price_age_min=v.get("price_age_min"), verified_age_min=v.get("verified_age_min"), status_reason=v.get("status_reason") or "")
        same = _same_contract(pick, v)
        not_sized = v.get("not_sized") or ("" if settlement.comparable(str(v["venue"]), sport, pick["market"]) else "settlement_basis")
        ep = bridge._ev_and_plan(ov, vp, settings, p_tie, three_way, p_push) if vp.decimal and vp.decimal > 1.0 else {"ev": None, "edge": None, "plan": None}
        if not vp.fee_known:
            ep = {"ev": None, "edge": None, "plan": None}    # the fee is unknown: no EV, edge or stake is claimed for this price
        plan = None if not_sized else ep["plan"]             # a price on another settlement rule is shown, never sized
        cost = (1.0 / vp.decimal) if vp.decimal and vp.decimal > 1.0 else None
        if vp.raw_price is not None:
            tie_pay = TIE_PAYOUT.get(vp.tie_rule or "loss")
            p_void = min(1.0, p_tie + p_push)                                         # a tie or a push: the same mass the pricing engine sets apart
            be = p if tie_pay is None else p * (1.0 - p_void) + p_void * tie_pay      # all-in cost per share at which EV is 0
            per_share = (vp.fee / max(1.0, float(vp.fill_qty or 1.0))) if vp.fee_known else None
            be_raw = (be - per_share) if per_share is not None else None
        else:
            be, be_raw = p, None
        rows.append({
            "venue": vp.venue, "name": book_name(vp.venue), "decimal": vp.decimal, "american": decimal_to_american(vp.decimal) if vp.decimal and vp.decimal > 1 else None,
            "raw_price": vp.raw_price, "cost": round(cost, 4) if cost else None, "fee": vp.fee, "fee_known": vp.fee_known, "size": vp.size, "fill_qty": vp.fill_qty, "partial": vp.partial,
            "verification": vp.verification, "quote_status": vp.quote_status, "status_reason": vp.status_reason, "price_age_min": vp.price_age_min, "verified_age_min": vp.verified_age_min,
            "source_ts": v.get("source_ts"), "captured_ts": v.get("captured_ts"), "point": vp.point, "tie_rule": vp.tie_rule, "same_contract": same, "not_sized": not_sized, "settlement_basis": v.get("settlement_basis") or "", "mine": (not mine) or vp.venue in mine,
            "ev": (round(ep["ev"], 4) if ep["ev"] is not None else None), "edge": (round(ep["edge"], 4) if ep["edge"] is not None else None),
            "kelly_pct": (round(plan.recommended, 4) if plan else 0.0), "stake": (round(plan.stake, 2) if plan else 0.0), "full_kelly": (round(plan.full_kelly, 4) if plan else 0.0),
            "breakeven_cost": round(be, 4), "breakeven_raw": (round(be_raw, 4) if be_raw is not None else None),
            "breakeven_american": _breakeven_american(be),
        })
    rows.sort(key=lambda r: (0 if r["same_contract"] else 1, -(r["ev"] if r["ev"] is not None else -9)))
    return {"selection_key": selection_key, "fair_prob": p, "fair_source": pick["fair_source"], "policy_version": pick.get("policy_version"), "tie_probability": p_tie, "push_probability": p_push,
            "min_price_decimal": pick.get("min_price_decimal"), "venues": rows,
            "note": "Each row is re-priced through the board's pricing engine at the quote as stored; the stake shown is the unconstrained quarter-Kelly amount before exposure limits and freshness rules, which the board applies on top."}


def history(store, environment: str, selection_key: str, run_id: Optional[str] = None) -> Dict[str, Any]:
    decs = [dict(r) for r in store.query("SELECT id, created, scan_id, eligibility, reason_codes, ev, stake, kelly_pct, venue, decimal, fair_prob, quote_source_ts, quote_captured_ts, result, clv_points, close_status, policy_version FROM decisions WHERE selection_key=? AND environment=? AND run_id=? ORDER BY id", (selection_key, environment, run_id or environment))]
    jr = [dict(r) for r in store.query("SELECT id, created, placed_at, placed_on, stake, odds_decimal, venue, result, profit, notes, decision_id FROM journal WHERE selection_key=? AND environment=? ORDER BY id", (selection_key, environment))]
    return {"selection_key": selection_key, "environment": environment, "decisions": decs, "journal": jr,
            "note": "Decisions are the stored snapshots each scan wrote for this exact selection; the timeline never shows a later decision at an earlier time."}


def journal_context(store, journal, settings: Settings, rid: int) -> Dict[str, Any]:
    from .research import qualified_close
    entry = journal.get(rid)
    if not entry:
        raise KeyError(rid)
    decision = None
    if entry.get("decision_id"):
        x = store.query("SELECT * FROM decisions WHERE id=?", (entry["decision_id"],))
        if x:
            decision = dict(x[0])
            decision.pop("payload", None)
    close = qualified_close(store, entry, settings.close_window_min, settings.devig_method)
    return {"entry": entry, "decision": decision, "close": close, "corrections": journal.corrections(rid, 50)}


SNAPSHOT_VERSION = 1


def snapshot(last: Dict[str, Any], store, settings, selection_key: str, include: Optional[set] = None, user: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A frozen decision snapshot for sharing: the selection, the price and its clocks, the reference, the assumptions and the data
    mode, as of now. Bankroll, display name and stake are left out unless `include` names them."""
    from .board import project_status
    from ..core.odds import decimal_to_american
    include = include or set()
    pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == selection_key), None)
    if pick is None:
        raise KeyError(selection_key)
    ev, bv = pick["event"], pick.get("best_venue") or {}
    mode = last.get("environment") or last.get("mode") or "live"
    label = {"demo": "Demo (synthetic data)", "replay": "Replay (historical data)", "paper": "Paper (simulated orders)"}.get(mode, "Live")
    cur = project_status(dict(pick), settings)
    out = {"snapshot_version": SNAPSHOT_VERSION, "created": utcnow().isoformat(), "data_mode": mode, "label": label, "scan_id": last.get("scan_id"), "as_of": last.get("finished"),
           "selection": {"key": selection_key, "sport": ev["sport"], "home": ev["home"], "away": ev["away"], "commence": ev["commence"], "market": pick["market"], "side": pick["side"], "point": pick.get("point")},
           "price": {"venue": bv.get("venue"), "decimal": bv.get("decimal"), "american": (decimal_to_american(bv["decimal"]) if bv.get("decimal") else None), "raw_price": bv.get("raw_price"),
                     "fee": bv.get("fee"), "source_ts": bv.get("source_ts"), "captured_ts": bv.get("captured_ts"), "quote_status": bv.get("quote_status")},
           "reference": {"fair_prob": pick.get("fair_prob"), "source": pick.get("fair_source"), "model_prob": pick.get("model_prob"), "model_prob_basis": pick.get("model_prob_basis")},
           "assessment": {"ev": pick.get("ev"), "edge": pick.get("edge"), "tier": pick.get("tier"), "eligibility": pick.get("eligibility"), "reason_codes": pick.get("reason_codes"), "actionable": cur.get("actionable")},
           "assumptions": {"devig_method": settings.devig_method, "kelly_fraction": settings.kelly_fraction, "policy_version": pick.get("policy_version"), "tie_rule": bv.get("tie_rule"),
                           "tie_probability": (pick.get("contract") or {}).get("tie_probability"), "quote_stale_min": settings.quote_stale_min, "close_window_min": settings.close_window_min},
           "omitted": [k for k in ("bankroll", "name", "stake") if k not in include],
           "note": "Research snapshot, not a bet. Prices are as of the scan time; nothing here was placed."}
    user = user or {}
    if "stake" in include:
        out["stake"] = {"suggested": pick.get("stake"), "approved": (pick.get("portfolio") or {}).get("approved_stake"), "quantity": (pick.get("portfolio") or {}).get("quantity")}
    if "bankroll" in include:
        out["bankroll"] = user.get("bankroll", settings.bankroll)
    if "name" in include:
        out["name"] = user.get("display_name") or None
    sel, pr = out["selection"], out["price"]
    line = f" {sel['point']:+g}" if sel.get("point") is not None and pick["market"] != "totals" else (f" {sel['point']:g}" if sel.get("point") is not None else "")
    lines = [f"Iridium decision snapshot ({label}) as of {out['as_of']}", f"{sel['away']} at {sel['home']}, {sel['commence']}", f"{sel['market']}: {sel['side']}{line}",
             f"Price: {pr['venue']} {pr['decimal']} ({pr['american']}), quote {pr.get('quote_status')}, source time {pr.get('source_ts')}",
             f"Reference: fair {pick.get('fair_prob')} ({pick.get('fair_source')}); EV {pick.get('ev')}; {pick.get('eligibility')}",
             f"Assumptions: devig {settings.devig_method}, Kelly fraction {settings.kelly_fraction}, policy {pick.get('policy_version')}"]
    if "stake" in include:
        lines.append(f"Stake: {out['stake']}")
    lines.append(out["note"])
    out["text"] = "\n".join(lines)
    return out
