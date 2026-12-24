"""The contract panel (GET /api/panel): every number is pinned to arithmetic a reader can redo with a calculator."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote as urlquote

import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import lens, panel
from iridium.engine.scan import run_scan
from iridium.features import depth

S = Settings(odds_api_key="")
A = pytest.approx
T0 = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
at = lambda minute: T0 + timedelta(minutes=minute)


# ---------------------------------------------------------------- spectrum: the range across the four devig methods
def test_band_is_the_four_devig_methods_on_pinnacles_own_pair():
    # Pinnacle 1.80 / 2.10 (the pair test_money_math.py already pins).
    #   implied          1/1.80 = 0.555556     1/2.10 = 0.476190     total 1.031746, margin 0.031746
    #   multiplicative   0.555556 / 1.031746                 = 0.538462
    #   additive         0.555556 - 0.031746 / 2             = 0.539683
    #   shin             two outcomes: the same as additive  = 0.539683
    #   power            k = 1.047439 solves 0.555556^k + 0.476190^k = 1:  0.555556^1.047439 = 0.540278  (0.459722 for the other side)
    b = panel.band([1.80, 2.10], 0)
    assert b["methods"] == {"multiplicative": A(0.538462, abs=1e-6), "additive": A(0.539683, abs=1e-6), "power": A(0.540278, abs=1e-6), "shin": A(0.539683, abs=1e-6)}
    assert b["lo"] == A(0.538462, abs=1e-6) and b["hi"] == A(0.540278, abs=1e-6)          # the lowest and the highest of the four
    assert panel.band([1.80, 2.10], 1)["lo"] == A(0.459722, abs=1e-6)                      # the other side: power is its lowest


def test_crosses_is_true_only_when_the_offered_cost_sits_inside_the_band():
    b = panel.band([1.80, 2.10], 0)                         # 0.538462 to 0.540278
    assert panel.crosses(0.5390, b) is True                 # inside: positive under power (0.540278), negative under multiplicative (0.538462)
    assert panel.crosses(round(1 / 1.90, 4), b) is False    # 0.5263 is below every method: the edge has one sign
    assert panel.crosses(0.5500, b) is False                # above every method
    assert panel.crosses(None, b) is None and panel.crosses(0.53, None) is None           # an unknown stays unknown
    assert panel.band([1.80, 0.0], 0) is None and panel.band([1.80], 0) is None           # prices that cannot be devigged give no band


# ---------------------------------------------------------------- ladder
BOOKS = (("draftkings", 2.00), ("fanduel", 1.95), ("betmgm", 1.90), ("betrivers", 1.85), ("williamhill_us", 1.80), ("bovada", 1.75))


def board(fair=0.55, books=BOOKS):
    venues = [{"venue": b, "decimal": d, "raw_price": None, "fee": 0.0, "point": None, "quote_status": "fresh", "verification": "feed", "fee_known": True} for b, d in books]
    pick = {"selection_key": "k", "event": {"id": "e", "sport": "nba", "commence": at(600).isoformat()}, "market": "h2h", "side": "Home", "point": None,
            "fair_prob": fair, "fair_source": "pinnacle", "contract": {"tie_probability": 0.0}, "all_venues": venues, "best_venue": venues[0]}
    return {"board": {"picks": [pick]}}


def test_each_ladder_row_carries_its_break_even_and_net_ev():
    rows = lens.whatif(board(), S, "k")["venues"]
    lad = panel.ladder(rows, "bovada")
    # fair 0.55, no fee, no push.  break-even = 1 / decimal;  EV per unit = 0.55 x decimal - 1
    #   2.00 -> 0.5000,  0.55 x 2.00 - 1 = +0.1000
    #   1.95 -> 0.5128,  0.55 x 1.95 - 1 = +0.0725
    #   1.90 -> 0.5263,  0.55 x 1.90 - 1 = +0.0450
    #   1.85 -> 0.5405,  0.55 x 1.85 - 1 = +0.0175
    #   1.80 is fifth by EV (-0.0100) but gives its place to the selected venue:
    #   1.75 -> 0.5714,  0.55 x 1.75 - 1 = -0.0375
    assert [r["venue"] for r in lad] == ["draftkings", "fanduel", "betmgm", "betrivers", "bovada"]
    assert [r["breakeven_prob"] for r in lad] == [0.5, 0.5128, 0.5263, 0.5405, 0.5714]
    assert [r["ev"] for r in lad] == [A(0.10), A(0.0725), A(0.045), A(0.0175), A(-0.0375)]
    assert [r["selected"] for r in lad] == [False, False, False, False, True] and not any(r["exchange"] for r in lad)
    assert [r["american"] for r in lad] == [100, -105, -111, -118, -133]
    assert [r["venue"] for r in panel.ladder(rows, "draftkings")] == ["draftkings", "fanduel", "betmgm", "betrivers", "williamhill_us"]


# ---------------------------------------------------------------- sensitivity
def book_row(american, fair):
    d = 1 + (american / 100 if american > 0 else 100 / -american)
    return {"decimal": d, "american": american, "raw_price": None, "ev": round(fair * d - 1, 4), "breakeven_cost": fair, "breakeven_american": None}


def test_sportsbook_steps_move_five_american_points_and_are_priced_like_the_ladder():
    s = panel.sensitivity(book_row(-150, 0.62), 0.62, S, 0.0, 0.0)
    # -150 is decimal 1 + 100/150 = 1.6667. Each step is 5 points; a positive step is a better price. EV = 0.62 x decimal - 1.
    #   -165: 1 + 100/165 = 1.6061   0.62 x 1.6061 - 1 = -0.0042
    #   -160: 1 + 100/160 = 1.6250   0.62 x 1.6250 - 1 = +0.0075
    #   -155: 1 + 100/155 = 1.6452   0.62 x 1.6452 - 1 = +0.0200
    #   -150: 1.6667 (offered)       0.62 x 1.6667 - 1 = +0.0333
    #   -145: 1 + 100/145 = 1.6897   0.62 x 1.6897 - 1 = +0.0476
    #   -140: 1 + 100/140 = 1.7143   0.62 x 1.7143 - 1 = +0.0629
    #   -135: 1 + 100/135 = 1.7407   0.62 x 1.7407 - 1 = +0.0793
    assert s["unit"] == "american" and [x["delta"] for x in s["steps"]] == [-3, -2, -1, 0, 1, 2, 3]
    assert [x["american"] for x in s["steps"]] == [-165, -160, -155, -150, -145, -140, -135]
    assert [x["decimal"] for x in s["steps"]] == [1.6061, 1.625, 1.6452, A(5 / 3), 1.6897, 1.7143, 1.7407]
    assert [x["ev"] for x in s["steps"]] == [-0.0042, 0.0075, 0.02, 0.0333, 0.0476, 0.0629, 0.0793]
    assert [x["prob"] for x in s["steps"]] == [0.6226, 0.6154, 0.6078, 0.6, 0.5918, 0.5833, 0.5745]          # 1 / decimal
    assert [x["offered"] for x in s["steps"]] == [False, False, False, True, False, False, False]
    assert s["min_positive"] == {"american": None, "decimal": A(1.6129, abs=1e-4), "prob": 0.62}             # 1 / 0.62 = 1.6129


def test_steps_cross_even_money_without_skipping_or_repeating_a_price():
    # On the continuous scale -110 is -10, -105 is -5, even money is 0 (+100 and -100 are one price), +105 is 5.
    assert [panel.american_step(-110, d) for d in panel.STEPS] == [-125, -120, -115, -110, -105, 100, 105]
    assert panel.american_step(100, -1) == -105 and panel.american_step(-100, 1) == 105 and panel.american_step(105, -2) == -105
    s = panel.sensitivity(book_row(-110, 0.55), 0.55, S, 0.0, 0.0)
    # EV = 0.55 x decimal - 1
    #   -125: 1.8000  -> -0.0100      -120: 1.8333  -> +0.0083      -115: 1.8696 -> +0.0283
    #   -110: 1.9091  -> +0.0500      -105: 1.9524  -> +0.0738      +100: 2.0000 -> +0.1000      +105: 2.0500 -> +0.1275
    assert [x["american"] for x in s["steps"]] == [-125, -120, -115, -110, -105, 100, 105]
    assert [x["ev"] for x in s["steps"]] == [-0.01, 0.0083, 0.0283, 0.05, 0.0738, 0.1, 0.1275]
    probs = [x["prob"] for x in s["steps"]]
    assert probs == sorted(probs, reverse=True) and len(set(probs)) == 7                                     # every step is a strictly better price


def test_exchange_steps_move_one_cent_of_all_in_cost():
    row = {"decimal": 1 / 0.52, "american": -108, "raw_price": 0.50, "ev": 0.0577, "tie_rule": "loss", "breakeven_cost": 0.55, "breakeven_american": -122}
    s = panel.sensitivity(row, 0.55, S, 0.0, 0.0)
    # all-in cost 0.52 a share that pays 1. A positive step is one cent cheaper. EV per unit of cost = (0.55 - cost) / cost.
    #   0.55: 0.00/0.55 =  0.0000     0.54: 0.01/0.54 = +0.0185     0.53: 0.02/0.53 = +0.0377
    #   0.52: 0.03/0.52 = +0.0577 (offered)
    #   0.51: 0.04/0.51 = +0.0784     0.50: 0.05/0.50 = +0.1000     0.49: 0.06/0.49 = +0.1224
    assert s["unit"] == "cents" and [x["prob"] for x in s["steps"]] == [0.55, 0.54, 0.53, 0.52, 0.51, 0.5, 0.49]
    assert [x["ev"] for x in s["steps"]] == [A(0.0, abs=1e-9), 0.0185, 0.0377, 0.0577, 0.0784, 0.1, 0.1224]
    assert s["steps"][3]["offered"] and s["steps"][3]["ev"] == row["ev"]
    assert s["min_positive"] == {"american": -122, "decimal": A(1.8182, abs=1e-4), "prob": 0.55}
    # a cost that would leave (0, 1) is left out, never clamped
    edge = panel.sensitivity({**row, "decimal": 1 / 0.02}, 0.55, S, 0.0, 0.0)
    assert [x["delta"] for x in edge["steps"]] == [-3, -2, -1, 0, 1]
    assert panel.sensitivity({**row, "ev": None}, 0.55, S, 0.0, 0.0) is None                                 # unknown fee: no strip


# ---------------------------------------------------------------- execution: the order book walk
def kalshi_quote(**kw):
    v = {"venue": "kalshi", "raw_price": 0.50, "verification": "book_read", "depth": [[0.50, 100], [0.53, 100], [0.58, 100]], "tie_rule": "loss", "fee_rate": None}
    v.update(kw)
    return v


def test_the_book_walk_charges_the_fee_at_each_size_and_finds_where_ev_turns_negative():
    x = panel.execution(kalshi_quote(), 0.55, S, 0.0, 0.0, 150)
    # Kalshi fee for an order: 0.07 x contracts x price x (1 - price), rounded UP to the cent, at the average fill price.
    #   through level 0: 100 at 0.50.  fee 0.07 x 100 x 0.50 x 0.50 = 1.75.          cost (50.00 + 1.75) / 100 = 0.5175.  EV (0.55 - 0.5175) / 0.5175 = +0.062802
    #   through level 1: 200 at (50 + 53) / 200 = 0.515.  fee 0.07 x 200 x 0.515 x 0.485 = 3.49685 -> 3.50.  cost (103 + 3.50) / 200 = 0.5325.  EV 0.0175 / 0.5325 = +0.032864
    #   through level 2: 300 at (50 + 53 + 58) / 300 = 0.536667.  fee 0.07 x 300 x 0.536667 x 0.463333 = 5.2218 -> 5.23.  cost (161 + 5.23) / 300 = 0.5541.  EV -0.0041 / 0.5541 = -0.007399
    assert [(r["price"], r["size"], r["cum_size"]) for r in x["levels"]] == [(0.5, 100, 100), (0.53, 100, 200), (0.58, 100, 300)]
    assert [r["avg_cost"] for r in x["levels"]] == [A(0.5175), A(0.5325), A(0.5541)]
    assert [r["ev"] for r in x["levels"]] == [A(0.062802, abs=1e-6), A(0.032864, abs=1e-6), A(-0.007399, abs=1e-6)]
    assert x["negative_at"] == {"level": 2, "price": 0.58} and x["side"] == "ask" and x["venue"] == "kalshi"
    # at the wanted size, 150: 100 at 0.50 and 50 at 0.53, average 76.50 / 150 = 0.51. fee 0.07 x 150 x 0.51 x 0.49 = 2.62395 -> 2.63. cost (76.50 + 2.63) / 150 = 0.527533
    assert x["size_wanted"] == 150 and x["avg_cost_at_size"] == A(0.527533, abs=1e-6)
    # the same figures the depth view gets for the whole order down to each level
    pick = {"fair_prob": 0.55, "market": "h2h", "point": None, "event": {"sport": "nba"}, "contract": {}}
    assert [r["ev"] for r in x["levels"]] == [r["ev_fill"] for r in depth.ladder(pick, kalshi_quote(), S)["levels"]]


def test_execution_exists_only_for_a_book_that_was_read():
    assert panel.execution(kalshi_quote(verification="indicative"), 0.55, S, 0.0, 0.0) is None        # a displayed price
    assert panel.execution(kalshi_quote(depth=None), 0.55, S, 0.0, 0.0) is None                        # no levels
    assert panel.execution({"venue": "draftkings", "raw_price": None, "verification": "feed"}, 0.55, S, 0.0, 0.0) is None   # a sportsbook
    assert panel.execution(kalshi_quote(venue="polymarket"), 0.55, S, 0.0, 0.0) is None                # fee rate not set: unknown, never zero
    x = panel.execution(kalshi_quote(depth=[[0.40, 10]]), 0.55, S, 0.0, 0.0, 50)
    assert x["negative_at"] is None and x["avg_cost_at_size"] is None                                  # the book cannot fill 50: the cost at that size is unknown


# ---------------------------------------------------------------- movement: lag, marks, sentence
REF = [(at(0), 0.500), (at(30), 0.505), (at(60), 0.530), (at(90), 0.531)]      # the largest step is +0.025, seen at minute 60


def flat(*minutes, p=0.50):
    return [(at(m), p) for m in minutes]


def test_lag_is_the_minutes_from_the_largest_reference_step_to_the_venues_first_move_the_same_way():
    # the venue first moves up at minute 100: 100 - 60 = 40 minutes
    assert panel.lag(REF, flat(0, 30, 60, 90) + [(at(100), 0.52)]) == {"leader": "reference", "lag_min": 40.0, "followed": True}
    # a move the other way does not count; the venue never moves up
    assert panel.lag(REF, flat(0, 30, 60) + [(at(90), 0.49)]) == {"leader": "reference", "lag_min": None, "followed": False}
    # the same capture: 60 - 60 = 0 minutes, and nobody is named as first
    assert panel.lag(REF, flat(0, 30) + [(at(60), 0.52)]) == {"leader": None, "lag_min": 0.0, "followed": True}
    # the venue moved up at minute 30, before the reference's step, and not again
    assert panel.lag(REF, [(at(0), 0.50), (at(30), 0.52), (at(60), 0.52)]) == {"leader": "venue", "lag_min": None, "followed": None}
    # the venue moved up at minute 10, before the reference's previous observation at 30: too old to call a lead, and it is not "has not moved that way" either
    assert panel.lag(REF, [(at(0), 0.50), (at(10), 0.52), (at(60), 0.52)]) == {"leader": None, "lag_min": None, "followed": None}
    # nothing can be told: the venue was not seen after the step, or the reference never moved
    assert panel.lag(REF, flat(0, 30)) == {"leader": None, "lag_min": None, "followed": None}
    assert panel.lag(flat(0, 30, 60), flat(0, 30, 60)) == {"leader": None, "lag_min": None, "followed": None}
    # a falling reference: the venue follows when its probability falls
    down = [(at(0), 0.53), (at(60), 0.50)]
    assert panel.lag(down, [(at(0), 0.53), (at(60), 0.53), (at(75), 0.51)]) == {"leader": "reference", "lag_min": 15.0, "followed": True}


def test_a_step_gets_a_mark_from_half_a_big_move():
    # one big move is 0.03, so half is 0.015. 0.5149 - 0.5000 = 0.0149 is under it; 0.5300 - 0.5149 = 0.0151 is over it.
    marks = panel.move_marks([(at(0), 0.5000), (at(30), 0.5149), (at(60), 0.5300)], 0.03)
    assert marks == [{"ts": at(60).isoformat(), "kind": "move", "label": "+1.5 pp", "prob": 0.53}]
    assert panel.move_marks([(at(0), 0.53), (at(30), 0.515)], 0.03)[0]["label"] == "-1.5 pp"           # exactly half, downward, counts
    assert panel.move_marks([(at(0), 0.50), (at(30), 0.56)], None) == []                               # no unit for the sport: no marks
    assert panel.MARK_STEP_SHARE == 0.5


OKC, DAL = "Oklahoma City Thunder", "Dallas Mavericks"


def fields(**kw):
    m = {"observations": 5, "net_move": 0.034, "fastest_90min": 0.025, "leader": "reference", "lag_min": 40.0, "followed": True, "cross_market": True, "held": True, "other_side": DAL}
    m.update(kw)
    return m


SENTENCES = [
    (fields(), "Pinnacle moved first, 3.4 pp toward Oklahoma City Thunder, 2.5 of them inside 90 minutes; DraftKings moved 40 minutes later; the spread moved the same way; the move has held."),
    (fields(lag_min=None, followed=False), "Pinnacle moved first, 3.4 pp toward Oklahoma City Thunder, 2.5 of them inside 90 minutes; DraftKings has not moved that way; the spread moved the same way; the move has held."),
    (fields(observations=1, net_move=0.0), "There is one observation so far and no move to describe."),
    (fields(held=None), "Pinnacle moved first, 3.4 pp toward Oklahoma City Thunder, 2.5 of them inside 90 minutes; DraftKings moved 40 minutes later; the spread moved the same way."),
    (fields(leader=None, lag_min=0.0), "Pinnacle moved 3.4 pp toward Oklahoma City Thunder, 2.5 of them inside 90 minutes; DraftKings moved in the same scan; the spread moved the same way; the move has held."),
    (fields(leader="venue", lag_min=None, followed=None, fastest_90min=None, cross_market=None, held=False), "DraftKings moved first; Pinnacle then moved 3.4 pp toward Oklahoma City Thunder; the move partly reversed."),
    (fields(net_move=-0.02, leader=None, lag_min=None, followed=None), "Pinnacle moved 2.0 pp toward Dallas Mavericks."),
    (fields(net_move=-0.02, leader=None, lag_min=None, followed=None, other_side=None), "Pinnacle moved 2.0 pp away from Oklahoma City Thunder."),
    (fields(net_move=0.0003), "Pinnacle's no-vig price is where it was first seen, across 5 observations."),
    (fields(lag_min=150.0, cross_market=False, fastest_90min=0.04), "Pinnacle moved first, 3.4 pp toward Oklahoma City Thunder, 4.0 pp at its fastest inside 90 minutes; DraftKings moved 2.5 hours later; the spread did not move the same way; the move has held."),
]
BANNED = ("injury", "news", "sharp", "steam", "because", "due to", "guaranteed", "lock", "\u2014", "!")


@pytest.mark.parametrize("m,want", SENTENCES)
def test_the_sentence_is_a_fixed_template(m, want):
    assert panel.sentence(m, OKC, "h2h", "DraftKings") == want


def test_the_sentence_without_a_venue_leaves_the_venue_clause_out():
    m = fields(leader=None, lag_min=None, followed=None)
    assert panel.sentence(m, OKC, "spreads") == "Pinnacle moved 3.4 pp toward Oklahoma City Thunder, 2.5 of them inside 90 minutes; the moneyline moved the same way; the move has held."


def test_the_sentence_never_names_a_cause_or_promises_anything():
    for m, _want in SENTENCES:
        for market in ("h2h", "spreads", "totals"):
            for venue in ("DraftKings", "Kalshi", None):
                text = panel.sentence(m, OKC, market, venue).lower()
                assert not any(w in text for w in BANNED), text
                assert text.endswith(".") and "  " not in text


def test_movement_puts_the_signal_evidence_the_path_and_the_marks_together():
    points = [{"ts": t.isoformat(), "fair": f} for t, f in REF]
    ev = {"max_move_90min_units": 0.5, "soft_consensus_move": 0.012, "flags": ["line_move", "cross_market_confirm"], "story": {"held": True}}
    entry = {"ts": at(45).isoformat(), "kind": "entry", "label": "Your entry -110", "prob": 0.5238}
    m = panel.movement(points, ev, 0.03, OKC, "h2h", DAL, flat(0, 30, 60, 90) + [(at(100), 0.52)], "DraftKings", [entry])
    # net move 0.531 - 0.500 = 0.031; fastest 90 minutes 0.5 units x 0.03 = 0.015; the +0.025 step at minute 60 is over half of 0.03
    assert (m["open_fair"], m["now_fair"], m["net_move"], m["big_move"], m["fastest_90min"]) == (0.5, 0.531, 0.031, 0.03, 0.015)
    assert (m["leader"], m["lag_min"], m["followed"], m["books_followed"], m["cross_market"], m["held"], m["other_side"]) == ("reference", 40.0, True, 0.012, True, True, DAL)
    assert (m["first_seen"], m["last_seen"]) == (at(0).isoformat(), at(90).isoformat())
    assert [(k["kind"], k["label"]) for k in m["marks"]] == [("first", "First seen"), ("entry", "Your entry -110"), ("move", "+2.5 pp")]
    assert m["sentence"] == "Pinnacle moved first, 3.1 pp toward Oklahoma City Thunder, 1.5 of them inside 90 minutes; DraftKings moved 40 minutes later; the spread moved the same way; the move has held."
    one = panel.movement(points[:1], {}, 0.03, OKC, "h2h", DAL)
    assert one["sentence"] == "There is one observation so far and no move to describe." and one["net_move"] == 0.0 and one["fastest_90min"] is None and one["held"] is None
    assert panel.movement([], ev, 0.03, OKC, "h2h", DAL) is None                                       # Pinnacle never seen on this line
    moved_number = panel.movement(points, {**ev, "open_point": -3.5, "now_point": -4.5}, 0.03, OKC, "spreads", DAL)
    assert moved_number["fastest_90min"] is None                                                       # the number moved: the signal's units are not probability


# ---------------------------------------------------------------- the route, on demo data
KEYS = {"verdict": {"selection", "venue", "venue_name", "exchange", "american", "decimal", "raw_price", "ev", "edge", "status", "quote_status", "age_min"},
        "spectrum": {"offered", "fair", "fair_source", "method", "band", "crosses"},
        "sensitivity": {"unit", "min_positive", "steps"},
        "movement": {"open_fair", "now_fair", "net_move", "first_seen", "last_seen", "big_move", "fastest_90min", "leader", "lag_min", "followed", "books_followed", "cross_market",
                     "held", "other_side", "marks", "sentence"}}
ROW = {"venue", "name", "exchange", "american", "decimal", "raw_price", "breakeven_prob", "ev", "edge", "age_min", "quote_status", "verification", "selected"}


@pytest.fixture
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    store = Store(s.db_path)
    run_scan(s, store, ["nba", "nhl"], mode="demo", log_to_ledger=False, settle=False)
    return s, store, json.loads(store.meta_get("last_scan_json")), create_app(s).client()


def test_the_route_answers_every_key_and_a_sportsbook_has_no_execution(desk):
    _s, _store, _last, c = desk
    picks = c.get("/api/board").json()["picks"]
    p = next(x for x in picks if x["best_venue"] and x["best_venue"].get("raw_price") is None)
    r = c.get("/api/panel?selection_key=" + urlquote(p["selection_key"]))
    assert r.status_code == 200
    j = r.json()
    assert set(j) == {"selection_key", "as_of", "data_label", "verdict", "spectrum", "ladder", "sensitivity", "movement", "execution"}
    assert j["selection_key"] == p["selection_key"] and j["data_label"] == "demo" and j["execution"] is None
    for part, keys in KEYS.items():
        assert keys <= set(j[part]), part
    assert j["verdict"]["venue"] == p["best_venue"]["venue"] and j["verdict"]["exchange"] is False and j["verdict"]["selection"].startswith(p["side"])
    assert 1 <= len(j["ladder"]) <= 5 and all(set(row) == ROW for row in j["ladder"])
    mine = next(row for row in j["ladder"] if row["selected"])
    evs = [row["ev"] for row in j["ladder"] if row["ev"] is not None]
    assert mine["venue"] == j["verdict"]["venue"] and evs == sorted(evs, reverse=True)
    steps = j["sensitivity"]["steps"]
    assert [x["delta"] for x in steps] == [-3, -2, -1, 0, 1, 2, 3] and steps[3]["offered"] and steps[3]["ev"] == mine["ev"] == j["verdict"]["ev"]      # the middle row IS the ladder's EV
    assert [x["ev"] for x in steps] == sorted(x["ev"] for x in steps)                                  # a better price never has a lower EV
    b = j["spectrum"]["band"]
    assert set(b["methods"]) == {"multiplicative", "additive", "power", "shin"} and b["lo"] <= b["hi"]
    assert b["methods"][j["spectrum"]["method"]] == pytest.approx(j["spectrum"]["fair"], abs=1e-6)     # the board's own no-vig price is one of the four
    assert j["spectrum"]["offered"] == mine["breakeven_prob"] and j["spectrum"]["crosses"] == (b["lo"] <= j["spectrum"]["offered"] <= b["hi"])
    m = j["movement"]
    assert m["marks"][0]["kind"] == "first" and m["sentence"].endswith(".") and not any(w in m["sentence"].lower() for w in BANNED)
    assert m["other_side"] in (p["event"]["home"], p["event"]["away"], "Over", "Under") and m["other_side"] != p["side"]


def test_the_route_takes_a_venue_and_refuses_what_it_cannot_price(desk):
    _s, _store, _last, c = desk
    picks = c.get("/api/board").json()["picks"]
    p = next(x for x in picks if x["market"] == "h2h" and any(v["venue"] == "kalshi" for v in x["all_venues"]))
    ex = "kalshi"
    j = c.get(f"/api/panel?venue={ex}&selection_key=" + urlquote(p["selection_key"])).json()
    assert j["verdict"]["venue"] == ex and j["verdict"]["exchange"] is True and j["sensitivity"]["unit"] == "cents"
    # the demo world's last Kalshi moneyline is a read order book of five ask levels (data/sample.py): the walk comes through the route,
    # cumulative, dearer at every level, and it never shows on a venue whose book was not read
    lv = j["execution"]["levels"]
    assert len(lv) == 5 and [r["cum_size"] for r in lv] == sorted(r["cum_size"] for r in lv) and [r["avg_cost"] for r in lv] == sorted(r["avg_cost"] for r in lv)
    assert all(a["ev"] >= b["ev"] for a, b in zip(lv, lv[1:]))
    poly = next((x for x in picks if any(v["venue"] == "polymarket" for v in x["all_venues"])), None)
    if poly is not None:
        assert c.get("/api/panel?venue=polymarket&selection_key=" + urlquote(poly["selection_key"])).json()["execution"] is None
    book = next(x for x in picks if any(v["venue"] == "draftkings" for v in x["all_venues"]))
    assert c.get("/api/panel?venue=draftkings&selection_key=" + urlquote(book["selection_key"])).json()["execution"] is None      # never on a sportsbook
    assert any(row["selected"] and row["venue"] == ex for row in j["ladder"])
    unknown = next((x, v) for x in picks for v in x["all_venues"] if v.get("raw_price") is not None and not v["fee_known"])
    u = c.get(f"/api/panel?venue={unknown[1]['venue']}&selection_key=" + urlquote(unknown[0]["selection_key"])).json()
    assert u["verdict"]["ev"] is None and u["sensitivity"] is None                                     # a fee nobody set: no EV and no strip, never a zero fee
    assert c.get("/api/panel?selection_key=nope").status_code == 404
    assert c.get("/api/panel?selection_key=nope").json() == c.get("/api/whatif?selection_key=nope").json()
    assert c.get("/api/panel?venue=no_such_book&selection_key=" + urlquote(p["selection_key"])).status_code == 400


def test_a_signal_that_is_not_a_board_pick_answers_with_movement_only(desk):
    s, store, last, c = desk
    sig = last["pinnacle_signals"][0]
    off_board = {**last, "board": {**last["board"], "picks": []}}                                      # the Markets page opens signals the board did not keep
    j = panel.build(off_board, s, store, sig["selection_key"])
    assert all(j[k] is None for k in ("verdict", "spectrum", "ladder", "sensitivity", "execution"))
    m = j["movement"]
    assert KEYS["movement"] <= set(m) and (m["leader"], m["lag_min"], m["followed"]) == (None, None, None)
    assert m["other_side"] and m["other_side"] != sig["side"] and "later" not in m["sentence"] and "moved first" not in m["sentence"]
    with pytest.raises(KeyError):
        panel.build(off_board, s, store, "nope")
    keys = {p["selection_key"] for p in last["board"]["picks"]}
    for x in last["pinnacle_signals"]:
        if x["selection_key"] not in keys:                                                             # and through the route when the demo slate has one
            r = c.get("/api/panel?selection_key=" + urlquote(x["selection_key"]))
            assert r.status_code == 200 and r.json()["verdict"] is None and r.json()["movement"]["sentence"]
