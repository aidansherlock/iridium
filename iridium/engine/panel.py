"""
The contract panel: every number its five small models draw, for ONE selection. Read-only; nothing here changes a stake or a record.

verdict       the selected venue's quote as the Lens prices it (engine.lens.whatif), with the board's eligibility now.
spectrum      the offered all-in cost beside Pinnacle's no-vig probability, and the range that probability takes across the
              four devig methods (core.devig.all_methods) on Pinnacle's own latest prices for this exact line. That range is
              a spread across methods, not a model interval.
ladder        up to five venues on the same exact contract, best net EV first, always with the selected one.
sensitivity   the selected price moved three steps each way and re-priced by the board's pricing engine
              (markets.bridge._ev_and_plan), so the middle row is the ladder's EV.
movement      Pinnacle's no-vig path on this exact line from the recorded quotes (engine.pricepath), the movement signal's own
              evidence, the marks on the chart and one sentence built by a fixed template. The sentence describes prices only.
execution     the order book walk for a Kalshi or Polymarket quote whose book was read: all-in cost and net EV of filling
              through each level, with the venue's own fee at that size.

Rules chosen here (display rules; no stored threshold is read differently or changed):

  American steps   A sportsbook price is stepped AMERICAN_STEP points at a time on one continuous scale where +100 and -100
                   are the same price: x = american - 100 above even money, american + 100 below it, so -110 is -10, even
                   money is 0 and +105 is 5. A step adds AMERICAN_STEP to x and is turned back the same way (x >= 0 is
                   x + 100, x < 0 is x - 100). The scale is monotone in the implied probability, so a positive step is
                   always a better price for the bettor: -110, -105, +100, +105.
  Cent steps       An exchange price is stepped one cent of all-in cost per share at a time; a positive step is one cent
                   cheaper. A step outside (0, 1) is left out.
  Lag              The reference's largest step is the largest change between two consecutive observations of Pinnacle's
                   no-vig probability on this line, timed at the later observation. The lag is the minutes from that time to
                   the first observation at or after it where the selected venue's implied probability moved the same way.
                   Zero means the same capture, where the order cannot be told, so no leader is named.
                   The venue is said to have moved first only when its same-way step falls between the reference's previous
                   observation and that time. An older step names no leader and claims no follow.
  Move marks       A single observed step of at least MARK_STEP_SHARE of one big move for the sport gets a mark.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..config import Settings
from ..core import devig
from ..core.odds import american_to_decimal, decimal_to_american, fmt_american
from ..markets import book_name, bridge
from ..markets import view as mview
from ..markets.contracts import fill_cost
from ..models import VenuePrice, parse_iso, utcnow

MARK_STEP_SHARE = 0.5          # display rule only: a step this share of one big move gets a mark on the chart. Not a signal threshold.
AMERICAN_STEP = 5              # display rule only: the sensitivity strip moves a sportsbook price five American points per step
CENT_STEP = 0.01               # display rule only: the sensitivity strip moves an exchange cost one cent per step
STEPS = (-3, -2, -1, 0, 1, 2, 3)
LEVELS = 8                     # the same number of ask levels the depth view shows (features.depth.LEVELS)
FOUR = ("multiplicative", "additive", "power", "shin")
Obs = Tuple[datetime, float]   # one observation: when it was captured, and a probability


# ---------------------------------------------------------------- spectrum
def band(decimals: Sequence[float], index: int) -> Optional[Dict[str, Any]]:
    """The no-vig probability of outcome `index` under each of the four devig methods, from one book's decimal prices for
    every side of one market. None when the prices cannot be devigged."""
    try:
        every = devig.all_methods([1.0 / float(d) for d in decimals])
    except (ValueError, ZeroDivisionError):
        return None
    methods = {m: round(every[m][index], 6) for m in FOUR}
    return {"lo": min(methods.values()), "hi": max(methods.values()), "methods": methods}


def crosses(offered: Optional[float], b: Optional[Dict[str, Any]]) -> Optional[bool]:
    """True when the offered cost sits inside the band: the sign of the edge then depends on the devig method."""
    if offered is None or b is None:
        return None
    return b["lo"] <= offered <= b["hi"]


# ---------------------------------------------------------------- pricing: one door to the board's engine
def price(fair: float, decimal: float, exchange: bool, tie_rule: Optional[str], settings: Settings, p_tie: float, p_push: float) -> Dict[str, float]:
    """Net EV per unit staked and the edge at an all-in decimal price, from markets.bridge._ev_and_plan."""
    v = VenuePrice("", decimal, raw_price=(1.0 / decimal if exchange else None), tie_rule=tie_rule)
    ep = bridge._ev_and_plan(mview.OutcomeView("", None, fair=fair), v, settings, p_tie, False, p_push)
    return {"ev": round(float(ep["ev"]), 4), "edge": round(float(ep["edge"]), 4)}


# ---------------------------------------------------------------- sensitivity
def american_step(american: int, delta: int) -> int:
    """`american` moved `delta` steps toward the bettor on the continuous scale described at the top of this file."""
    x = (american - 100 if american > 0 else american + 100) + AMERICAN_STEP * delta
    return x + 100 if x >= 0 else x - 100


def sensitivity(row: Dict[str, Any], fair: float, settings: Settings, p_tie: float, p_push: float) -> Optional[Dict[str, Any]]:
    """Seven prices around the offered one, each priced like the ladder. None when the offered price has no EV (unknown fee)."""
    d0 = row.get("decimal")
    if row.get("ev") is None or not d0 or d0 <= 1.0:
        return None
    exchange = row.get("raw_price") is not None
    steps: List[Dict[str, Any]] = []
    for delta in STEPS:
        if exchange:
            cost = 1.0 / d0 - CENT_STEP * delta
            if not 0.0 < cost < 1.0:
                continue
            dec = d0 if delta == 0 else 1.0 / cost
            am: Optional[int] = decimal_to_american(dec)
        else:
            am = row["american"] if delta == 0 else american_step(int(row["american"]), delta)
            dec = d0 if delta == 0 else american_to_decimal(am)
        steps.append({"delta": delta, "american": am, "decimal": dec if delta == 0 else round(dec, 4), "prob": round(1.0 / dec, 4),
                      "ev": price(fair, dec, exchange, row.get("tie_rule"), settings, p_tie, p_push)["ev"], "offered": delta == 0})
    be = row.get("breakeven_cost")
    return {"unit": "cents" if exchange else "american", "steps": steps,
            "min_positive": {"american": row.get("breakeven_american"), "decimal": (round(1.0 / be, 4) if be and 0 < be < 1 else None), "prob": be}}


# ---------------------------------------------------------------- ladder
def _age(r: Dict[str, Any]) -> Optional[float]:
    return r["price_age_min"] if r.get("price_age_min") is not None else r.get("verified_age_min")


def ladder(rows: List[Dict[str, Any]], selected: Optional[str], limit: int = 5) -> List[Dict[str, Any]]:
    """The same-contract rows of a whatif, best net EV first (an unknown EV last), cut to `limit` with the selected venue kept."""
    same = sorted((r for r in rows if r.get("same_contract")), key=lambda r: -(r["ev"] if r.get("ev") is not None else -9))
    top = same[:limit]
    mine = next((r for r in same if r["venue"] == selected), None)
    if mine is not None and mine not in top:
        top[-1] = mine
    return [{"venue": r["venue"], "name": r.get("name") or book_name(r["venue"]), "exchange": r.get("raw_price") is not None, "american": r.get("american"),
             "decimal": r.get("decimal") or None, "raw_price": r.get("raw_price"), "breakeven_prob": r.get("cost"), "ev": r.get("ev"), "edge": r.get("edge"),
             "age_min": _age(r), "quote_status": r.get("quote_status"), "verification": r.get("verification"), "selected": r["venue"] == selected} for r in top]


# ---------------------------------------------------------------- execution
def execution(v: Dict[str, Any], fair: float, settings: Settings, p_tie: float, p_push: float, size_wanted: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """The asks of one stored venue quote walked cumulatively. None unless it is a share price whose book was read and whose
    fee is known at every level. `negative_at.level` counts from 0, the index into `levels`."""
    if v.get("raw_price") is None or v.get("verification") != "book_read":
        return None
    asks = sorted(((float(a[0]), float(a[1])) for a in (v.get("depth") or []) if len(a) >= 2 and float(a[1]) > 0 and 0 < float(a[0]) < 1), key=lambda a: a[0])
    if not asks:
        return None
    venue = str(v.get("venue") or "")

    def all_in(qty: float) -> Optional[float]:
        fl = fill_cost(asks, qty)
        fee = bridge.contract_fee(venue, fl.avg_price, settings, qty, v.get("fee_rate")) if fl and not fl.partial else None
        return None if fl is None or fee is None else (qty * fl.avg_price + fee) / qty

    levels: List[Dict[str, Any]] = []
    cum = 0.0
    for p, size in asks[:LEVELS]:
        cum += size
        cost = all_in(cum)
        if cost is None:
            return None                                   # an unknown fee: no cost and no EV is claimed for this book
        levels.append({"price": round(p, 4), "size": size, "cum_size": cum, "avg_cost": round(cost, 6),
                       "ev": round(float(bridge._ev_and_plan(mview.OutcomeView("", None, fair=fair), VenuePrice(venue, 1.0 / cost, raw_price=p, tie_rule=v.get("tie_rule")), settings, p_tie, False, p_push)["ev"]), 6)})
    turn = next((i for i, r in enumerate(levels) if r["ev"] < 0), None)
    at_size = all_in(float(size_wanted)) if size_wanted and size_wanted > 0 else None
    return {"venue": venue, "side": "ask", "levels": levels, "size_wanted": (float(size_wanted) if size_wanted else None),
            "avg_cost_at_size": (round(at_size, 6) if at_size is not None else None),
            "negative_at": (None if turn is None else {"level": turn, "price": levels[turn]["price"]})}


# ---------------------------------------------------------------- movement
def lag(ref: List[Obs], ven: List[Obs]) -> Dict[str, Any]:
    """Who moved first and how long the venue took, by the rule at the top of this file. Everything is None when it cannot be told."""
    out: Dict[str, Any] = {"leader": None, "lag_min": None, "followed": None}
    steps = [(abs(b[1] - a[1]), i) for i, (a, b) in enumerate(zip(ref, ref[1:]))]
    if not steps or not ven:
        return out
    size, i = max(steps, key=lambda s: s[0])
    if size <= 1e-9:
        return out
    t, way = ref[i + 1][0], (1.0 if ref[i + 1][1] > ref[i][1] else -1.0)
    moves = [b[0] for a, b in zip(ven, ven[1:]) if (b[1] - a[1]) * way > 1e-9]
    after = [m for m in moves if m >= t]
    if after:
        minutes = round((after[0] - t).total_seconds() / 60.0, 1)
        return {"leader": ("reference" if minutes > 0 else None), "lag_min": minutes, "followed": True}
    if any(ref[i][0] <= m < t for m in moves):
        # the venue stepped the same way in the capture just before the reference's biggest step. An older step is not called a lead:
        # with hours between them nothing ties the two together
        return {**out, "leader": "venue"}
    if moves:
        return out                                        # the venue had already moved that way, longer ago: neither "first" nor "has not moved that way" is true
    if len(ven) >= 2 and ven[-1][0] >= t:
        return {"leader": "reference", "lag_min": None, "followed": False}
    return out


def move_marks(ref: List[Obs], big: Optional[float]) -> List[Dict[str, Any]]:
    """One mark per single observed step of at least MARK_STEP_SHARE of one big move."""
    out: List[Dict[str, Any]] = []
    for a, b in zip(ref, ref[1:]):
        step = round(b[1] - a[1], 6)
        if big and abs(step) >= round(MARK_STEP_SHARE * big, 6):
            out.append({"ts": b[0].isoformat(), "kind": "move", "label": f"{100 * step:+.1f} pp", "prob": b[1]})
    return out


def _duration(minutes: float) -> str:
    if minutes < 120:
        n = int(round(minutes))
        return f"{n} minute{'' if n == 1 else 's'}"
    return f"{minutes / 60.0:.1f} hours"


def sentence(m: Dict[str, Any], side: str, market: str, venue_name: Optional[str] = None) -> str:
    """One plain sentence from the movement fields, by a fixed template. Prices only: it never gives a reason and never predicts."""
    if m["observations"] < 2:
        return "There is one observation so far and no move to describe."
    net = float(m["net_move"])
    pts = abs(100.0 * net)
    if pts < 0.05:                                         # under a tenth of a point when printed: nothing to call a move
        return f"Pinnacle's no-vig price is where it was first seen, across {m['observations']} observations."
    toward = f"toward {side}" if net > 0 else (f"toward {m['other_side']}" if m.get("other_side") else f"away from {side}")
    lead = "Pinnacle moved first, " if m.get("leader") == "reference" else (f"{venue_name} moved first; Pinnacle then moved " if m.get("leader") == "venue" and venue_name else "Pinnacle moved ")
    head = f"{lead}{pts:.1f} pp {toward}"
    fast = m.get("fastest_90min")
    if fast and 100 * fast >= 0.05 and net > 0:                                   # the signal measures speed, the other market and the hold toward this side only
        head += f", {100 * fast:.1f} of them inside 90 minutes" if 100 * fast <= pts + 0.05 else f", {100 * fast:.1f} pp at its fastest inside 90 minutes"
    parts = [head]
    if venue_name and m.get("followed") is True and m.get("lag_min") is not None:
        parts.append(f"{venue_name} moved {_duration(m['lag_min'])} later" if m["lag_min"] > 0 else f"{venue_name} moved in the same scan")
    elif venue_name and m.get("followed") is False:
        parts.append(f"{venue_name} has not moved that way")
    if net > 0 and m.get("cross_market") is not None:
        other = "spread" if market == "h2h" else "moneyline"
        parts.append(f"the {other} moved the same way" if m["cross_market"] else f"the {other} did not move the same way")
    if net > 0 and m.get("held") is not None:
        parts.append("the move has held" if m["held"] else "the move partly reversed")
    return "; ".join(parts) + "."


def movement(points: List[Dict[str, Any]], evidence: Dict[str, Any], big: Optional[float], side: str, market: str, other_side: Optional[str],
             venue_obs: Optional[List[Obs]] = None, venue_name: Optional[str] = None, extra_marks: Sequence[Dict[str, Any]] = ()) -> Optional[Dict[str, Any]]:
    """`points` are Pinnacle's no-vig observations on this exact line ({"ts", "fair"}, oldest first); `evidence` is the movement
    signal's own (empty when none fired). None when Pinnacle was never observed on this line."""
    if not points:
        return None
    ref: List[Obs] = [(parse_iso(p["ts"]), float(p["fair"])) for p in points]
    first, last = ref[0], ref[-1]
    flags = evidence.get("flags") or []
    same_line = evidence.get("open_point") == evidence.get("now_point")       # the signal's units are probability only while the number stands still
    units = evidence.get("max_move_90min_units")
    m: Dict[str, Any] = {"open_fair": first[1], "now_fair": last[1], "net_move": round(last[1] - first[1], 4), "first_seen": first[0].isoformat(), "last_seen": last[0].isoformat(),
                         "observations": len(ref), "big_move": big, "fastest_90min": (round(units * big, 4) if units is not None and big and same_line else None),
                         **(lag(ref, venue_obs) if venue_obs is not None else {"leader": None, "lag_min": None, "followed": None}),
                         "books_followed": evidence.get("soft_consensus_move"),
                         "cross_market": (True if "cross_market_confirm" in flags else (False if evidence.get("cross_market_units") is not None else None)),
                         "held": (evidence.get("story") or {}).get("held"), "other_side": other_side}
    marks = [{"ts": first[0].isoformat(), "kind": "first", "label": "First seen", "prob": first[1]}] + move_marks(ref, big) + list(extra_marks)
    m["marks"] = sorted(marks, key=lambda k: str(k["ts"]))
    m["sentence"] = sentence(m, side, market, venue_name)
    return m


