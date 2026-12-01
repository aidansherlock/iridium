"""Player props: the routes and status fields added by the props build (docs/CHANGES.md, Round 17). The logic lives in
engine/propcredits.py (credits) and, from later phases, the prop pipeline; this module only serves it.

  GET /api/prop-credits          today's prop spend against PROP_DAILY_CREDITS, and estimated against actual on recent calls
  GET /api/propboard/{event_id}  one game's props for the Research screen: both sides, clocks, fees, rules, hit rates, grades
  GET /api/proprule?id=          the settlement rule behind a price, in plain language
"""
from typing import Any, Dict


def status(app: Any) -> Dict[str, Any]:
    from ..engine import propcredits as pc
    from ..stats.windows import DEFAULT_PROP_MARKETS
    s = app.settings
    n = len(pc.regions(s))
    return {"props": {"regions": pc.regions(s), "daily_budget": float(getattr(s, "prop_daily_credits", 0) or 0), "spent_today": pc.spent_today(app.store),
                      "click_cost": {sport: len(keys) * n for sport, keys in DEFAULT_PROP_MARKETS.items() if keys}}}


def health(store: Any, settings: Any) -> Dict[str, Any]:
    """The prop feed's health for /api/health and the Data Health panel: how old book clocks were when captured (p50 / p90),
    credits estimated against actual, rows the parser dropped by reason, and how many player names are waiting for a link."""
    import json
    from ..data.players import Crosswalk
    from ..engine import propcredits as pc
    from ..engine import proppipe
    try:
        dropped = json.loads(store.meta_get("prop_dropped") or "{}")
    except json.JSONDecodeError:
        dropped = {}
    from ..engine import feedpresence
    return {"staleness": proppipe.staleness(store), "credits": pc.summary(store, settings), "dropped": dropped, "crosswalk": Crosswalk(store).stats(),
            "pricing": proppipe.pricing_mode(settings), "presence": feedpresence.summary(store)}


def register(app: Any) -> None:
    @app.route("GET", "/api/prop-credits")
    def budget(params, q, body):
        from ..engine import propcredits as pc
        return pc.summary(app.store, app.settings)

    @app.route("GET", "/api/propboard/{event_id}")
    def propboard(params, q, body):
        """Everything the Research screen shows about one game's props (engine/propboard.py). Read-only; no request is made."""
        from ..dashboard.server import HTTPError
        from ..engine import propboard as pb
        app.refresh_last()
        out = pb.board(app.store, app.settings, app.state.get("last"), params["event_id"])
        if not out:
            raise HTTPError(404, "Unknown game. Scan first.")
        return out

    @app.route("GET", "/api/proprule")
    def proprule(params, q, body):
        """The settlement rule behind a price, in plain language (markets/registry.py)."""
        from ..dashboard.server import HTTPError
        from ..markets import registry as reg
        e = reg.by_id(str(q.get("id") or ""))
        if e is None:
            raise HTTPError(404, "No such rule.")
        return {"id": reg.rule_id(e), "venue": e["venue"], "family": e["family"], "known": reg.rule_known(e), "protected": e["protected"], "plain": reg.plain(e),
                "terms_url": e["terms_url"] if e["terms_url"] != reg.UNKNOWN else None, "kalshi_series": e["kalshi_series"]}
