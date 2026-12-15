"""
The report card: a trader's own fills (engine/tradehistory.py), graded on this computer. Nothing here is a forecast, and nothing is
filled in: a market whose result, start or closing price is not known is counted as unknown and left out of the figures that need it.

  positions()   fills to bets. One bet is one side of one market; buying the other side is a sale of the side held.
  cash_check()  the Kalshi balance the trades imply, to hold against the real one.
  closing()     entry price against the last price before the start: the venue's own, and Pinnacle's, each named.
  luck()        each bet held to its result, replayed at the price paid.
  what_if()     the same history with one rule switched on. Hindsight, and labelled so.
  leaks()       the most expensive patterns, in dollars, with the rule that addresses each.

A range is mean +/- 1.96 standard errors with one value per bet, because many fills of one market are one decision, not many.
Days and hours are US Eastern.
"""
from __future__ import annotations

import math
import random
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean, median, stdev
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ..core import ev as ev_mod
from ..data import sources
from ..journal import _wilson
from ..markets import fees as fee_mod
from ..models import parse_iso
from . import autopsy
from . import tradehistory as th
from .propgrade import eastern_offset

VENUE = {"kalshi": "Kalshi", "polymarket_us": "Polymarket US"}
BANDS = ((10, "1-10¢"), (25, "11-25¢"), (50, "26-50¢"), (75, "51-75¢"), (90, "76-90¢"), (99, "91-99¢"))     # as in Becker's statistical_tests.py
DAY_SIZES = ((2, "1-2 Bets"), (5, "3-5 Bets"), (10, "6-10 Bets"), (10 ** 9, "11+ Bets"))
HOURS = ("12-4 AM", "4-8 AM", "8 AM-12 PM", "12-4 PM", "4-8 PM", "8 PM-12 AM")
MAX_SPREAD = 0.10            # a wider market has no usable middle price
REPLAYS, SEED = 2000, 20261215
Z, POWER_Z = 1.96, 0.8416    # 95% confidence, 80% chance of seeing an edge that is there
PER_DAY, SMALL = 3, 1e-9
WELL_AHEAD = 5                    # up on the day by more than this many usual first bets
Pos = Dict[str, Any]


# ------------------------------------------------------------------ small readers
def _when(v: Optional[str]) -> Optional[datetime]:
    if not v:
        return None
    t = parse_iso(v)
    return t if t.tzinfo else None


def _et(t: datetime) -> datetime:
    return t + eastern_offset(t)


def band(price: float) -> str:
    return next(name for hi, name in BANDS if round(price * 100, 6) <= hi or hi == 99)


def spread(values: Sequence[float]) -> Dict[str, Any]:
    """Mean with its 95% range; no range from a single value."""
    n = len(values)
    if not n:
        return {"n": 0, "mean": None, "lo": None, "hi": None}
    m, half = mean(values), (Z * stdev(values) / math.sqrt(n) if n > 1 else None)
    return {"n": n, "mean": m, "lo": None if half is None else m - half, "hi": None if half is None else m + half}


# ------------------------------------------------------------------ fills to bets
def positions(fills: Iterable[Dict[str, Any]], markets: Dict[str, Dict[str, Any]]) -> List[Pos]:
    by: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in fills:
        by[f["market_id"]].append(f)
    out: List[Pos] = []
    for market, fs in by.items():
        m, net = markets.get(market) or {}, 0.0
        open_: Dict[str, Pos] = {}
        whole = all(f["side"] in ("yes", "no") and f["action"] in ("buy", "sell") and f["ts"] and None not in (f["price"], f["contracts"], f["fee"]) for f in fs)
        for f in sorted(fs, key=lambda f: str(f["ts"])) if whole else fs[:1]:
            side = f["side"] or "yes"
            if not whole:                                    # a fill with a part missing: the bet is counted, its money is unknown
                open_[side] = _blank(f, side)
                break
            sign = (1 if side == "yes" else -1) * (1 if f["action"] == "buy" else -1)
            yes, left, each = (f["price"] if side == "yes" else 1.0 - f["price"]), f["contracts"], f["fee"] / f["contracts"]
            if net * sign < 0:                               # against what is held: a sale
                cut, was = min(abs(net), left), "yes" if net > 0 else "no"
                open_[was]["closes"].append((f["ts"], cut, yes if was == "yes" else 1.0 - yes, each * cut))
                net, left = net + sign * cut, left - cut
                net = 0.0 if abs(net) < 1e-6 else net
            if left > 1e-6:
                to = "yes" if sign > 0 else "no"
                open_.setdefault(to, _blank(f, to))["opens"].append((f["ts"], left, yes if to == "yes" else 1.0 - yes, each * left))
                net += sign * left
        out += [_finish(p, m) for p in open_.values()]
    return sorted(out, key=lambda p: str(p["first_ts"]))


