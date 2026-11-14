"""Research evidence must agree with itself: one model probability basis per scan, and prices aged when they are read."""
from datetime import timedelta

import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import board
from iridium.engine.scan import run_scan
from iridium.models import utcnow

NOW = utcnow()
iso = lambda **ago: (NOW - timedelta(**ago)).isoformat()


def game(model, commence, **extra):
    q = lambda book, **kw: {"book": book, "decimal": 1.91, "status": "fresh", "age_min": 0.0, "verification": "feed", "source_ts": NOW.isoformat(), "captured_ts": NOW.isoformat(), **kw}
    side = lambda **kw: {"point": 225.0, "fair": 0.4986, "pinnacle": q("pinnacle"), "best": q("draftkings", **kw), "quotes": [q("draftkings", **kw)]}
    return {"event": {"id": "g1", "home": "New York Knicks", "away": "Oklahoma City Thunder", "commence": commence, "sport": "nba"}, "model": model,
            "markets": {"totals": {"sides": {"Over": side(), "Under": side()}}, "h2h": {"sides": {"New York Knicks": side(), "Oklahoma City Thunder": side()}}}, **extra}


MODEL = {"home_prob": 0.6, "away_prob": 0.4, "total_triple": {"p_win": 0.39176, "p_loss": 0.58674, "p_push": 0.0215}, "spread_triple": None}


def test_model_sides_use_the_reference_basis_and_keep_the_push():
    sides = board.model_sides(game(MODEL, iso(hours=-5)))
    under = sides["totals"]["Under"]
    assert under["prob"] == pytest.approx(0.58674 / (0.58674 + 0.39176)) and round(100 * under["prob"], 2) == 59.96      # not the 58.7% with the push left in
    assert under["p_push"] == 0.0215 and under["basis"] == "P(win | decided)"
    assert sides["totals"]["Over"]["prob"] + under["prob"] == pytest.approx(1.0)
    assert sides["h2h"]["New York Knicks"]["prob"] == pytest.approx(0.6) and sides["h2h"]["New York Knicks"]["p_push"] == 0.0


def test_no_model_leg_means_no_record():
    assert board.model_sides(game(None, iso(hours=-5))) == {}
    assert "spreads" not in board.model_sides(game(MODEL, iso(hours=-5))) and "totals" not in board.model_sides(game({**MODEL, "total_triple": None}, iso(hours=-5)))


def pick(commence, source_ts, captured_ts):
    return {"commence": commence, "stake": 10.0, "ev": 0.03, "eligibility": "eligible", "reason_codes": [],
            "best_venue": {"venue": "draftkings", "verification": "feed", "source_ts": source_ts, "captured_ts": captured_ts, "quote_status": "fresh", "price_age_min": 0.0, "verified_age_min": 0.0}}


def test_eligible_pick_stays_current():
    d = pick(iso(hours=-10), iso(minutes=2), iso(minutes=1))
    cur = board.project_status(d, Settings(), NOW)
    v = board.venue_now(d["best_venue"], Settings(), NOW, cur["minutes_to_start"])
    assert cur["eligibility"] == "eligible" and v["quote_status"] == "fresh" and v["price_age_min"] == 2.0 and v["verified_age_min"] == 1.0


def test_started_game_never_reads_just_now():
    d = pick(iso(hours=35), iso(hours=35, minutes=5), iso(hours=35, minutes=5))      # priced five minutes before a start 35 hours ago
    cur = board.project_status(d, Settings(), NOW)
    v = board.venue_now(d["best_venue"], Settings(), NOW, cur["minutes_to_start"])
    assert cur["eligibility"] == "expired" and "event_started" in cur["reasons"]
    assert v["quote_status"] == "expired" and v["scan_status"] == "fresh" and v["price_age_min"] == pytest.approx(2105, abs=0.2)


def test_missing_source_time_is_never_fresh():
    d = pick(iso(hours=-10), None, iso(minutes=1))
    v = board.venue_now(d["best_venue"], Settings(), NOW, 600)
    assert v["quote_status"] == "unknown" and v["price_age_min"] is None
    assert "quote_clock_unknown" in board.project_status(d, Settings(), NOW)["reasons"]


