"""Session Guard: the user's own rules, read against the day so far. It advises; it never places, changes or cancels anything.

day()        the day as it stands: bets, money risked, result, deposits, the last result, the usual stake. 6 AM to 6 AM Eastern.
evaluate()   which rules that day trips, alone or with a bet about to be written down. The only place a rule is decided: the ticket,
             the board, the alert, the bet form, the Report Card's what-if table and the weekly mirror all ask it.
replay()     the same question, asked of every bet in a history, with only what was known at that moment.
log()        what the user did and why. Rows are sealed.
mirror()     the week on one screen: what was stopped, what the overrides did, the closing prices, the dearest pattern.

Every rule is the user's to change. Going past one, or loosening one, takes a typed reason."""
from __future__ import annotations

import json
import math
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import parse_iso, utcnow
from . import reportcard, ticket
from . import tradehistory as th
from .propgrade import eastern_offset

RULES = {"budget": "Bet Budget", "win": "Win Cool-Off", "loss": "Loss Stop", "size": "Size Jump", "live": "After The Start", "hours": "Late Hours",
         "parlays": "Parlays", "short": "Short Crypto Markets", "redeposit": "Second Deposit"}
DEFAULTS: Dict[str, Any] = {"budget": 3, "win_pct": 0.05, "win_minutes": 60, "loss_pct": 0.05, "size_multiple": 2.0, "live": False, "hours_from": 6, "hours_to": 24,
                            "parlays": False, "short": False, "redeposit": True, "mirror_push": False}
LIMITS = {"budget": (1, 50), "win_pct": (0.001, 1.0), "win_minutes": (1, 1440), "loss_pct": (0.001, 1.0), "size_multiple": (1.0, 100.0), "hours_from": (0, 23), "hours_to": (1, 24)}
OFF = ("budget", "win_pct", "loss_pct", "size_multiple")          # a rule with a number is switched off by clearing it
LIVE_RECORD = 50                                                  # ponytail: stated, not fitted: settled bets after a start before the live switch counts
USUAL_DAYS, USUAL_BETS, WEEK = 30, 5, timedelta(days=7)
ACTIONS = ("took", "posted", "skipped", "stopped", "blocked", "deposit", "rules")
Bet = Dict[str, Any]
_histories: Dict[Any, List[Dict[str, Any]]] = {}


def _money(v: float) -> str:
    return f"${abs(v):,.2f}"


def _clock(t: datetime) -> str:
    return (t + eastern_offset(t)).strftime("%I:%M %p").lstrip("0") + " Eastern"


def _open_hours(start: int, end: int) -> set:
    return set(range(start, end)) if start < end else set(range(start, 24)) | set(range(0, end))


