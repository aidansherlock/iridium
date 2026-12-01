"""
The credit planner for player-prop calls. EVERY prop fetch goes through it, a click or an automated sweep, so no
feature can spend Odds API credits without a budget.

  cost of one call   = markets x regions for one game (the provider bills the markets it returns, so this is the ceiling)
  plan()             which games and markets fit, in this order: the nearest start first; inside a game, the markets
                     that also trade at a venue (Kalshi / Polymarket) first, then the rest. No request is made.
  it refuses when    the plan would leave fewer than CREDITS_RESERVE credits, or (automated sweeps) when today's prop
                     spend would pass PROP_DAILY_CREDITS. PROP_DAILY_CREDITS=0, the default, means automated sweeps
                     are OFF. A person may go below the reserve knowingly (force); automation never can.
  sweep()            runs a plan, and writes estimated against actual credits per call (actual = x-requests-last,
                     else the change in x-requests-used) to the `meta` table, where Settings and Data Health read it.

Demo events and a build with no key plan nothing and make no call.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Callable, Dict, Iterable, List, Optional

from ..config import Settings
from ..data.store import Store
from ..models import Event, utcnow

# "DFS only" keys: indicative prices from pick'em apps. Left out of every sweep unless asked for by name.
DFS_ONLY = {"player_fantasy_points", "player_fantasy_points_alternate", "player_faceoffs_won", "player_faceoffs_won_alternate", "player_time_on_ice",
            "player_time_on_ice_alternate", "batter_fantasy_score", "batter_fantasy_score_alternate"}
# market keys with a contract at a prediction-market venue: fetched first, because that is where a second, independent price exists
VENUE_COUNTERPART = {
    "player_anytime_td", "player_1st_td", "player_tds_over", "player_pass_yds", "player_pass_tds", "player_pass_attempts", "player_pass_completions", "player_pass_interceptions",
    "player_rush_yds", "player_rush_attempts", "player_reception_yds", "player_receptions", "player_sacks", "player_tackles_assists",
    "player_points", "player_rebounds", "player_assists", "player_threes", "player_steals", "player_blocks", "player_points_rebounds_assists", "player_first_basket", "player_triple_double",
    "player_goal_scorer_anytime", "player_goal_scorer_first", "player_total_saves",
    "batter_hits", "batter_total_bases", "batter_home_runs", "pitcher_strikeouts"}
LOG_KEY, LOG_KEEP = "prop_credits_log", 100


def regions(settings: Settings) -> List[str]:
    return [r.strip() for r in str(getattr(settings, "prop_regions", "us,us_ex")).split(",") if r.strip()]


def sweep_markets(settings: Settings, sport: str, markets: Optional[Iterable[str]] = None, include_dfs: bool = False) -> List[str]:
    """The market keys a sweep asks for, venue-counterpart keys first. Source: the list given, else PROP_SWEEP_MARKETS_<SPORT>
    from the environment, else the defaults in stats/windows.py. DFS-only keys are dropped unless include_dfs."""
    if markets is None:
        env = os.getenv(f"PROP_SWEEP_MARKETS_{sport.upper()}")
        if env:
            markets = [m.strip() for m in env.split(",") if m.strip()]
        else:
            from ..stats.windows import PROP_SWEEP_MARKETS
            markets = PROP_SWEEP_MARKETS.get(sport, [])
    seen: List[str] = []
    for m in markets:
        if m not in seen and (include_dfs or m not in DFS_ONLY):
            seen.append(m)
    return [m for m in seen if m in VENUE_COUNTERPART] + [m for m in seen if m not in VENUE_COUNTERPART]


def offered_keys(listing: Dict[str, Any]) -> set:
    """Market keys at least one book offers for a game, from the event-markets endpoint's answer."""
    return {m.get("key") for b in (listing or {}).get("bookmakers") or [] for m in b.get("markets") or [] if m.get("key")}


def _day(now: datetime) -> str:
    return now.strftime("%Y-%m-%d")