def test_game_page_ages_quotes_now_and_a_sample_keeps_its_own_clock():
    started = board.project_event(game(MODEL, iso(hours=35)), Settings(), NOW)
    best = started["markets"]["totals"]["sides"]["Under"]["best"]
    assert started["current"]["started"] and started["current"]["clock"] == "now" and best["status"] == "expired" and best["scan_status"] == "fresh"
    sample = board.project_event(game(MODEL, iso(hours=35), data_label="fixture", as_of=iso(hours=40)), Settings())      # read five hours before its start
    assert sample["current"]["clock"] == "sample" and not sample["current"]["started"]


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    db = tmp_path_factory.mktemp("iridium") / "iridium.sqlite"
    s = Settings(db_path=db)
    last = run_scan(s, Store(db), ["nba", "nfl"], mode="demo", log_to_ledger=False, settle=False).to_dict()
    app = create_app(s)
    app.state["last"] = last
    return app, last


def test_one_scan_shows_one_model_number(scanned):
    """The same snapshot in both places: the table's record, the model signal and the board pick agree to the last digit."""
    app, last = scanned
    seen = 0
    for e in last["events"]:
        r = app.dispatch("GET", f"/api/event/{e['event']['id']}", {}, None)
        assert r.status == 200
        sides, rec = r.payload["model_sides"], r.payload["model_record"]
        assert rec["scan_id"] == last["scan_id"] and rec["issued"] == last["finished"]
        for s in r.payload["signals"]:
            if s["family"] == "model" and s["side"] != "*":
                assert sides[s["market"]][s["side"]]["prob"] == pytest.approx(s["evidence"]["model_prob"], abs=1e-9)
                seen += 1
    for p in last["board"]["picks"]:
        if p.get("model_prob") is not None:
            sides = app.dispatch("GET", f"/api/event/{p['event']['id']}", {}, None).payload["model_sides"]
            assert sides[p["market"]][p["side"]]["prob"] == pytest.approx(p["model_prob"], abs=1e-9)
            seen += 1
    assert seen > 0


def test_a_later_model_run_is_told_apart_from_an_earlier_signal(scanned):
    """Two different model runs for one selection: the table follows the latest scan's record; a retained signal keeps its own number."""
    app, last = scanned
    e = next(e for e in last["events"] if (e.get("model") or {}).get("total_triple") and "totals" in e["markets"])
    old = app.dispatch("GET", f"/api/event/{e['event']['id']}", {}, None).payload
    earlier = {"family": "model", "type": "model_edge", "market": "totals", "side": "Over", "score": 50.0, "fired_at": old["model_record"]["issued"],
               "evidence": {"model_prob": old["model_sides"]["totals"]["Over"]["prob"], "definition": "P(win | decided)"}, "explanation": ["earlier run"]}
    rerun = {**e, "model": {**e["model"], "total_triple": {"p_win": 0.30, "p_loss": 0.60, "p_push": 0.10}}, "signals": [earlier]}
    refresh, app.refresh_last = app.refresh_last, lambda: None      # the second scan exists only in memory here
    app.state["last"] = {**last, "scan_id": last["scan_id"] + 1, "finished": utcnow().isoformat(), "events": [rerun]}
    try:
        new = app.dispatch("GET", f"/api/event/{e['event']['id']}", {}, None).payload
    finally:
        app.state["last"], app.refresh_last = last, refresh
    assert new["model_sides"]["totals"]["Over"]["prob"] == pytest.approx(1 / 3) and new["model_sides"]["totals"]["Over"]["p_push"] == 0.10
    assert new["model_record"]["scan_id"] == old["model_record"]["scan_id"] + 1 and new["model_record"]["issued"] > new["signals"][0]["fired_at"]
    assert new["signals"][0]["evidence"]["model_prob"] != pytest.approx(new["model_sides"]["totals"]["Over"]["prob"])      # the page labels this signal "earlier model run"


def test_board_and_whatif_age_every_venue_at_read_time(scanned):
    app, last = scanned
    b = app.dispatch("GET", "/api/board", {}, None).payload
    p = next(p for p in b["picks"] if p["all_venues"])
    assert all("scan_status" in v for v in p["all_venues"]) and (p["best_venue"] is None or "scan_status" in p["best_venue"])
    w = app.dispatch("GET", "/api/whatif", {"selection_key": p["selection_key"]}, None).payload
    assert w["as_of"] and all("scan_status" in v for v in w["venues"])