def _blank(f: Dict[str, Any], side: str) -> Pos:
    return {**{k: f[k] for k in ("venue", "market_id", "event", "market_type", "sport")}, "side": side, "opens": [], "closes": [], "first_ts": f["ts"], "is_demo": bool(f.get("is_demo"))}


def _finish(p: Pos, m: Dict[str, Any]) -> Pos:
    opens, closes, yes = p["opens"], p["closes"], m.get("payout_yes")
    q, sold = sum(o[1] for o in opens), sum(c[1] for c in closes)
    held, paid = (0.0 if q - sold < 1e-6 else q - sold), (None if yes is None else yes if p["side"] == "yes" else 1.0 - yes)
    cost, got, fees = sum(o[1] * o[2] for o in opens), sum(c[1] * c[2] for c in closes), sum(o[3] for o in opens) + sum(c[3] for c in closes)
    start, first = _when(m.get("start_ts")), _when(p["first_ts"])
    p.update(contracts=q, sold=sold, held=held, entry=cost / q if q else None, exit=got / sold if sold else None, payout=paid, legs=m.get("legs"), title=m.get("title"),
             fees=fees if q else None, stake=cost + sum(o[3] for o in opens) if q else None, start=start, live=None if start is None or first is None else first >= start,
             pnl=None if not q or (held and paid is None) else got + held * (paid or 0.0) - cost - fees,
             resolved=_when(max(c[0] for c in closes)) if closes and not held else _when(m.get("settled_ts")))
    p["status"] = "open or unknown" if p["pnl"] is None else "held" if not sold else "sold early" if not held else "part sold"
    return p


# ------------------------------------------------------------------ cash
def cash_check(store: Any, balance: Optional[float] = None, demo: bool = False) -> Optional[Dict[str, Any]]:
    """What the Kalshi balance should be now: money in, less money out, plus what the trades made. None without a cash record."""
    rows = [c for c in th.cash(store, demo) if c["venue"] == "kalshi"]
    if not rows:
        return None
    ps = [p for p in positions(th.fills(store, demo), th.markets(store)) if p["venue"] == "kalshi"]
    known = lambda kind, key: sum(c[key] or 0.0 for c in rows if c["kind"] == kind)
    unsettled = sum(1 for p in ps if p["pnl"] is None)
    trades = sum(p["pnl"] for p in ps if p["pnl"] is not None)
    implied = None if unsettled else known("deposit", "amount") - known("deposit", "fee") - known("withdrawal", "amount") - known("withdrawal", "fee") + known("credit", "amount") + trades
    return {"deposits": known("deposit", "amount"), "deposit_fees": known("deposit", "fee"), "withdrawals": known("withdrawal", "amount"), "credits": known("credit", "amount"), "trades": trades,
            "unknown_fees": sum(1 for c in rows if c["fee"] is None and c["kind"] == "withdrawal"), "unsettled": unsettled, "implied_balance": implied,
            "balance": balance, "gap": None if balance is None or implied is None else implied - balance}


# ------------------------------------------------------------------ against the closing price
def _venue_close(m: Dict[str, Any]) -> Optional[float]:
    b, a = m.get("venue_bid"), m.get("venue_ask")
    return (a + b) / 2 if b is not None and a is not None and 0 < b <= a < 1 and a - b <= MAX_SPREAD + SMALL else None