# ------------------------------------------------------------------ the day, and the rules read against it
def day(bets: Sequence[Bet], cash: Iterable[Dict[str, Any]], now: datetime, bank: Optional[float]) -> Dict[str, Any]:
    """The betting day at `now`, from bets in the order they were opened. A result that had not landed by `now` is not known."""
    start = ticket._day_start(now)
    back, usual, today, landed, live = now - timedelta(days=USUAL_DAYS), [], [], [], 0
    for b in bets:
        if b["at"] >= back and b["stake"] is not None:
            usual.append(b["stake"])
        if b["at"] >= start:
            today.append(b)
        if b["pnl"] is not None and b["resolved"] is not None and b["resolved"] <= now:
            live += bool(b["live"])
            if b["resolved"] >= start:
                landed.append(b)
    landed.sort(key=lambda b: b["resolved"])
    total = low = 0.0
    for b in landed:
        total += b["pnl"]
        low = min(low, total)
    risked = sum(b["stake"] or 0.0 for b in today)
    paid_in = [c for c in cash if start <= c["at"] <= now]
    return {"as_of": now.isoformat(), "bankroll": bank, "bets": len(today), "risked": round(risked, 2), "result": round(total, 2), "low": round(low, 2), "results": len(landed),
            "since_result": int((now - landed[-1]["resolved"]).total_seconds() // 60) if landed else None, "wins": [(b["resolved"], b["pnl"]) for b in landed if b["pnl"] > 0],
            "deposits": len(paid_in), "deposited": round(sum(c["amount"] or 0.0 for c in paid_in), 2), "hour": (now + eastern_offset(now)).hour,
            "side_share": sum(b["stake"] or 0.0 for b in today if b["kind"] == "parlay" or b["outside"]) / risked if risked else None,
            "usual": median(usual) if len(usual) >= USUAL_BETS else None, "live_record": live}


def evaluate(state: Dict[str, Any], rules: Dict[str, Any], entry: Optional[Bet] = None) -> List[Dict[str, Any]]:
    """The rules this day trips. Without `entry`, only those that close the day to any new ticket."""
    out: List[Dict[str, Any]] = []
    now, bank = parse_iso(state["as_of"]), state["bankroll"]

    def trip(rule: str, text: str, **more: Any) -> None:
        out.append({"rule": rule, "name": RULES[rule], "text": text, **more})

    if rules["budget"] is not None and state["bets"] >= rules["budget"]:
        trip("budget", f"This would be bet {state['bets'] + 1} today. Your budget is {rules['budget']}.")
    if rules["win_pct"] is not None and bank:
        wait = timedelta(minutes=rules["win_minutes"])
        big = [(at, pnl) for at, pnl in state["wins"] if pnl > rules["win_pct"] * bank and now < at + wait]
        if big:
            trip("win", f"A {_money(big[-1][1])} win just landed. New tickets open again at {_clock(big[-1][0] + wait)}.", until=(big[-1][0] + wait).isoformat())
    if rules["loss_pct"] is not None and bank and state["low"] <= -rules["loss_pct"] * bank:
        trip("loss", f"The day went {_money(state['low'])} down, past your {rules['loss_pct']:.0%} stop. Tickets open again at 6 AM Eastern.")
    if state["hour"] is not None and state["hour"] not in _open_hours(rules["hours_from"], rules["hours_to"]):
        trip("hours", "It is outside your hours, so tickets are for research only.")
    if rules["redeposit"] and state["deposits"] >= 2:
        trip("redeposit", f"{state['deposits']} deposits today. Tickets open again at 6 AM Eastern.")
    if entry is None:
        return out
    if rules["size_multiple"] is not None and state["usual"] and entry["stake"] is not None and entry["stake"] > rules["size_multiple"] * state["usual"]:
        trip("size", f"This stake is {entry['stake'] / state['usual']:.1f} times your usual {_money(state['usual'])}.")
    if entry["live"] and not (rules["live"] and state["live_record"] >= LIVE_RECORD):
        trip("live", "The game has started." if not rules["live"] else f"The game has started, and your live record holds {state['live_record']} of the {LIVE_RECORD} settled bets it needs.")
    if entry["kind"] == "parlay" and not rules["parlays"]:
        trip("parlays", "Parlays are off in Session Guard.")
    if entry["short"] and not rules["short"]:
        trip("short", "Crypto markets under an hour are off in Session Guard.")
    return out


def unknown(state: Dict[str, Any], rules: Dict[str, Any]) -> List[Dict[str, str]]:
    """The rules that are on and cannot be worked out, each with what is missing."""
    out = [{"rule": r, "name": RULES[r], "text": "Needs your bankroll."} for r, on in (("win", rules["win_pct"]), ("loss", rules["loss_pct"])) if on is not None and not state["bankroll"]]
    if rules["size_multiple"] is not None and state["usual"] is None:
        out.append({"rule": "size", "name": RULES["size"], "text": f"Needs {USUAL_BETS} bets in the last {USUAL_DAYS} days."})
    return out


# ------------------------------------------------------------------ the user's rules
def rules(store: Any) -> Dict[str, Any]:
    saved = json.loads(store.meta_get("guard_rules") or "{}")
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def typed(reason: Any) -> str:
    """A reason someone typed, or "" when there is none worth keeping."""
    text = " ".join(str(reason or "").split())[:300]
    return text if sum(ch.isalnum() for ch in text) >= 3 else ""


def _clean(key: str, v: Any) -> Any:
    if key not in DEFAULTS:
        raise ValueError(f"There is no rule called {key}.")
    if isinstance(DEFAULTS[key], bool):
        if not isinstance(v, bool):
            raise ValueError(f"{key} is on or off.")
        return v
    if v is None and key in OFF:
        return None
    lo, hi = LIMITS[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"{key} must be between {lo:g} and {hi:g}.")
    return int(v) if isinstance(DEFAULTS[key], int) else float(v)


def _looser(old: Dict[str, Any], new: Dict[str, Any]) -> List[str]:
    top = lambda v: math.inf if v is None else v
    out = [k for k in OFF if top(new[k]) > top(old[k])] + [k for k in ("live", "parlays", "short") if new[k] and not old[k]]
    if new["win_minutes"] < old["win_minutes"]:
        out.append("win_minutes")
    if old["redeposit"] and not new["redeposit"]:
        out.append("redeposit")
    if _open_hours(new["hours_from"], new["hours_to"]) - _open_hours(old["hours_from"], old["hours_to"]):
        out.append("hours")
    return out


def save_rules(store: Any, patch: Dict[str, Any], reason: str = "", environment: str = "live") -> Dict[str, Any]:
    old = rules(store)
    new = {**old, **{k: _clean(k, v) for k, v in patch.items()}}
    if new["hours_from"] == new["hours_to"]:
        raise ValueError("The first and last hour cannot be the same.")
    changed = [k for k in DEFAULTS if new[k] != old[k]]
    if not changed:
        return new
    why = typed(reason)
    if _looser(old, new) and not why:
        raise ValueError("Loosening a rule takes a typed reason.")
    log(store, environment, "rules", changed, why, detail={"from": {k: old[k] for k in changed}, "to": {k: new[k] for k in changed}})
    store.meta_set("guard_rules", json.dumps(new))
    return new


# ------------------------------------------------------------------ the log
def log(store: Any, environment: str, action: str, tripped: Sequence[str] = (), reason: str = "", amount: Optional[float] = None, ticket_id: Optional[int] = None,
        journal_id: Optional[int] = None, detail: Optional[Dict[str, Any]] = None) -> None:
    if action not in ACTIONS:
        raise ValueError(action)
    store.execute("INSERT INTO guard_log(at,environment,action,rules,reason,amount,ticket_id,journal_id,detail) VALUES(?,?,?,?,?,?,?,?,?)",
                  (utcnow().isoformat(), environment, action, json.dumps(list(tripped)), typed(reason), amount, ticket_id, journal_id, json.dumps(detail) if detail else None))


def ticket_of(store: Any, environment: str, selection_key: Any) -> Optional[int]:
    r = store.query("SELECT id FROM tickets WHERE environment=? AND selection_key=? ORDER BY id DESC LIMIT 1", (environment, str(selection_key or "")))
    return int(r[0]["id"]) if r else None


# ------------------------------------------------------------------ the user's bets, from the journal and the imports
def from_position(p: Dict[str, Any]) -> Bet:
    return {"at": reportcard._when(p["first_ts"]), "stake": p["stake"], "pnl": p["pnl"], "resolved": p["resolved"], "kind": p["market_type"], "outside": p["sport"] in ("crypto", "not sport"),
            "short": p["sport"] == "crypto" and p["market_type"] == "under an hour", "live": p["live"], "start": p["start"]}


def _history(store: Any, demo: bool) -> List[Dict[str, Any]]:
    """The imported trades as bets, worked out again only when a file or a result has been added."""
    mark = (str(store.path), demo, *(tuple(r) for q in ("SELECT COUNT(*), MAX(rowid) FROM trade_fills", "SELECT COUNT(*), COUNT(payout_yes), COUNT(start_ts), MAX(fetched_at) FROM trade_markets") for r in store.query(q)))
    if mark not in _histories:
        _histories.clear()
        _histories[mark] = [p for p in reportcard.positions(th.fills(store, demo), th.markets(store)) if reportcard._when(p["first_ts"])]
    return _histories[mark]


def own_bets(store: Any, environment: str) -> List[Bet]:
    """Every bet this user is known to have made, once each, in order. A journal bet at a venue whose trades were imported past that
    moment is the same bet as one of those trades, so the import stands for it."""
    from ..journal import Journal
    from .presentation import FLAG
    Journal(store)                                                                                  # makes its table on a desk that has never opened one
    history = _history(store, environment == "demo")
    read_to = {r["venue"]: parse_iso(r["t"]) for r in store.query("SELECT venue, MAX(ts) AS t FROM trade_fills WHERE is_demo=? GROUP BY venue", (int(environment == "demo"),)) if r["t"]}
    out = [from_position(p) for p in history]
    utc = lambda v: (lambda t: t if t.tzinfo else t.replace(tzinfo=timezone.utc))(parse_iso(v)) if v else None
    for r in store.query("SELECT placed_at, created, placed_on, commence, stake, profit, settled_at, market, venue, flags FROM journal WHERE environment=? AND COALESCE(entry_kind,'bet')='bet' AND stake>0", (environment,)):
        at = utc(r["placed_at"] or r["created"])
        if at is None or FLAG in json.loads(r["flags"] or "[]") or (r["venue"] in read_to and at <= read_to[r["venue"]]):
            continue
        later = bool(r["placed_on"]) and r["placed_on"] < reportcard._day(at).isoformat()          # written down on a later day: its hour is not known
        if later:
            at = utc(r["placed_on"] + "T17:00:00")
        start = utc(r["commence"])
        out.append({"at": at, "stake": float(r["stake"]), "pnl": r["profit"], "resolved": utc(r["settled_at"]), "kind": r["market"], "outside": False, "short": False,
                    "live": at >= start if start and at and not later else None, "start": start})
    return sorted(out, key=lambda b: b["at"])


def deposits(store: Any, environment: str) -> List[Dict[str, Any]]:
    """Typed and imported deposits. The same one may be in both lists, so each betting day takes the longer list."""
    entered = [{"at": parse_iso(r["at"]), "amount": r["amount"]} for r in store.query("SELECT at, amount FROM guard_log WHERE action='deposit' AND environment=?", (environment,))]
    imported = [{"at": parse_iso(c["ts"]), "amount": c["amount"]} for c in th.cash(store, environment == "demo") if c["kind"] == "deposit" and c["ts"]]
    by_day: Dict[datetime, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = {}
    for which, cash in enumerate((imported, entered)):
        for c in cash:
            by_day.setdefault(ticket._day_start(c["at"]), ([], []))[which].append(c)
    return [c for both in by_day.values() for c in max(both, key=len)]


def today(store: Any, environment: str, now: Optional[datetime] = None, bank: Optional[float] = None) -> Dict[str, Any]:
    now = now or utcnow()
    state = day([b for b in own_bets(store, environment) if b["at"] <= now], deposits(store, environment), now, bank)
    if environment == "demo":
        state["hour"] = None                                                                        # the sample desk's clock is made up
    return state


def closed(store: Any, settings: Any, environment: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Why no ticket is open right now; empty when the day is open."""
    now = now or utcnow()
    return evaluate(today(store, environment, now, ticket.day_bankroll(store, settings, environment, now)["amount"]), rules(store))


def apply(t: Dict[str, Any], trips: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A ticket on a closed day suggests nothing and says why."""
    t["guard"] = trips
    if trips and t["stake"]["amount"] > 0:
        t["stake"].update(amount=0.0, pct=None, note=trips[0]["text"])
    return t


def is_new_bet(entry: Dict[str, Any], environment: str, now: datetime) -> bool:
    """A bet being placed now, as opposed to a saved selection or an old one being written down."""
    return (environment in ("live", "demo") and str(entry.get("entry_kind") or "bet") == "bet" and str(entry.get("result") or "PENDING").upper() == "PENDING"
            and str(entry.get("placed_on") or "9999") >= reportcard._day(now).isoformat())


def check(store: Any, settings: Any, environment: str, entry: Dict[str, Any], stake: float, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """The rules a bet about to be written down trips, the bet budget with the user's own record on days that went past it."""
    now = now or utcnow()
    event = store.get_event(entry["event_id"]) if entry.get("event_id") else None
    start = event.commence if event is not None else parse_iso(str(entry["commence"])) if entry.get("commence") else None
    bet = {"stake": stake, "kind": str(entry.get("market") or ""), "short": False, "live": None if start is None else now >= (start if start.tzinfo else start.replace(tzinfo=timezone.utc))}
    mine = rules(store)
    out = evaluate(today(store, environment, now, ticket.day_bankroll(store, settings, environment, now)["amount"]), mine, bet)
    for t in out:
        if t["rule"] == "budget":
            t["record"] = busy_days(own_bets(store, environment), mine["budget"])
            if t["record"]["n"]:
                t["text"] += f" On your {t['record']['days']} days past it you {'made' if t['record']['pnl'] >= 0 else 'lost'} {_money(t['record']['pnl'])} over {t['record']['n']} settled bets."
    return out


def busy_days(bets: Sequence[Bet], budget: int) -> Dict[str, Any]:
    by: Dict[Any, List[Bet]] = {}
    for b in bets:
        by.setdefault(reportcard._day(b["at"]), []).append(b)
    busy = [[b for b in g if b["pnl"] is not None] for g in by.values() if len(g) > budget]
    return {"days": len([g for g in busy if g]), "n": sum(map(len, busy)), "pnl": round(sum(b["pnl"] for g in busy for b in g), 2)}


# ------------------------------------------------------------------ the same rules over a history
def verdicts(bets: Sequence[Bet], cash: Sequence[Dict[str, Any]], bank_at: Callable[[int], Optional[float]], since: Optional[datetime] = None) -> List[Tuple[Bet, List[str]]]:
    """Each bet with the default rules it would have tripped, knowing only what was known when it was opened."""
    # ponytail: a bet's stake is its whole position, later adds included; split it by fill if people scale in often. Quadratic, 1 s for 1,000 bets.
    first = 0 if since is None else bisect_left([b["at"] for b in bets], since)
    return [(b, [t["rule"] for t in evaluate(day(bets[:i], cash, b["at"], bank_at(i)), DEFAULTS, b)]) for i, b in enumerate(bets) if i >= first]


def replay(ps: List[Dict[str, Any]], cash: Sequence[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], List[str]]]:
    """A history (reportcard.positions) through the default rules. The bankroll is the balance the cash record implies: money in, less
    money out, plus results before that day. Only Kalshi exports one, so bets elsewhere have none and the two rules that need it stay out."""
    ps = [p for p in ps if reportcard._when(p["first_ts"])]
    bets = [from_position(p) for p in ps]
    rows = [(reportcard._when(c["ts"]), c) for c in cash if c["venue"] == "kalshi" and c["ts"]]
    signed = lambda c: ((c["amount"] or 0.0) - (c["fee"] or 0.0)) if c["kind"] != "withdrawal" else -(c["amount"] or 0.0) - (c["fee"] or 0.0)

    def bank_at(i: int) -> Optional[float]:
        if ps[i]["venue"] != "kalshi" or not rows:
            return None
        at, start = bets[i]["at"], ticket._day_start(bets[i]["at"])
        held = sum(signed(c) for t, c in rows if t <= at) + sum(b["pnl"] for p, b in zip(ps[:i], bets) if p["venue"] == "kalshi" and b["pnl"] is not None and b["resolved"] and b["resolved"] < start)
        return held if held > 0 else None

    paid_in = [{"at": t, "amount": c["amount"]} for t, c in rows if c["kind"] == "deposit"]
    return [(p, v) for p, (_b, v) in zip(ps, verdicts(bets, paid_in, bank_at))]


def record_of(judged: Sequence[Tuple[Dict[str, Any], List[str]]]) -> Dict[str, Any]:
    """What the bets each rule would have stopped went on to do, and what was left."""
    def add(g: List[Dict[str, Any]]) -> Dict[str, Any]:
        done = [b for b in g if b["pnl"] is not None]
        return {"n": len(g), "known": len(done), "pnl": round(sum(b["pnl"] for b in done), 2) if done else None, "staked": round(sum(b["stake"] or 0.0 for b in done), 2)}
    return {"rules": [{"rule": r, "name": name, **add([b for b, v in judged if r in v])} for r, name in RULES.items()], "kept": add([b for b, v in judged if not v]), "all": add([b for b, _ in judged])}


_own: Dict[Any, Dict[str, Any]] = {}


def own_record(store: Any, environment: str) -> Dict[str, Any]:
    """The imported history through the default rules; kept until the history changes."""
    history = _history(store, environment == "demo")
    key = next(iter(_histories))
    if key not in _own:
        _own.clear()
        _own[key] = record_of(replay(history, th.cash(store, environment == "demo")))
    return _own[key]


# ------------------------------------------------------------------ the weekly mirror
def mirror(store: Any, environment: str, now: Optional[datetime] = None, bank: Optional[float] = None) -> Dict[str, Any]:
    now = now or utcnow()
    since = now - WEEK
    bets = [b for b in own_bets(store, environment) if b["at"] <= now]
    did: Dict[int, set] = {}
    for r in store.query("SELECT ticket_id, action FROM guard_log WHERE environment=? AND ticket_id IS NOT NULL", (environment,)):
        did.setdefault(r["ticket_id"], set()).add(r["action"])
    groups: Dict[str, List[Optional[float]]] = {"blocked": [], "skipped": []}
    beat = []
    for t in store.query("SELECT t.id, t.cost, t.stake, t.commence, d.decimal, d.result, d.clv_points, d.close_status FROM tickets t LEFT JOIN decisions d ON d.id=t.decision_id WHERE t.environment=? AND t.created>=?",
                         (environment, since.isoformat())):
        if t["close_status"] == "qualified" and t["clv_points"] is not None and t["decimal"]:
            beat.append(t["clv_points"] + 1.0 / t["decimal"] - t["cost"])
        acts = did.get(t["id"], set())
        kind = None if acts & {"took", "posted"} else "blocked" if acts & {"blocked", "stopped"} else "skipped" if "skipped" in acts or (t["commence"] and parse_iso(t["commence"]) <= now) else None
        if kind:
            groups[kind].append(None if not t["stake"] else {"WIN": t["stake"] * (1.0 / t["cost"] - 1.0), "LOSS": -t["stake"], "PUSH": 0.0, "VOID": 0.0}.get(t["result"]))

    def add(values: Sequence[Optional[float]]) -> Dict[str, Any]:
        known = [v for v in values if v is not None]
        return {"n": len(values), "known": len(known), "pnl": round(sum(known), 2) if known else None}

    over = [r["profit"] for r in store.query("SELECT g.rules, j.profit FROM guard_log g LEFT JOIN journal j ON j.id=g.journal_id WHERE g.environment=? AND g.at>=? AND g.action IN ('took','posted')",
                                             (environment, since.isoformat())) if json.loads(r["rules"]) != []]
    walked = store.query("SELECT COUNT(*) AS n FROM guard_log WHERE environment=? AND at>=? AND action='stopped' AND ticket_id IS NULL", (environment, since.isoformat()))[0]["n"]
    worst = min((r for r in record_of(verdicts(bets, deposits(store, environment), lambda i: bank, since))["rules"] if r["pnl"] is not None and r["pnl"] < 0), key=lambda r: r["pnl"], default=None)
    return {"since": since.isoformat(), "until": now.isoformat(), "bets": sum(1 for b in bets if b["at"] >= since), "blocked": add(groups["blocked"]), "skipped": add(groups["skipped"]), "walked_away": walked,
            "overrides": add(over), "close": {**reportcard.spread(beat), "beat": sum(1 for x in beat if x > 0), "name": "Pinnacle's last no-vig price before the start"}, "pattern": worst}


def mirror_text(m: Dict[str, Any]) -> str:
    """The week for the phone. The message crosses someone else's server, so it holds counts and points, never an amount."""
    c = m["close"]
    return "\n".join([f"{m['bets']} bets this week. {m['blocked']['n']} tickets stopped, {m['skipped']['n']} skipped, {m['overrides']['n']} overrides.",
                      f"{c['beat']} of {c['n']} tickets beat {c['name']}, {100 * c['mean']:+.1f} points on average." if c["n"] else "No ticket has a Pinnacle close yet.",
                      f"Costliest pattern: {m['pattern']['name']}, {m['pattern']['n']} bets." if m["pattern"] else "No losing pattern this week.", "Amounts are on your desk only."])


def push_weekly(store: Any, environment: str, push: Callable[[str, str], Any], now: Optional[datetime] = None) -> bool:
    """Send the mirror when the user asked for it and the last one is a week old."""
    now = now or utcnow()
    last = store.meta_get("guard_mirror_sent")
    if environment != "live" or not rules(store)["mirror_push"] or (last and now - parse_iso(last) < WEEK):
        return False
    store.meta_set("guard_mirror_sent", now.isoformat())
    push("Iridium: your week", mirror_text(mirror(store, environment, now)))
    return True
