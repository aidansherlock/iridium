"""Fix 7 of the new-user round: nothing the server sends can blank a page.

JSON has no Infinity and no NaN. One of either in a response makes the browser refuse all of it, and the page keeps showing
old data under a "refresh failed" banner. It happened on the board (a prediction-market price with no published size has an
unbounded "available" amount)."""
import json

import pytest

from iridium.config import Settings
from iridium.dashboard.server import Response, create_app, finite
from iridium.data.store import Store
from iridium.engine.scan import run_scan


def strict(raw: bytes):
    def refuse(name):
        raise AssertionError(f"{name} is not JSON: a browser would refuse this response")
    return json.loads(raw.decode("utf-8"), parse_constant=refuse)


def test_an_unbounded_or_undefined_number_is_sent_as_null():
    body = Response({"available": float("inf"), "low": float("-inf"), "rate": float("nan"), "ok": 1.5, "rows": [float("inf"), {"deep": (float("nan"), 2)}], "text": "Infinity"}).body()
    assert strict(body) == {"available": None, "low": None, "rate": None, "ok": 1.5, "rows": [None, {"deep": [None, 2]}], "text": "Infinity"}


def test_ordinary_responses_are_untouched():
    payload = {"a": 1, "b": 2.25, "c": [1, 2, {"d": None, "e": "x"}], "f": True}
    assert strict(Response(payload).body()) == payload and finite(payload) == payload


def test_every_read_the_dashboard_makes_is_json_a_browser_accepts(tmp_path):
    """The board, events and the rest after a demo scan (the demo world includes prediction markets with no published size)."""
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", sports=["nfl", "nba", "nhl", "mlb"])
    run_scan(s, Store(s.db_path), ["nfl", "nba", "nhl", "mlb"], mode="demo", log_to_ledger=False, settle=False)
    app = create_app(s)
    have = {rx.pattern.strip("^$") for m, rx, _f in app.routes if m == "GET"}
    paths = ["/api/status", "/api/board", "/api/events", "/api/pinnacle", "/api/home", "/api/journal", "/api/performance", "/api/portfolio", "/api/health", "/api/diagnostics"]
    paths += [x for x in ("/api/cost", "/api/doctor") if x in have]          # routes other fixes of this round add, when they are installed
    for path in paths:
        resp = app.handle("GET", path, {}, None)
        assert resp.status == 200, (path, resp.status)
        strict(resp.body())
