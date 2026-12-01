"""The dashboard routes of the execution autopsy and the maker desk, through the app's own in-process client."""
import pytest

from iridium.config import Settings
from iridium.dashboard import server
from iridium.engine import maker_guards as mg
from iridium.tests.test_autopsy import ACTIVITY

A = pytest.approx


@pytest.fixture
def app():
    return server.create_app(Settings())


@pytest.fixture
def scanned(app):
    """The app after one demo scan of the NBA and the NFL."""
    assert app.client().post("/api/scan?sports=nba,nfl&mode=demo").status_code == 200
    return app


def game(app, sport):
    return next(e["event"] for e in app.client().get("/api/events").json() if e["event"]["sport"] == sport)


# ---- the autopsy ------------------------------------------------------------------------------------------------------
def test_import_stores_the_file_and_returns_the_report(app):
    c = app.client()
    r = c.post("/api/autopsy/import", {"filename": "C:\\Users\\me\\Kalshi-Recent-Activity.csv", "content": ACTIVITY})
    assert r.status_code == 200
    d = r.json()
    assert d["summary"] == {"source_format": "activity_csv", "row_count": 5, "skipped_count": 2, "unknown_unit_rows": 0, "warnings": []}
    assert d["autopsy"]["fees"]["total_fills"] == 5 and d["autopsy"]["batch"]["filename"] == "Kalshi-Recent-Activity.csv"     # the name, not the path
    listed = c.get("/api/autopsy").json()["batches"]
    assert [b["id"] for b in listed] == [d["batch_id"]] and listed[0]["is_demo"] is False
    assert c.get(f"/api/autopsy?batch_id={d['batch_id']}").json() == d["autopsy"]
    assert c.get("/api/autopsy?batch_id=999").status_code == 404 and c.get("/api/autopsy?batch_id=abc").status_code == 400


@pytest.mark.parametrize("body, status", [
    (None, 400), ({}, 400), ({"content": 5}, 400), ({"content": "   "}, 400),
    ({"content": "name,age\nA,3\n", "filename": "people.csv"}, 400),               # a file, but not an export
    ({"content": "x" * 1_500_000, "filename": "one-giant-field.csv"}, 400),      # the CSV reader gives up on it: a refusal, not a crash
    ({"content": "x" * (server.AUTOPSY_MAX_BODY + 1)}, 413),
])
def test_import_refuses_what_it_cannot_read(app, body, status):
    r = app.client().post("/api/autopsy/import", body)
    assert r.status_code == status and r.json()["detail"]
    assert app.client().get("/api/autopsy").json()["batches"] == []                # a refusal stores nothing


def test_only_the_import_route_may_carry_a_large_body():
    assert server.max_body("/api/autopsy/import") == server.AUTOPSY_MAX_BODY == 10_000_000
    assert server.max_body("/api/journal") == server.max_body("/api/maker-guards") == server.MAX_BODY == 1_000_000


def test_the_demo_autopsy_loads_once_and_is_labelled(app):
    c = app.client()
    a, b = c.post("/api/autopsy/demo").json(), c.post("/api/autopsy/demo").json()
    assert a["batch_id"] == b["batch_id"] and a["autopsy"]["batch"]["label"] == "DEMO DATA" and a["autopsy"]["batch"]["is_demo"] is True
    assert a["autopsy"]["pinnacle"]["picked_off"]["count"] == 4
    assert [x["is_demo"] for x in c.get("/api/autopsy").json()["batches"]] == [True]