def _pinnacle_close(store: Any, settings: Any, p: Pos, cache: Dict[Any, Any]) -> Optional[float]:
    """Pinnacle's last no-vig chance for this side, seen before the start and inside the app's own close window; None without one."""
    # ponytail: Kalshi moneylines only, matched the way the Autopsy matches them; Polymarket US slugs and spreads need a reviewed match first
    if p["venue"] != "kalshi" or p["market_type"] != "moneyline":
        return None
    ref, _ = autopsy._reference(store, settings, {"market_kind": "straight", "fill_ts": p["first_ts"], "ticker": p["market_id"]}, cache)
    if ref is None or (p["side"] == "no" and not ref["complement_ok"]):
        return None
    pre = [v for t, v in ref["path"] if t < ref["commence"] and ref["commence"] - t <= timedelta(minutes=settings.close_window_min)]
    return None if not pre else pre[-1] if p["side"] == "yes" else 1.0 - pre[-1]


def closing(store: Any, settings: Any, ps: Optional[List[Pos]] = None) -> Dict[str, Any]:
    markets = th.markets(store)
    ps = positions(th.fills(store), markets) if ps is None else ps
    cache: Dict[Any, Any] = {}

    def grade(name: str, close_of: Callable[[Pos], Optional[float]]) -> Dict[str, Any]:
        fills, beat, gross, net = 0, 0, [], []
        pre = [p for p in ps if p["start"] is not None and p["opens"]]
        for p in pre:
            opens = [o for o in p["opens"] if _when(o[0]) < p["start"]]          # an entry after the start has no closing price to beat
            close = close_of(p) if opens else None
            if close is None:
                continue
            q = sum(o[1] for o in opens)
            fills += len(opens)
            beat += sum(1 for o in opens if close - o[2] - o[3] / o[1] > SMALL)
            gross.append(sum(o[1] * (close - o[2]) for o in opens) / q)
            net.append(sum(o[1] * (close - o[2]) - o[3] for o in opens) / q)
        return {"name": name, "fills": fills, "bets": len(net), "before_fee": spread(gross), "after_fee": spread(net), "beat_by_fee": beat, "beat_share": beat / fills if fills else None,
                "sd": stdev(net) if len(net) > 1 else None}

    def venue_close(p: Pos) -> Optional[float]:
        c = _venue_close(markets.get(p["market_id"]) or {})
        return None if c is None else c if p["side"] == "yes" else 1.0 - c

    live = sum(1 for p in ps if p["live"])
    return {"venue": grade("the venue's own last price, at least one minute before the start", venue_close),
            "pinnacle": grade("Pinnacle's last no-vig price before the start, recorded by Iridium", lambda p: _pinnacle_close(store, settings, p, cache)),
            "bets_started_live": live, "bets_with_no_start": sum(1 for p in ps if p["start"] is None)}


# ------------------------------------------------------------------ the tables
def _table(ps: List[Pos], key: Callable[[Pos], Optional[str]], order: Sequence[str] = ()) -> List[Dict[str, Any]]:
    by: Dict[str, List[Pos]] = defaultdict(list)
    for p in ps:
        by[key(p) or "Unknown"].append(p)
    rows = []
    for k, g in by.items():
        done = [p for p in g if p["pnl"] is not None]
        staked, s = sum(p["stake"] for p in done), spread([p["pnl"] for p in done])
        per = lambda v: None if v is None or not staked else v * len(done) / staked
        rows.append({"key": k, "n": len(done), "unknown": len(g) - len(done), "pnl": sum(p["pnl"] for p in done) if done else None, "staked": staked, "fees": sum(p["fees"] for p in done),
                     "roi": per(s["mean"]), "roi_lo": None if s["lo"] is None else max(-1.0, per(s["lo"]) or 0.0), "roi_hi": per(s["hi"])})
    return sorted(rows, key=lambda r: (order.index(r["key"]) if r["key"] in order else len(order), r["pnl"] or 0.0))


def _day(t: datetime) -> Any:
    """The betting day: 6 AM to 6 AM Eastern, so a bet at 1 AM belongs to the evening before it."""
    return (_et(t) - timedelta(hours=6)).date()


def _bet_day(p: Pos) -> Any:
    return _day(_when(p["first_ts"]))


def _per_day(ps: List[Pos]) -> Dict[Any, List[Pos]]:
    by: Dict[Any, List[Pos]] = defaultdict(list)
    for p in ps:
        if _when(p["first_ts"]):
            by[_bet_day(p)].append(p)
    return by


def _day_size(n: int) -> str:
    return next(name for hi, name in DAY_SIZES if n <= hi)