def spent_today(store: Store, now: Optional[datetime] = None) -> int:
    return int(float(store.meta_get(f"prop_credits_spent:{_day(now or utcnow())}") or 0))


def log(store: Store) -> List[Dict[str, Any]]:
    try:
        return list(json.loads(store.meta_get(LOG_KEY) or "[]"))
    except (TypeError, json.JSONDecodeError):
        return []


def _remaining(store: Store) -> Optional[int]:
    rem = store.meta_get("odds_api_remaining")
    try:
        return int(float(rem)) if rem not in (None, "") else None
    except ValueError:
        return None


def plan(settings: Settings, store: Store, events: Iterable[Event], markets: Optional[Dict[str, List[str]]] = None, now: Optional[datetime] = None, automated: bool = True,
         force: bool = False, available: Optional[Dict[str, set]] = None, include_dfs: bool = False) -> Dict[str, Any]:
    """What to fetch and what it will cost. `markets` = {sport: keys} to override the sweep lists; `available` =
    {event_id: keys some book offers} (from the event-markets endpoint) so keys nobody offers are not paid for."""
    now = now or utcnow()
    regs = regions(settings)
    remaining, reserve = _remaining(store), float(getattr(settings, "credits_reserve", 0) or 0)
    daily = float(getattr(settings, "prop_daily_credits", 0) or 0)
    spent = spent_today(store, now)
    out: Dict[str, Any] = {"automated": automated, "regions": regs, "calls": [], "skipped": [], "dropped": [], "estimate": 0, "remaining": remaining, "reserve": reserve,
                           "after": remaining, "daily_budget": daily, "spent_today": spent, "allowed": True, "reason": ""}
    live = [e for e in events if e.environment == "live"] if settings.live_possible else []
    if not live:
        out.update(allowed=False, reason="demo data or no API key: nothing to fetch")
        return out
    if automated and daily <= 0:
        out.update(allowed=False, reason="automated prop sweeps are off (PROP_DAILY_CREDITS=0); a click on one game still works")
        return out
    left = (daily - spent) if automated else float("inf")
    full = False
    for e in sorted(live, key=lambda e: (e.commence, e.id)):
        if automated and e.commence <= now:
            out["skipped"].append({"event_id": e.id, "reason": "already started"})
            continue
        keys = sweep_markets(settings, e.sport, (markets or {}).get(e.sport), include_dfs)
        if available is not None and e.id in available:
            for m in keys:
                if m not in available[e.id]:
                    out["dropped"].append({"event_id": e.id, "market": m, "reason": "no book offers it for this game"})
            keys = [m for m in keys if m in available[e.id]]
        fit = keys if not full else []
        if not full and len(keys) * len(regs) > left:
            fit = keys[:int(left // len(regs))]          # the nearest game that does not fit whole takes what is left, venue markets first
            full = True
        if not fit:
            if keys:
                out["skipped"].append({"event_id": e.id, "reason": "daily prop budget"})
            continue
        cost = len(fit) * len(regs)
        left -= cost
        out["calls"].append({"event_id": e.id, "sport": e.sport, "league": e.league, "commence": e.commence.isoformat(), "markets": fit, "regions": regs, "cost": cost})
        if len(fit) < len(keys):
            out["skipped"].append({"event_id": e.id, "reason": "daily prop budget", "markets_left_out": keys[len(fit):]})
    out["estimate"] = sum(c["cost"] for c in out["calls"])
    out["after"] = (remaining - out["estimate"]) if remaining is not None else None
    if not out["calls"]:
        out.update(allowed=False, reason="today's prop budget is spent" if automated and spent >= daily else "nothing to fetch")
    elif remaining is not None and (remaining - out["estimate"]) < reserve and not (force and not automated):
        out.update(allowed=False, reason=f"would leave {remaining - out['estimate']} credits, under the reserve of {reserve:g} (CREDITS_RESERVE)")
    return out


def record(store: Store, now: datetime, event_id: str, n_markets: int, n_regions: int, estimated: int, actual: int, automated: bool) -> None:
    rows = log(store)
    rows.append({"ts": now.isoformat(), "event_id": event_id, "markets": n_markets, "regions": n_regions, "estimated": estimated, "actual": actual, "automated": automated})
    store.meta_set(LOG_KEY, json.dumps(rows[-LOG_KEEP:]))
    store.meta_set(f"prop_credits_spent:{_day(now)}", str(spent_today(store, now) + actual))


def sweep(store: Store, settings: Settings, events: Iterable[Event], api: Any, markets: Optional[Dict[str, List[str]]] = None, now: Optional[datetime] = None,
          automated: bool = True, force: bool = False, available: Optional[Dict[str, set]] = None, fetch_only: bool = False,
          ingest: Optional[Callable[[Event, Dict[str, Any], datetime, str], Any]] = None) -> Dict[str, Any]:
    """Run a plan. Each call is re-checked against the budget and the reserve with the credits ACTUALLY spent so far, so a
    provider that bills differently from the estimate still cannot push a sweep past either limit."""
    fixed_clock = now is not None                 # a replay or a test passes its own clock; live reads the wall clock per call
    now = now or utcnow()
    events = list(events)
    p = plan(settings, store, events, markets, now, automated, force, available)
    out: Dict[str, Any] = {"plan": p, "actual": 0, "payloads": [], "errors": [], "sweep_id": now.strftime("%Y%m%dT%H%M%S")}
    if not p["allowed"]:
        return out
    by_id = {e.id: e for e in events}
    daily, reserve = p["daily_budget"], p["reserve"]
    for call in p["calls"]:
        rem = _remaining(store)
        if automated and spent_today(store, now) + call["cost"] > daily:
            out["errors"].append({"event_id": call["event_id"], "error": "stopped: the daily prop budget would be passed"})
            break
        if rem is not None and rem - call["cost"] < reserve and not (force and not automated):
            out["errors"].append({"event_id": call["event_id"], "error": "stopped: the credit reserve would be crossed"})
            break
        used_before = api.used
        try:
            data = api.event_props(call["league"], call["event_id"], ",".join(call["markets"]), ",".join(call["regions"]))
        except Exception as e:                                # noqa: BLE001  one game failing does not stop the rest
            from .diagnostics import redact
            out["errors"].append({"event_id": call["event_id"], "error": redact(str(e))[:200]})
            continue
        last = getattr(api, "last_cost", None)
        actual = last if last is not None else ((api.used - used_before) if (api.used is not None and used_before is not None) else call["cost"])
        record(store, now, call["event_id"], len(call["markets"]), len(call["regions"]), call["cost"], int(actual), automated)
        if api.remaining is not None:
            store.meta_set("odds_api_remaining", str(api.remaining))          # the next plan reads the provider's own count
        if api.used is not None:
            store.meta_set("odds_api_used", str(api.used))
        out["actual"] += int(actual)
        captured = now if fixed_clock else utcnow()
        out["payloads"].append({"event_id": call["event_id"], "data": data, "captured": captured, "estimated": call["cost"], "actual": int(actual)})
        if ingest is not None and not fetch_only:
            ingest(by_id[call["event_id"]], data, captured, out["sweep_id"])
    return out


def summary(store: Store, settings: Settings, now: Optional[datetime] = None) -> Dict[str, Any]:
    """For Settings and Data Health: today's prop spend against the budget, and estimated against actual on recent calls."""
    rows = log(store)
    est, act = sum(r["estimated"] for r in rows), sum(r["actual"] for r in rows)
    return {"daily_budget": float(getattr(settings, "prop_daily_credits", 0) or 0), "spent_today": spent_today(store, now), "regions": regions(settings),
            "automated": float(getattr(settings, "prop_daily_credits", 0) or 0) > 0, "sweep_min": float(getattr(settings, "prop_sweep_min", 0) or 0),
            "calls_logged": len(rows), "estimated": est, "actual": act, "last": rows[-1] if rows else None,
            "per_game": {s: len(sweep_markets(settings, s)) * len(regions(settings)) for s in ("nfl", "nba", "nhl", "mlb")}}