# ---- settings ---------------------------------------------------------------------------------------------------------
def test_the_five_settings_have_defaults_and_refuse_nonsense(app):
    c = app.client()
    s = c.get("/api/settings").json()
    assert (s["show_tax_breakeven"], s["tax_marginal_rate"], s["maker_default_contracts"], s["maker_min_ev_pct"], s["maker_pre_tipoff_cancel_min"]) == (False, 0.24, 100.0, 1.5, 10.0)
    s = c.post("/api/settings", {"show_tax_breakeven": True, "tax_marginal_rate": 0.32, "maker_default_contracts": 250, "maker_min_ev_pct": 2, "maker_pre_tipoff_cancel_min": 20}).json()
    assert (s["show_tax_breakeven"], s["tax_marginal_rate"], s["maker_default_contracts"], s["maker_min_ev_pct"], s["maker_pre_tipoff_cancel_min"]) == (True, 0.32, 250.0, 2.0, 20.0)
    s = c.post("/api/settings", {"tax_marginal_rate": 1.5, "maker_default_contracts": -1, "maker_min_ev_pct": "abc", "maker_pre_tipoff_cancel_min": 1e9}).json()
    assert (s["tax_marginal_rate"], s["maker_default_contracts"], s["maker_min_ev_pct"], s["maker_pre_tipoff_cancel_min"]) == (0.32, 250.0, 2.0, 20.0)      # what was there stays


# ---- the board and the game carry the plan ------------------------------------------------------------------------------
def test_board_and_event_carry_the_maker_plan_and_the_warnings(scanned):
    c = scanned.client()
    picks = c.get("/api/board").json()["picks"]
    assert picks
    for p in picks:
        assert p["maker_plan"]["status"] in ("ok", "unknown") and p["maker_plan"]["contracts"] == 100.0
        assert any(w["code"] == "summary_not_full_rules" for w in p["settlement_warnings"])
        assert "tax_breakeven" not in p                                           # off unless the user turns it on
    ok = next(p for p in picks if p["maker_plan"]["status"] == "ok")
    assert 1 <= ok["maker_plan"]["maker_fee_tier"]["target_maker_bid_cents"] <= ok["maker_plan"]["maker_zero"]["target_maker_bid_cents"] <= 99
    plans = c.get(f"/api/event/{ok['event']['id']}").json()["maker_plans"]
    mine = next(x for x in plans if x["selection_key"] == ok["selection_key"])
    assert mine["maker_plan"] == ok["maker_plan"] and mine["settlement_warnings"] == ok["settlement_warnings"]


def test_the_users_order_size_reaches_the_next_scan(app):
    c = app.client()
    c.post("/api/settings", {"maker_default_contracts": 50, "maker_min_ev_pct": 2.5})
    c.post("/api/scan?sports=nba&mode=demo")
    plans = [p["maker_plan"] for p in c.get("/api/board").json()["picks"]]
    assert plans and all((m["contracts"], m["min_ev"]) == (50.0, A(0.025)) for m in plans)


def test_the_tax_line_is_opt_in_and_says_what_it_is(scanned):
    c = scanned.client()
    c.post("/api/settings", {"show_tax_breakeven": True, "tax_marginal_rate": 0.32})
    for p in c.get("/api/board").json()["picks"]:
        t = p["tax_breakeven"]
        assert t["marginal_tax_rate"] == 0.32 and t["decimal_odds"] > 1 and t["post_tax_be"] > t["pre_tax_be"] == A(1 / t["decimal_odds"])
        assert t["note"] == "Illustrative general info under 26 U.S.C. § 165(d), not tax or legal advice."


# ---- cancel guards ----------------------------------------------------------------------------------------------------
def test_arming_a_guard_works_the_trigger_out_on_the_server(scanned):
    c, ev = scanned.client(), game(scanned, "nba")
    r = c.post("/api/maker-guards", {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": 58, "contracts": 100, "maker_mult": 1,
                                     "cancel_trigger_prob": 0.01, "notes": "resting"})
    assert r.status_code == 200
    g = r.json()["guard"]
    assert g["cancel_trigger_prob"] == A(0.5843) and g["cancel_trigger_american"] == -141   # 58c + 0.43 / 100; the 1% sent by the page is ignored
    assert (g["status"], g["environment"], g["event_label"], g["commence"], g["sport"]) == ("active", "demo", f"{ev['away']} @ {ev['home']}", ev["commence"], "nba")
    assert (g["limit_price_cents"], g["contracts"], g["maker_mult"], g["pre_tipoff_cancel_min"], g["notes"]) == (58, 100.0, 1.0, 10.0, "resting")


