"""The player crosswalk's two routes (data/players.py): the unmatched queue, and the manual link that clears an entry.

  GET  /api/players/unmatched[?league=]   names from a feed that could not be bound to one player, with the reason
  GET  /api/players/search?league=&q=     players to link a name to
  POST /api/players/link                  {raw, league, player_id[, teams]}: a person says this spelling is this player
"""
from typing import Any, Dict


def health(store: Any) -> Dict[str, Any]:
    from ..data.players import Crosswalk
    return {"crosswalk": Crosswalk(store).stats()}


def register(app: Any) -> None:
    from ..dashboard.server import HTTPError
    from ..data.players import Crosswalk

    @app.route("GET", "/api/players/unmatched")
    def unmatched(params, q, body):
        cw = Crosswalk(app.store)
        rows = cw.unmatched(q.get("league") or None)
        return {"n": len(rows), "unmatched": rows, "crosswalk": cw.stats()}

    @app.route("GET", "/api/players/search")
    def search(params, q, body):
        if not q.get("league") or not q.get("q"):
            raise HTTPError(400, "league and q are required")
        return {"players": Crosswalk(app.store).search(str(q["league"]), str(q["q"]))}

    @app.route("POST", "/api/players/link")
    def link(params, q, body):
        b = body or {}
        raw, league, pid = str(b.get("raw") or "").strip(), str(b.get("league") or "").strip().lower(), str(b.get("player_id") or "").strip()
        if not raw or not league or not pid or len(raw) > 120:
            raise HTTPError(400, "raw, league and player_id are required")
        try:
            return Crosswalk(app.store).link(raw, league, pid, teams=[str(t)[:80] for t in (b.get("teams") or [])][:2])
        except KeyError:
            raise HTTPError(404, "No player has that ID.")