def _tables(ps: List[Pos], fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    roles: Dict[Tuple[str, str], set] = defaultdict(set)
    for f in fills:
        roles[(f["venue"], f["market_id"])].add(f["role"])
    role = lambda p: (lambda r: next(iter(r)).title() if len(r) == 1 else "Both")(roles[(p["venue"], p["market_id"])])
    sizes = {d: len(g) for d, g in _per_day(ps).items()}
    size = lambda p: _day_size(sizes[_bet_day(p)]) if _when(p["first_ts"]) else None
    hour = lambda p: HOURS[_et(_when(p["first_ts"])).hour // 4] if _when(p["first_ts"]) else None
    out = {"market_type": _table(ps, lambda p: p["market_type"]), "sport": _table(ps, lambda p: p["sport"]),
           "price": _table(ps, lambda p: band(p["entry"]) if p["entry"] else None, [b[1] for b in BANDS]),
           "timing": _table(ps, lambda p: None if p["live"] is None else "After The Start" if p["live"] else "Before The Start"),
           "role": _table(ps, role), "exit": _table(ps, lambda p: p["status"].title() if p["pnl"] is not None else None),
           "hour": _table(ps, hour, HOURS), "day": _table(ps, size, [d[1] for d in DAY_SIZES]),
           "legs": _table([p for p in ps if p["market_type"] == "parlay"], lambda p: f"{p['legs']} Legs" if p["legs"] else None)}
    for r in out["day"]:
        r["days"] = sum(1 for n in sizes.values() if _day_size(n) == r["key"])
    out["legs"].sort(key=lambda r: (r["key"] == "Unknown", len(r["key"]), r["key"]))
    return out


def _fees(fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Fees paid, and the most the same fills would have cost resting: Kalshi charges makers on some markets only, so its figure is the upper one."""
    rest = 0.0
    for f in fills:
        if None in (f["price"], f["contracts"], f["fee"]):
            continue
        combo, p, n = f["market_type"] == "parlay", f["price"], f["contracts"]
        if f["role"] == "maker":
            cost = f["fee"]
        elif f["venue"] == "kalshi":
            cost = fee_mod.SCHEDULES["kalshi"]["combo_maker"] * n * p * (1 - p) if combo else ev_mod.kalshi_maker_fee(p, n, multiplier=1.0)
        else:
            cost = fee_mod.polymarket_us_fee(p, n, combo=combo, maker=True, when=_when(f["ts"])) or 0.0
        rest += min(cost, f["fee"])
    paid = sum(f["fee"] for f in fills if f["fee"] is not None)
    count = lambda r: sum(1 for f in fills if f["role"] == r)
    return {"paid": paid, "unknown": sum(1 for f in fills if f["fee"] is None), "taker_fills": count("taker"), "maker_fills": count("maker"), "as_maker": rest, "saved": paid - rest,
            "read_on": fee_mod.SCHEDULES["kalshi"]["read_on"]}


# ------------------------------------------------------------------ luck, hindsight, and how long it takes
def _all_held(ps: List[Pos]) -> List[Pos]:
    return [p for p in ps if p["pnl"] is not None and p["status"] == "held" and p["payout"] in (0.0, 1.0)]


def luck(ps: List[Pos]) -> Dict[str, Any]:
    """Replay every bet held to its result, with its chance of paying set to the price paid. Fees are charged in every replay, as they were."""
    bets = _all_held(ps)
    kinds = sorted({p["market_type"] for p in bets})
    rng = random.Random(SEED)
    sims: Dict[str, List[float]] = {k: [0.0] * REPLAYS for k in kinds}
    for p in bets:
        row, price, size, less = sims[p["market_type"]], p["entry"], p["held"], p["stake"]
        for i in range(REPLAYS):
            row[i] += (size if rng.random() < price else 0.0) - less

    def read(key: str, g: List[Pos], totals: List[float]) -> Dict[str, Any]:
        s, actual, won = sorted(totals), sum(p["pnl"] for p in g), sum(1 for p in g if p["payout"] == 1.0)
        below = (bisect_right(s, actual - 1e-6) + bisect_right(s, actual + 1e-6)) / 2 / REPLAYS
        return {"key": key, "n": len(g), "won": won, "win_rate": won / len(g), "win_interval": _wilson(won, len(g)), "expected_wins": sum(p["entry"] for p in g), "price_needed": mean(p["entry"] for p in g),
                "actual": actual, "expected": mean(s), "lo": s[int(0.025 * REPLAYS)], "hi": s[int(0.975 * REPLAYS)], "percentile": below,
                "reading": "worse than luck explains" if below < 0.025 else "better than luck explains" if below > 0.975 else "what luck alone would give"}

    if not bets:
        return {"overall": None, "by_type": [], "replays": REPLAYS}
    return {"overall": read("all", bets, [sum(x) for x in zip(*sims.values())]), "replays": REPLAYS,
            "by_type": [read(k, [p for p in bets if p["market_type"] == k], sims[k]) for k in kinds]}


def bets_needed(edge: Optional[float], sd: Optional[float]) -> Optional[int]:
    """Bets before an edge this size would show above the noise: 95% confidence, with an 80% chance of seeing it."""
    return None if not edge or not sd else math.ceil(((Z + POWER_Z) * sd / edge) ** 2)


def _how_long(ps: List[Pos], close: Dict[str, Any]) -> Dict[str, Any]:
    """The same edge, read two ways: from results, where one bet pays all or nothing, and from closing prices, which move a few points."""
    singles = [p for p in _all_held(ps) if p["market_type"] != "parlay"]
    results = [p["pnl"] / p["contracts"] for p in singles]
    edge, graded = close["after_fee"]["mean"], close["bets"]
    sd = stdev(results) if len(results) > 1 else None
    return {"edge": edge, "edge_from": close["name"], "from_results": bets_needed(edge, sd), "from_closes": bets_needed(edge, close["sd"]), "have_results": len(singles), "have_closes": graded}


def what_if(ps: List[Pos], cap: Optional[float] = None) -> List[Dict[str, Any]]:
    """Hindsight: the known bets again, with one rule on. It assumes every other bet would have been the same, which nobody can know."""
    done = [p for p in ps if p["pnl"] is not None]
    if not done:
        return []
    cap = cap if cap is not None else median(p["stake"] for p in done)
    from . import guard                                    # the rules themselves live there; this table only adds them up
    tripped = {id(p): v for p, v in guard.replay(done, [])}
    clear = lambda rule: lambda p: rule not in tripped.get(id(p), ())

    def kept(p: Pos) -> float:
        if not p["sold"] or p["payout"] is None:
            return p["pnl"]
        return p["pnl"] + sum(q * (p["payout"] - price) + fee for _, q, price, fee in p["closes"])

    rules: List[Tuple[str, str, Callable[[Pos], bool], Callable[[Pos], float]]] = [
        ("no_parlays", "No Parlays", clear("parlays"), lambda p: 1.0),
        ("stake_cap", f"No Stake Above Your Usual ${cap:,.0f}", lambda p: True, lambda p: min(1.0, cap / p["stake"]) if p["stake"] else 1.0),
        ("three_a_day", f"First {PER_DAY} Bets Of The Day Only", clear("budget"), lambda p: 1.0),
        ("no_live", "No Bets After The Start", clear("live"), lambda p: 1.0)]
    actual = sum(p["pnl"] for p in done)
    row = lambda key, name, left, total: {"key": key, "name": name, "bets": left, "pnl": total, "change": total - actual, "hindsight": True}
    out = [row(k, name, sum(1 for p in done if keep(p)), sum(p["pnl"] * scale(p) for p in done if keep(p))) for k, name, keep, scale in rules]
    out.append(row("hold_to_result", "No Early Exits", len(done), sum(map(kept, done))))
    left = [p for p in done if all(r[2](p) for r in rules)]
    out.append(row("first_four", "The First Four Together", len(left), sum(p["pnl"] * rules[1][3](p) for p in left)))
    return out


# ------------------------------------------------------------------ patterns
def stakes(ps: List[Pos]) -> Dict[str, Any]:
    """Stake on the bet opened after the latest result was a win, against after a loss; and while well ahead on the day, against the first bet of a day."""
    first = [g[0] for g in _per_day([p for p in ps if p["stake"] is not None]).values()]
    ahead = WELL_AHEAD * median(p["stake"] for p in first) if first else 0.0
    done = sorted((p for p in ps if p["pnl"] is not None and p["resolved"] and _when(p["first_ts"])), key=lambda p: p["resolved"])
    ends, won, lost, up = [p["resolved"] for p in done], [], [], []
    for p in ps:
        at = _when(p["first_ts"])
        if p["stake"] is None or at is None:
            continue
        before = [q for q in done[:bisect_right(ends, at)] if q is not p]
        if before and before[-1]["pnl"]:
            (won if before[-1]["pnl"] > 0 else lost).append(p)
        if sum(q["pnl"] for q in before if _day(q["resolved"]) == _day(at)) > ahead:
            up.append(p)
    side = lambda g: {"n": len(g), "median": median(p["stake"] for p in g) if g else None, "mean": mean(p["stake"] for p in g) if g else None}
    ratio = lambda a, b, k: a[k] / b[k] if a[k] and b[k] else None
    w, l, u, d = map(side, (won, lost, up, first))
    return {"after_win": w, "after_loss": l, "multiple": ratio(w, l, "median"), "mean_multiple": ratio(w, l, "mean"), "up_on_day": u, "first_of_day": d, "day_multiple": ratio(u, d, "median"),
            "day_mean_multiple": ratio(u, d, "mean"), "_won": won, "_up": up}


def leaks(ps: List[Pos], fees: Dict[str, Any], luck_: Dict[str, Any], stakes_: Dict[str, Any], cash: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The five patterns that cost most. They overlap (a live parlay is in two of them), so the dollars do not add up."""
    done = [p for p in ps if p["pnl"] is not None]
    lost = lambda g: -sum(p["pnl"] for p in g)
    money = lambda v: f"${abs(v):,.0f}"
    out: List[Dict[str, Any]] = []

    def add(key: str, name: str, cost: float, n: int, evidence: str, rule: str) -> None:
        if cost > 0.005 and n:
            out.append({"key": key, "name": name, "cost": cost, "n": n, "evidence": evidence, "rule": rule})

    def group(key: str, name: str, test: Callable[[Pos], Any], what: str, rule: str) -> None:
        g = [p for p in done if test(p)]
        if g:
            add(key, name, lost(g), len(g), f"{len(g):,} of {len(done):,} bets {what}; they lost {money(lost(g))} on {money(sum(p['stake'] for p in g))} staked.", rule)

    parlay, par = [p for p in done if p["market_type"] == "parlay"], next((r for r in luck_["by_type"] if r["key"] == "parlay"), None)
    add("parlays", "Parlays", lost(parlay), len(parlay), f"{len(parlay):,} of {len(done):,} bets were parlays." + (f" Of the {par['n']} held to the result, {par['win_rate']:.1%} paid; the prices needed {par['price_needed']:.1%}." if par else ""), "No parlays.")

    def oversized(key: str, name: str, g: List[Pos], base: Optional[float], times: Optional[float], when: str, base_is: str) -> None:
        big = [p for p in g if p["pnl"] is not None and base and p["stake"] > base]
        if base and times and times >= 1.25:                    # less than that is not a habit
            add(key, name, -sum(p["pnl"] * (1 - base / p["stake"]) for p in big), len(big), f"{when} {times:.1f} times {base_is} ({money(base)}). This is the loss on the part above that.", "Same stake whatever the last result was.")

    oversized("after_win", "Bigger Stakes After A Win", stakes_["_won"], stakes_["after_loss"]["median"], stakes_["multiple"], "Right after a win your typical stake was", "your typical stake after a loss")
    oversized("up_on_day", "Bigger Stakes While Well Ahead", stakes_["_up"], stakes_["first_of_day"]["median"], stakes_["day_multiple"], f"Once up on the day by more than {WELL_AHEAD} usual first bets, your typical stake was", "your usual first bet")
    if {"after_win", "up_on_day"} <= {x["key"] for x in out}:          # the same habit seen twice: the dearer view stands
        out.remove(min((x for x in out if x["key"] in ("after_win", "up_on_day")), key=lambda x: x["cost"]))
    days = _per_day(done)
    busy = [p for g in days.values() if len(g) > 10 for p in g]
    calm = [p for g in days.values() if len(g) <= 2 for p in g]
    if busy:
        add("busy_days", "Days With More Than Ten Bets", lost(busy), len(busy), f"{sum(1 for g in days.values() if len(g) > 10)} days held {len(busy):,} bets and lost {money(lost(busy))}; days with one or two bets made {'a loss of ' if lost(calm) > 0 else ''}{money(lost(calm))}.", f"Stop at {PER_DAY} bets a day.")
    top_ups: Dict[Any, int] = defaultdict(int)
    for c in cash:
        if c["kind"] == "deposit" and _when(c["ts"]):
            top_ups[_day(_when(c["ts"]))] += 1
    again = {d for d, n in top_ups.items() if n >= 2}
    group("deposits", "Days With Two Or More Deposits", lambda p: p["venue"] == "kalshi" and _when(p["first_ts"]) and _bet_day(p) in again, f"were opened on the {len(again)} days with two or more deposits", "One deposit a day, decided before the first bet.")
    group("after_start", "Bets After The Start", lambda p: p["live"], "were opened after the game began", "No entries after the start.")
    exits = [p for p in done if p["sold"] and p["payout"] is not None]
    gave = sum(q * (p["payout"] - price) + fee for p in exits for _, q, price, fee in p["closes"])
    add("early_exits", "Early Exits", gave, len(exits), f"{len(exits):,} bets were sold before the result. Held, the same contracts would have paid {money(gave)} more, second fee included.", "Hold to the result unless the price passes your fair value.")
    group("longshots", "Longshots Under 20¢", lambda p: p["market_type"] != "parlay" and p["entry"] < 0.20, "were single markets bought under 20¢", "No entries under 20¢.")
    group("late_night", "Midnight To 6 AM", lambda p: _when(p["first_ts"]) and _et(_when(p["first_ts"])).hour < 6, "were opened between midnight and 6 AM Eastern", "No bets after midnight.")
    group("short_markets", "Markets Outside Sport", lambda p: p["sport"] in ("crypto", "not sport"), "were on markets outside sport, such as 15-minute Bitcoin", "Sports markets only.")
    total = fees["taker_fills"] + fees["maker_fills"]
    if total:
        add("taker", "Paying The Taker Fee", fees["saved"], fees["taker_fills"], f"{fees['taker_fills']:,} of {total:,} fills crossed the spread. Resting orders would have cost at most {money(fees['as_maker'])} in fees instead of {money(fees['paid'])}; some would not have filled.", "Post a limit order first.")
    return sorted(out, key=lambda x: -x["cost"])[:5]


# ------------------------------------------------------------------ the whole card
def card(store: Any, settings: Any, balance: Optional[float] = None, demo: bool = False, venue: Optional[str] = None) -> Dict[str, Any]:
    """Everything on the Report Card, from stored rows alone. `venue` reads one venue's trades on their own."""
    fills, markets = th.fills(store, demo), th.markets(store)
    every = positions(fills, markets)
    fills, ps = [f for f in fills if venue in (None, f["venue"])], [p for p in every if venue in (None, p["venue"])]
    cash = [c for c in th.cash(store, demo) if venue in (None, c["venue"])]
    done = [p for p in ps if p["pnl"] is not None]
    close, luck_, fees, stakes_ = closing(store, settings, ps), luck(ps), _fees(fills), stakes(ps)
    dates = [f["ts"] for f in fills if f["ts"]]
    venues = [{"key": v, "name": VENUE[v], "bets": len(g), "pnl": sum(p["pnl"] for p in g if p["pnl"] is not None)} for v in VENUE for g in [[p for p in every if p["venue"] == v]] if g]
    return {"is_demo": bool(demo and fills), "venue": venue,
            "totals": {"bets": len(ps), "known": len(done), "unknown": len(ps) - len(done), "fills": len(fills), "pnl": sum(p["pnl"] for p in done) if done else None, "staked": sum(p["stake"] for p in done),
                       "first": min(dates) if dates else None, "last": max(dates) if dates else None, "venues": venues},
            "cash": cash_check(store, balance, demo) if cash else None, "closing": close, "tables": _tables(ps, fills), "fees": fees, "luck": luck_, "how_long": _how_long(ps, close["venue"]), "what_if": what_if(ps),
            "stakes": {k: v for k, v in stakes_.items() if not k.startswith("_")}, "leaks": leaks(ps, fees, luck_, stakes_, cash),
            "fetch": {"waiting": sum(1 for k in {f["market_id"] for f in fills} if not markets[k]["fetched_at"]), "allowed": sources.direct_venue_allowed(settings), "why": None if sources.direct_venue_allowed(settings) else sources.SOURCES["kalshi"].why}}
