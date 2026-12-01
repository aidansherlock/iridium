"""Player props: the routes and status fields added by the props build (docs/CHANGES.md, Round 17). The logic lives in
engine/propcredits.py (credits) and, from later phases, the prop pipeline; this module only serves it.

  GET /api/prop-credits     today's prop spend against PROP_DAILY_CREDITS, and estimated against actual on recent calls
"""
from typing import Any, Dict


def status(app: Any) -> Dict[str, Any]:
    from ..engine import propcredits as pc
    from ..stats.windows import DEFAULT_PROP_MARKETS
    s = app.settings
    n = len(pc.regions(s))
    return {"props": {"regions": pc.regions(s), "daily_budget": float(getattr(s, "prop_daily_credits", 0) or 0), "spent_today": pc.spent_today(app.store),
                      "click_cost": {sport: len(keys) * n for sport, keys in DEFAULT_PROP_MARKETS.items() if keys}}}


def register(app: Any) -> None:
    @app.route("GET", "/api/prop-credits")
    def budget(params, q, body):
        from ..engine import propcredits as pc
        return pc.summary(app.store, app.settings)
