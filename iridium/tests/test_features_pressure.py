"""Improvement round, item 4: the Explain panel pressure-tests a bet: thesis, strongest counterargument, what would change the call."""
import re

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import analyst
from iridium.engine.scan import run_scan


def pick(**kw):
    p = {"selection_key": "k", "side": "Boston Celtics", "market": "h2h", "point": None, "scan_at": "2026-11-19T12:00:00+00:00",
         "event": {"home": "Boston Celtics", "away": "New York Knicks", "commence": "2026-11-20T00:00:00+00:00"},
         "fair_prob": 0.55, "fair_source": "pinnacle", "edge": 0.05, "ev": 0.10, "stake": 12.0, "min_price_decimal": 1 / 0.55,
         "best_venue": {"venue": "draftkings", "decimal": 2.0, "verification": "feed", "quote_status": "fresh", "captured_ts": "2026-11-19T11:59:00+00:00"},
         "reason_codes": [], "signals": [], "conflicts": []}
    p.update(kw)
    return p


def ids(text):
    return set(re.findall(r"\[(i\d+)\]", text))


def test_the_three_parts_come_in_order_and_lead_the_explanation():
    r = analyst.explain(pick(), None, Settings(odds_api_key=""))
    t = r["text"]
    a, b, c = t.index("Thesis: "), t.index("Strongest counterargument: "), t.index("What would change the call: ")
    assert a == 0 and a < b < c
    assert t.count("Strongest counterargument") == 1              # said once, not again in the detail
    assert set(r["pressure"]) == {"thesis", "counter", "change"} and r["detail"] and r["detail"] in t


def test_a_priced_edge_states_the_numbers_it_rests_on():
    pt = analyst.pressure_test(analyst.packet(pick()))
    assert "draftkings offers +100" in pt["thesis"] and "55.0%" in pt["thesis"] and "50.0%" in pt["thesis"] and "+10.00%" in pt["thesis"]
    # the counterargument is the edge's own width: if the true chance is the price's, the bet is worth nothing
    assert "5.00 points wide" in pt["counter"] and "50.0%" in pt["counter"] and "one book's estimate" in pt["counter"]
    joined = " ".join(pt["change"])
    assert "-122 or worse" in joined and "falls to 50.0% or lower" in joined and "goes stale, or the game starts" in joined


def test_every_number_cites_an_input_that_exists():
    pk = analyst.packet(pick(conflicts=["Market steam on New York Knicks"], model_prob=0.52, model_status="experimental"))
    pt = analyst.pressure_test(pk)
    have = {i["id"] for i in pk["items"]}
    for part in (pt["thesis"], pt["counter"], *pt["change"]):
        assert ids(part) <= have
    assert ids(pt["thesis"]) and ids(pt["counter"])


def test_a_signal_the_other_way_is_the_first_counterargument():
    pt = analyst.pressure_test(analyst.packet(pick(conflicts=["Market steam on New York Knicks"])))
    assert pt["counter"].startswith("A signal points the other way: Market steam on New York Knicks")
    assert "points wide" in pt["counter"]                          # and the thin edge is still said


def test_a_model_that_disagrees_is_named_as_experimental():
    pt = analyst.pressure_test(analyst.packet(pick(model_prob=0.50, model_status="experimental", ev=-0.01, edge=-0.005,
                                                   best_venue={"venue": "fanduel", "decimal": 1.8, "verification": "feed", "quote_status": "fresh"}, reason_codes=["nonpositive_net_ev"])))
    assert "experimental model rates this side at 50.0%" in pt["counter"] and "never sizes a stake" in pt["counter"]


def test_no_edge_means_no_price_thesis_and_says_what_price_would_make_one():
    pt = analyst.pressure_test(analyst.packet(pick(ev=-0.02, edge=-0.01, best_venue={"venue": "fanduel", "decimal": 1.78, "verification": "feed", "quote_status": "fresh"}, reason_codes=["nonpositive_net_ev"])))
    assert pt["thesis"].startswith("There is no price thesis") and "-2.00%" in pt["thesis"]
    assert any("improves past -122" in c for c in pt["change"])
    assert pt["counter"].startswith("No signal on the other side")


def test_no_price_at_all():
    pt = analyst.pressure_test(analyst.packet(pick(best_venue=None, ev=None, edge=None, reason_codes=["no_price"])))
    assert pt["thesis"].startswith("There is no thesis at a price")
    assert any("A venue prices this side" in c for c in pt["change"])


def test_a_blocked_decision_says_what_would_lift_each_block():
    pt = analyst.pressure_test(analyst.packet(pick(reason_codes=["quote_stale", "fee_unknown"])))
    joined = " ".join(pt["change"])
    assert "A fresh price: re-scan" in joined and "publishes its fee" in joined
    assert "goes stale, or the game starts" not in joined         # it is already blocked; that line is for a live stake


def test_a_share_priced_contract_reads_in_dollars():
    pt = analyst.pressure_test(analyst.packet(pick(best_venue={"venue": "kalshi", "decimal": 2.0, "raw_price": 0.5, "size": 400, "fee": 0.02, "fee_known": True, "verification": "book_read", "quote_status": "fresh"})))
    assert "kalshi offers $0.50 a share" in pt["thesis"]


def test_it_never_tells_anyone_to_bet():
    for p in (pick(), pick(ev=-0.02, reason_codes=["nonpositive_net_ev"]), pick(best_venue=None, ev=None), pick(conflicts=["x"])):
        t = analyst.explain(p, None, Settings(odds_api_key=""))["text"].lower()
        assert not re.search(r"you should|bet this|lock|guarantee|sure thing|will win", t)


def test_the_model_is_asked_for_the_same_order():
    s = analyst.SYSTEM
    assert s.index("the thesis") < s.index("the strongest counterargument") < s.index("what would change the call")


def test_every_reason_the_engine_can_give_has_a_plain_way_out_or_its_own_text():
    from iridium.models import REASON_TEXT
    for code in REASON_TEXT:
        pt = analyst.pressure_test(analyst.packet(pick(reason_codes=[code])))
        assert pt["change"], code
        assert all(len(c) > 12 and "None" not in c for c in pt["change"]), (code, pt["change"])


def test_on_a_real_demo_board_through_the_route(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    run_scan(s, Store(s.db_path), ["nba", "nhl"], mode="demo", log_to_ledger=False, settle=False)
    c = create_app(s).client()
    picks = c.get("/api/board").json()["picks"]
    assert picks
    for p in picks[:6]:
        r = c.post("/api/explain", json={"selection_key": p["selection_key"]}).json()
        assert r["text"].startswith("Thesis: ") and r["pressure"]["thesis"] and r["pressure"]["counter"] and r["pressure"]["change"]
        assert ids(r["text"]) <= {i["id"] for i in r["packet"]["items"]}
        assert r["external"] is False and "nothing left the computer" in r["disclosure"]