# ---------------------------------------------------------------- the whole panel
def _label(side: str, market: str, point: Optional[float]) -> str:
    return side if point is None else (f"{side} {point:g}" if market == "totals" else f"{side} {point:+g}")


def build(last: Dict[str, Any], settings: Settings, store: Any, selection_key: str, venue: Optional[str] = None, environment: Optional[str] = None,
          now: Optional[datetime] = None) -> Dict[str, Any]:
    """The panel for one selection of the last scan. KeyError when it is neither a board pick nor a Pinnacle movement signal;
    ValueError when `venue` has no price on this exact contract. A selection with a signal but no pick has movement only."""
    from .. import sports
    from . import lens, pricepath
    from .board import project_status, venue_now
    now = now or utcnow()
    pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == selection_key), None)
    sig = next((s for s in last.get("pinnacle_signals") or [] if s.get("selection_key") == selection_key), None)
    if pick is None and sig is None:
        raise KeyError(selection_key)
    src: Dict[str, Any] = pick if pick is not None else (sig or {})
    event_id = pick["event"]["id"] if pick is not None else src["event_id"]
    market, side, point = src["market"], src["side"], src.get("point")
    entry = next((e for e in last.get("events") or [] if e["event"]["id"] == event_id), None)
    event = store.get_event(event_id)
    sport = pick["event"]["sport"] if pick is not None else src["sport"]
    spec = sports.get(sport)
    out: Dict[str, Any] = {"selection_key": selection_key, "as_of": now.isoformat(),
                           "data_label": (entry or {}).get("data_label") or ("demo" if event is not None and event.environment == "demo" else "live"),
                           "verdict": None, "spectrum": None, "ladder": None, "sensitivity": None, "movement": None, "execution": None}

    sel: Optional[Dict[str, Any]] = None
    if pick is not None:
        w = lens.whatif(last, settings, selection_key)
        mts = (parse_iso(pick["event"]["commence"]) - now).total_seconds() / 60.0
        rows = [r for r in (venue_now(r, settings, now, mts) for r in w["venues"]) if r]      # prices as stored; status and ages as of now
        same = [r for r in rows if r["same_contract"]]
        best = (pick.get("best_venue") or pick.get("best_anywhere") or {}).get("venue")
        sel = next((r for r in same if r["venue"] == (venue or best)), None)
        if sel is None and venue:
            raise ValueError("That venue has no price on this exact contract.")
        if sel is None and same:
            sel = max(same, key=lambda r: r["ev"] if r.get("ev") is not None else -9)      # the best price nobody limited
        fair, p_tie, p_push = float(w["fair_prob"]), float(w["tie_probability"]), float(w["push_probability"])
        out["ladder"] = ladder(rows, sel["venue"] if sel else None)
        if sel is not None:
            out["verdict"] = {"selection": _label(side, market, point), "venue": sel["venue"], "venue_name": sel["name"], "exchange": sel["raw_price"] is not None,
                              "american": sel["american"], "decimal": sel["decimal"] or None, "raw_price": sel["raw_price"], "ev": sel["ev"], "edge": sel["edge"],
                              "status": project_status(dict(pick), settings, now)["eligibility"], "quote_status": sel["quote_status"], "age_min": _age(sel)}
            out["sensitivity"] = sensitivity(sel, fair, settings, p_tie, p_push)
            stored = next((v for v in pick.get("all_venues") or [] if v.get("venue") == sel["venue"]), {})
            wanted = (pick.get("portfolio") or {}).get("quantity") if sel["venue"] == (pick.get("best_venue") or {}).get("venue") else None
            out["execution"] = execution(stored, fair, settings, p_tie, p_push, wanted)

    # Pinnacle's own latest prices for every side of this market, and the recorded path of this side, from the stored quotes
    snaps = store.snapshots(event_id) if event is not None else []
    mv = mview.build(snaps[-1], market, settings.devig_method, bool(spec.three_way and market == "h2h")) if snaps else None
    names = list(mv.outcomes) if mv else []
    other_side = next((n for n in names if n != side), None) if len(names) == 2 else None
    if pick is not None:
        b = None
        pins = [mv.outcomes[n].pinnacle for n in names] if mv else []
        mine = mv.outcomes.get(side) if mv else None
        if mine is not None and mine.pinnacle is not None and all(q is not None for q in pins) and (point is None or mine.point == point):
            b = band([q.decimal for q in pins if q is not None], names.index(side))
        offered = sel.get("cost") if sel else None
        out["spectrum"] = {"offered": offered, "fair": pick["fair_prob"], "fair_source": pick["fair_source"], "method": settings.devig_method, "band": b, "crosses": crosses(offered, b)}

    if event is not None:
        path = pricepath.build(event, snaps, [], settings, market, side, out["data_label"])
        on_line = lambda p: point is None or p == point
        points = [p for p in path["benchmark"]["points"] if on_line(p.get("point"))]
        marks: List[Dict[str, Any]] = []
        venue_obs: Optional[List[Obs]] = None
        if sel is not None:
            mine_q = [q for q in path["quotes"] if q["book"] == sel["venue"] and on_line(q.get("point"))]
            venue_obs = [(parse_iso(q["ts"]), 1.0 / q["decimal"]) for q in mine_q if q["status"] == "open" and q["decimal"] > 1.0]
            marks += [{"ts": q["ts"], "kind": "suspension", "label": "Suspended", "prob": None} for q in mine_q if q["status"] != "open"]
        env = environment or event.environment
        for j in lens.history(store, env, selection_key)["journal"]:
            d = j.get("odds_decimal")                       # the entry's probability is the one its own price implies
            marks.append({"ts": j.get("placed_at") or j.get("created"), "kind": "entry", "label": "Your entry" + (f" {fmt_american(d)}" if d and d > 1.0 else ""), "prob": (round(1.0 / d, 4) if d and d > 1.0 else None)})
        close = store.query("SELECT close_ts, close_fair FROM decisions WHERE selection_key=? AND environment=? AND close_fair IS NOT NULL AND close_ts IS NOT NULL ORDER BY id DESC LIMIT 1", (selection_key, env))
        if close:
            marks.append({"ts": close[0]["close_ts"], "kind": "close", "label": "Close", "prob": close[0]["close_fair"]})
        out["movement"] = movement(points, (sig or {}).get("evidence") or {}, spec.big_move_h2h, side, market, other_side, venue_obs, sel["name"] if sel else None, marks)
    return out