def test_a_guard_takes_its_defaults_from_settings(scanned):
    c, ev = scanned.client(), game(scanned, "nba")
    c.post("/api/settings", {"maker_default_contracts": 50, "maker_pre_tipoff_cancel_min": 15})
    g = c.post("/api/maker-guards", {"event_id": ev["id"], "market": "h2h", "side": ev["away"], "limit_price_cents": 40}).json()["guard"]
    assert (g["contracts"], g["pre_tipoff_cancel_min"], g["maker_mult"], g["cancel_trigger_prob"]) == (50.0, 15.0, 0.0, A(0.40))


def test_a_line_that_can_tie_needs_its_rule(scanned):
    c, ev = scanned.client(), game(scanned, "nfl")
    base = {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": 58}
    r = c.post("/api/maker-guards", base)
    assert r.status_code == 400 and "tie" in r.json()["detail"]
    g = c.post("/api/maker-guards", {**base, "tie_rule": "loss"}).json()["guard"]
    assert (g["tie_rule"], g["cancel_trigger_prob"]) == ("loss", A(0.58 / 0.997))
    assert c.post("/api/maker-guards", {**base, "tie_rule": "coin toss"}).status_code == 400


@pytest.mark.parametrize("patch, status", [
    ({"event_id": "no-such-game"}, 404), ({"limit_price_cents": 0}, 400), ({"limit_price_cents": 100}, 400), ({"limit_price_cents": "abc"}, 400),
    ({"side": "Nobody FC"}, 400), ({"market": "props"}, 400), ({"contracts": 0}, 400), ({"contracts": "lots"}, 400), ({"maker_mult": 5}, 400),
    ({"pre_tipoff_cancel_min": -5}, 400), ({"market": "spreads"}, 400),             # a spread needs its line
])
def test_a_bad_guard_is_refused_and_nothing_is_stored(scanned, patch, status):
    c, ev = scanned.client(), game(scanned, "nba")
    body = {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": 58, **patch}
    assert c.post("/api/maker-guards", body).status_code == status
    assert c.post("/api/maker-guards", None).status_code == 400
    assert mg.list_guards(scanned.store) == []


def test_reading_the_guards_changes_nothing(scanned, monkeypatch):
    c, ev = scanned.client(), game(scanned, "nba")
    safe = c.post("/api/maker-guards", {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": 1}).json()["guard"]
    hot = c.post("/api/maker-guards", {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": 99}).json()["guard"]
    monkeypatch.setattr(mg, "_pinnacle", lambda store, settings, g, now: (0.60, "fresh"))
    v = c.get("/api/maker-guards").json()
    by = {g["id"]: g for g in v["active"]}
    assert (by[safe["id"]]["display_status"], by[hot["id"]]["display_status"]) == ("safe", "cancel_now")
    assert by[hot["id"]]["pinnacle_prob"] == 0.60 and v["triggered"] == [] and v["recent"] == []
    for g in mg.list_guards(scanned.store):                                        # looking at a guard never fires it: the scan does, and alerts
        assert (g["status"], g["triggered_at"], g["last_checked_at"]) == ("active", None, None)
    fired = mg.evaluate_guards(scanned.store, scanned.settings)
    assert {g["id"] for g in fired if g["triggered"]} == {hot["id"]}
    v = c.get("/api/maker-guards").json()
    assert [g["id"] for g in v["triggered"]] == [hot["id"]] and [g["id"] for g in v["active"]] == [safe["id"]]


def test_dismissing_a_guard(scanned):
    c, ev = scanned.client(), game(scanned, "nba")
    ids = [c.post("/api/maker-guards", {"event_id": ev["id"], "market": "h2h", "side": ev["home"], "limit_price_cents": n}).json()["guard"]["id"] for n in (40, 41)]
    assert c.post(f"/api/maker-guards/{ids[0]}/dismiss", {"as": "filled"}).json()["guard"]["status"] == "filled"
    assert c.post(f"/api/maker-guards/{ids[1]}/dismiss").json()["guard"]["status"] == "cancelled"
    assert c.post(f"/api/maker-guards/{ids[1]}/dismiss", {"as": "deleted"}).status_code == 400
    assert c.post("/api/maker-guards/999/dismiss").status_code == 404
    v = c.get("/api/maker-guards").json()
    assert v["active"] == [] and {g["status"] for g in v["recent"]} == {"filled", "cancelled"}
