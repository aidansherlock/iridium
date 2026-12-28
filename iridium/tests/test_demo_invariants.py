"""The labelled sample must agree with itself: one close for a contract, the same counts on both trade-history views, the
sport cohorts of the sample record, and wording that describes instead of instructing. Expected values are worked out by hand."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import audit_ledger, autopsy, reportcard
from iridium.engine import tradehistory as th

A = pytest.approx
WEBDEMO = Path(__file__).resolve().parents[2] / "docs" / "qa" / "webdemo"
SHARED = ("fills_total", "bets_total", "entry_fills", "total_fees", "taker_fees", "taker_fills", "maker_fills", "role_unknown_fills", "fee_unknown_fills",
          "counterfactual_maker_fee_savings", "pregame_pinnacle_matched_fills", "venue_mid_matched_fills", "unmatched_fills")


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "demo.sqlite")
    yield s
    s.close()


@pytest.fixture
def sample(store):
    bid = autopsy.seed_demo_autopsy(store)
    th.seed_demo(store)
    settings = Settings()
    return autopsy.analyze_batch(store, bid, settings), reportcard.card(store, settings, demo=True)


# ---- the sample record's sport cohorts (the Track Record tabs) -------------------------------------------------------
@pytest.mark.parametrize("sport, calls, graded, clv", [(None, 6, 5, 0.0072), ("nba", 4, 3, 0.0146667), ("nfl", 2, 2, -0.004)])
def test_the_sample_record_has_one_cohort_per_sport_tab(sport, calls, graded, clv):
    # CLV of the six sample calls: nba +2.1, +0.8, +1.5 and one unknown; nfl -1.2, +0.4.  All: 3.6 / 5 = 0.72.  NBA: 4.4 / 3 = 1.4667.  NFL: -0.8 / 2 = -0.40
    s = audit_ledger.demo_sample(sport)["summary"]
    assert (s["calls"], s["graded_close"]) == (calls, graded) and s["avg_clv_points"] == A(clv, abs=1e-6)


# ---- one close for one contract ---------------------------------------------------------------------------------------
def test_every_fill_on_one_contract_is_graded_against_the_same_close(sample):
    log = sample[0]["pinnacle"]["log"]
    closes = {}
    for r in log:
        if not r["post_tipoff_snipe"]:
            closes.setdefault((r["ticker"], r["side"]), set()).add(r["close_fair"])
    assert closes and all(len(v) == 1 for v in closes.values()), {k: v for k, v in closes.items() if len(v) > 1}
    den = {r["fill_uid"]: r for r in log if r["ticker"] == "KXNBAGAME-DEMO2-DEN"}
    assert [den[u]["close_fair"] for u in ("demo-4", "demo-5", "demo-6")] == [0.42, 0.42, 0.42]
    # demo-6: 80 at 43c resting with no fee, so all-in 0.43.  CLV 0.42 - 0.43 = -0.01.  Drift 0.42 - 0.44 = -0.02.
    assert den["demo-6"]["clv"] == A(-0.01) and den["demo-6"]["drift"] == A(-0.02)
    assert den["demo-6"]["picked_off"] and den["demo-6"]["reasons"] == ["adverse_after_fill"]          # Pinnacle still fell 3 points right after it
    for r in log:                                                                                        # CLV = gap + drift wherever all three exist
        if None not in (r["clv"], r["gap"], r["drift"]):
            assert r["gap"] + r["drift"] == A(r["clv"], abs=1e-12)


# ---- the two views count the same things -----------------------------------------------------------------------------
def test_fill_detail_and_report_card_share_one_summary(sample):
    a, c = sample[0]["execution_summary"], sample[1]["execution_summary"]
    assert {k: a[k] for k in SHARED} == {k: c[k] for k in SHARED}
    # 24 fills on 11 markets; 23 entries and one sale.  17 crossed, 7 rested (one on a fee tier), none unknown.
    assert (a["fills_total"], a["bets_total"], a["entry_fills"], a["taker_fills"], a["maker_fills"], a["role_unknown_fills"]) == (24, 11, 23, 17, 7, 0)
    assert (a["total_fees"], a["taker_fees"]) == (21.38, 20.94)
    # 18 entries came before the start on a single game; the other five are three parlays and two fills after the start
    assert (a["pregame_pinnacle_matched_fills"], a["venue_mid_matched_fills"], a["unmatched_fills"]) == (18, 18, 5)
    assert a["post_start_fills"] == 2 and a["combo_fills"] == 3


def test_the_views_show_the_shared_figures(sample):
    report, card = sample
    s = report["execution_summary"]
    assert card["fees"]["paid"] == A(s["total_fees"]) and card["fees"]["saved"] == A(s["counterfactual_maker_fee_savings"], abs=0.005)      # the same figure, to the cent
    assert report["fees"]["total_fees_paid"] == s["total_fees"] and report["summary"]["total_fills"] == card["totals"]["fills"] == s["fills_total"]
    assert card["totals"]["bets"] == s["bets_total"]
    assert card["closing"]["pinnacle"]["fills"] == s["pregame_pinnacle_matched_fills"] and card["closing"]["venue"]["fills"] == s["venue_mid_matched_fills"]


def test_a_real_history_is_never_graded_by_the_samples_made_up_closes(store):
    autopsy.seed_demo_autopsy(store)
    th.seed_demo(store)
    with store.tx() as c:                                    # the same tickers, as if they were the user's own fills
        c.execute("UPDATE trade_fills SET is_demo=0")
    card = reportcard.card(store, Settings())
    assert card["closing"]["pinnacle"]["fills"] == 0 and card["execution_summary"]["pregame_pinnacle_matched_fills"] == 0


def _summary(rows):
    from iridium.engine import execution_summary
    none = {"fills": 0}
    return execution_summary.compute_execution_summary(rows, reportcard.positions(rows, {}), {"pinnacle": none, "venue": none})


def _row(action="buy", side="yes", price=0.5, contracts=10.0, fee=0.18, role="taker", ts="2026-06-01T18:00:00+00:00"):
    return {"venue": "kalshi", "market_id": "KXNBAGAME-X-BOS", "event": "E", "market_type": "moneyline", "sport": "nba", "side": side, "action": action, "price": price,
            "contracts": contracts, "fee": fee, "role": role, "ts": ts, "is_demo": 0}


def test_an_entry_is_a_fill_that_opened_a_bet_and_unknown_is_never_zero():
    # buying YES and then buying NO to leave is one entry and one exit; selling with nothing held opens the other side
    assert _summary([_row(), _row(side="no", ts="2026-06-01T19:00:00+00:00")])["entry_fills"] == 1
    lone = _summary([_row(action="sell")])
    assert (lone["entry_fills"], lone["unmatched_fills"]) == (1, 1)
    # a fee with no price beside it: paid, and no saving claimed.  Taker 10 at 50c pays 0.18 and would rest for ceil(1.75 x 10 x 0.25) = 5 cents: 0.13 saved
    assert _summary([_row(price=None, fee=5.0, role="unknown")])["counterfactual_maker_fee_savings"] == 0.0
    assert _summary([_row()])["counterfactual_maker_fee_savings"] == 0.13
    blind = _summary([_row(fee=None), _row(fee=0.0, role="maker", ts="2026-06-01T19:00:00+00:00")])
    assert blind["taker_fees"] is None and blind["fee_unknown_fills"] == 1 and blind["total_fees"] == 0.0
    assert _summary([_row(fee=None)])["total_fees"] is None


def test_a_sample_stored_by_an_earlier_version_is_replaced(store):
    bid = autopsy.seed_demo_autopsy(store)
    with store.tx() as c:
        c.execute("UPDATE imported_fills SET raw_json='{}' WHERE fill_uid='demo-6'")
    new = autopsy.seed_demo_autopsy(store)
    assert new != bid and autopsy.seed_demo_autopsy(store) == new
    assert [b["id"] for b in autopsy.list_batches(store)] == [new]


# ---- wording ---------------------------------------------------------------------------------------------------------
def test_the_taker_fee_line_describes_and_does_not_instruct(sample):
    taker = next(x for x in sample[1]["leaks"] if x["key"] == "taker")
    assert taker["rule"] == "Maker fee gap: $15.51 · some would not fill"
    assert "Post a limit order" not in json.dumps(sample[1])


# ---- the web demo's shim answers with the right recording -------------------------------------------------------------
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_web_demo_shim_never_answers_with_another_requests_recording(tmp_path):
    """The shim is run in node against a small recording; the sport answers it must give are the desk's own (demo_check.mjs)."""
    def ledger(sport=None):                                  # what /api/public-record answers on an empty demo ledger
        return {"environment": "demo", "sport": sport, "summary": audit_ledger.summarize([]), "rows": [], "note": "", "sample": audit_ledger.demo_sample(sport)}

    open_call = {"environment": "live", "sport": None, "summary": {**audit_ledger.summarize([]), "calls": 1, "open": 1}, "rows": [], "note": ""}
    rec = {"/api/public-record?environment=demo": ledger(), "/api/public-record?environment=live": open_call, "/api/autopsy": {"batches": [{"id": 7, "is_demo": True}]}, "/api/autopsy?batch_id=7": {"marker": "report"},
           "/api/trades/card": {"marker": "mine"}, "/api/trades/card?demo=1": {"marker": "card"}, "/api/status": {"marker": "status"},
           "/api/panel?selection_key=a": {"marker": "panel-a"}, "/api/pricepath/e1?market=h2h&side=A": {"marker": "path"}}
    core = {"rec": {"GET " + k: {"s": 200, "t": "application/json", "b": json.dumps(v)} for k, v in rec.items()}, "scan": {}}
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({"core": core, "expected": {"nba": ledger("nba"), "nfl": ledger("nfl")}}), encoding="utf-8")
    out = subprocess.run(["node", str(WEBDEMO / "demo_check.mjs"), str(fixture)], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stdout + out.stderr
