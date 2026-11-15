"""3. What it costs, with no surprises.

Iridium itself is free in the beta: no subscription, no card on file. The only thing that can cost money is the odds feed,
and only if the user chooses a paid plan with The Odds API. Its free plan is 500 credits a month. This module turns the scan
estimate the engine already makes (engine.scan.estimate_credits: arithmetic over the saved settings, no request to anyone)
into the three things a new user needs to know before going live:

  * what one scan of their leagues costs,
  * how many scans the free 500 covers in a month,
  * whether the next scan would run past what is left, so the dashboard can say so BEFORE it starts.

Nothing here makes a network request or spends a credit.
"""
from typing import Any, Dict, List, Optional

FREE_TIER = 500          # The Odds API's free plan, credits a month (docs/DATA_SOURCES.md)
PRICE = {"iridium": "free in the beta", "subscription": False, "card_on_file": False}


def _int(v: Any) -> Optional[int]:
    try:
        return int(float(v)) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def plan(settings: Any, store: Any, sports: Optional[List[str]] = None) -> Dict[str, Any]:
    """The cost picture for a LIVE scan of `sports` (default: the saved scan scope), whatever mode the desk is in now."""
    from ..engine import scan as scan_mod
    est = scan_mod.estimate_credits(scan_mod.apply_user_settings(settings, store), store, sports, "live")
    per = int(est.get("total") or 0)
    remaining = _int(est.get("remaining"))
    used = _int(store.meta_get("odds_api_used")) if store else None
    reserve = float(est.get("reserve") or 0)
    free_scans = (FREE_TIER // per) if per > 0 else None
    # the plan looks like the free one when everything this month adds up to no more than 500
    free_plan = None if (used is None or remaining is None) else (used + remaining) <= FREE_TIER
    short = remaining is not None and per > remaining                                   # this scan needs more than is left
    under_reserve = remaining is not None and not short and (remaining - per) < reserve   # it fits, but breaks the reserve
    auto_min = float(getattr(settings, "auto_rescan_min", 0) or 0)
    auto = None
    if auto_min > 0 and per > 0:
        monthly = int(per * (30 * 24 * 60) / auto_min)
        auto = {"every_min": auto_min, "monthly_up_to": monthly, "over_free_tier": monthly > FREE_TIER}
    return {"price": PRICE, "free_tier": FREE_TIER, "per_scan": per, "leagues": est.get("n_leagues"), "regions": len(est.get("regions") or []), "markets": len(est.get("markets") or []),
            "free_scans_per_month": free_scans, "free_scans_per_week": ((free_scans * 7) // 30 if free_scans is not None else None),
            "used": used, "remaining": remaining, "reserve": reserve, "free_plan": free_plan,
            "short": short, "under_reserve": under_reserve, "warn": short or under_reserve, "automation": auto}


def register(app: Any) -> None:
    @app.route("GET", "/api/cost")
    def cost(params, q, body):
        """What a live scan costs and what the free plan covers. Arithmetic only: no credits are spent to answer this."""
        from ..config import ALL_SPORTS
        sp = [s for s in str(q.get("sports") or "").split(",") if s in ALL_SPORTS] or None
        return plan(app.settings, app.store, sp)
