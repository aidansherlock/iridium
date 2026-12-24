"""The reliability table, pinned bin by bin to a ledger small enough to work out by hand."""
import math

import pytest

import calibration
import common
from calibration import reliability

# A hand-made ledger of eight calls: (forecast probability, won).
#
#   bin (0.1, 0.2]: 0.12 lost, 0.18 lost, 0.15 won   n = 3, forecast mean = 0.45 / 3 = 0.15,  observed = 1 / 3
#   bin (0.4, 0.5]: 0.45 won, 0.50 lost              n = 2, forecast mean = 0.95 / 2 = 0.475, observed = 1 / 2
#                   (0.50 sits exactly on an edge and belongs to the bin it closes)
#   bin (0.7, 0.8]: 0.75 won                         n = 1, forecast mean = 0.75,             observed = 1
#   bin (0.9, 1.0]: 0.95 won, 0.91 won               n = 2, forecast mean = 1.86 / 2 = 0.93,  observed = 1
#   the other six bins are empty: n = 0, both means unknown (null)
#
# With a minimum of 2 calls per bin, the one-call bin and the empty bins are too_few.
LEDGER = [(0.12, 0), (0.18, 0), (0.15, 1), (0.45, 1), (0.50, 0), (0.75, 1), (0.95, 1), (0.91, 1)]
EXPECTED = {1: (3, 0.15, 1 / 3, False), 4: (2, 0.475, 0.5, False), 7: (1, 0.75, 1.0, True), 9: (2, 0.93, 1.0, False)}


def _table():
    return reliability([p for p, _ in LEDGER], [w for _, w in LEDGER], bins=10, min_bin_n=2)


def test_every_bin_matches_the_hand_computation():
    t = _table()
    assert len(t["bins"]) == 10                                   # every bin is listed, empty or not
    for i, b in enumerate(t["bins"]):
        assert b["lo"] == pytest.approx(i / 10) and b["hi"] == pytest.approx((i + 1) / 10)
        if i in EXPECTED:
            n, forecast, observed, too_few = EXPECTED[i]
            assert b["n"] == n
            assert b["forecast_mean"] == pytest.approx(forecast, abs=1e-12)
            assert b["observed_freq"] == pytest.approx(observed, abs=1e-12)
            assert b["too_few"] is too_few
        else:
            assert b == {"lo": b["lo"], "hi": b["hi"], "n": 0, "forecast_mean": None, "observed_freq": None, "too_few": True}
    assert sum(b["n"] for b in t["bins"]) == t["n"] == 8 and t["wins"] == 5


def test_scores_match_the_hand_computation_and_both_libraries():
    t = _table()
    # Brier: the squared miss of each call, averaged.
    #   lost at 0.12, 0.18, 0.50: 0.0144 + 0.0324 + 0.25   = 0.2968
    #   won at 0.15, 0.45, 0.75, 0.95, 0.91: 0.7225 + 0.3025 + 0.0625 + 0.0025 + 0.0081 = 1.0981
    #   (0.2968 + 1.0981) / 8 = 1.3949 / 8 = 0.1743625
    assert t["brier"] == pytest.approx(0.1743625, abs=1e-12)
    # Log score: minus the natural log of the probability given to what happened, averaged.
    given = [0.88, 0.82, 0.15, 0.45, 0.50, 0.75, 0.95, 0.91]
    assert t["log_score"] == pytest.approx(-sum(math.log(g) for g in given) / 8, abs=1e-12)
    assert t["scores_agree"] is True                              # scikit-learn and scoringrules, within 1e-12
    assert t["scoringrules"]["brier"] == pytest.approx(t["brier"], abs=1e-12)
    assert t["scoringrules"]["log_score"] == pytest.approx(t["log_score"], abs=1e-12)


def test_too_few_is_flagged_never_hidden():
    t = reliability([p for p, _ in LEDGER], [w for _, w in LEDGER])       # the default minimum of 20 calls
    assert [b["n"] for b in t["bins"]] == [0, 3, 0, 0, 2, 0, 0, 1, 0, 2]
    assert all(b["too_few"] for b in t["bins"]) and t["min_bin_n"] == 20


def test_empty_ledger_is_unknown_not_zero():
    t = reliability([], [])
    assert t["n"] == 0 and t["brier"] is None and t["log_score"] is None and len(t["bins"]) == 10


def test_agrees_with_the_apps_own_scorer_off_the_bin_edges():
    from iridium.engine import research as app
    rows = [{"p": p, "result": "WIN" if w else "LOSS"} for p, w in LEDGER if p != 0.50]      # 0.50 is on an edge: the two edge rules differ there
    theirs = app._score(rows, "p")
    ours = reliability([r["p"] for r in rows], [1 if r["result"] == "WIN" else 0 for r in rows])
    assert theirs["n"] == ours["n"] == 7
    assert theirs["brier"] == pytest.approx(ours["brier"], abs=5e-5) and theirs["log_loss"] == pytest.approx(ours["log_score"], abs=5e-5)
    mine = [(b["n"], round(b["forecast_mean"], 4), round(b["observed_freq"], 4)) for b in ours["bins"] if b["n"]]
    assert [(b["n"], b["predicted"], b["observed"]) for b in theirs["bins"]] == mine


def test_ledger_units_pushes_and_missing_probabilities(db):
    path, con = db
    ins = "INSERT INTO decisions (created, environment, run_id, event_id, selection_key, fair_prob, model_prob, result) VALUES (?,?,?,?,?,?,?,?)"
    con.executemany(ins, [
        ("2026-12-01T10:00:00+00:00", "demo", "demo", "g1", "s1", 0.40, 0.45, "WIN"),      # an earlier look at s1: replaced by the next row
        ("2026-12-01T11:00:00+00:00", "demo", "demo", "g1", "s1", 0.42, 0.47, "WIN"),      # counted
        ("2026-12-01T12:00:00+00:00", "demo", "demo", "g2", "s2", 0.60, 0.55, "LOSS"),     # counted
        ("2026-12-01T13:00:00+00:00", "demo", "demo", "g3", "s3", 0.50, 0.50, "PUSH"),     # counted as a push, not scored
        ("2026-12-01T14:00:00+00:00", "demo", "demo", "g4", "s4", 0.70, None, "WIN"),      # no model probability: not a paired observation
        ("2026-12-01T15:00:00+00:00", "live", "live", "g5", "s5", 0.99, 0.99, "LOSS"),     # another environment: never read
    ])
    con.executemany("INSERT INTO signal_ledger (fired_at, environment, run_id, event_id, pin_fair_at_fire, result) VALUES (?,?,?,?,?,?)", [
        ("2026-12-02T10:00:00+00:00", "demo", "demo", "g1", 0.25, "LOSS"), ("2026-12-02T11:00:00+00:00", "demo", "demo", "g1", 0.75, "WIN"),
        ("2026-12-02T12:00:00+00:00", "demo", "demo", "g2", None, "WIN"), ("2026-12-02T13:00:00+00:00", "demo", "demo", "g2", 0.5, "PUSH")])
    con.commit()
    doc = calibration.build(common.open_readonly(str(path)), "demo")
    d, s = doc["data"]["decisions"], doc["data"]["signals"]
    assert d["observations"] == 2 and d["pushes_not_scored"] == 1
    # market reference: won at 0.42, lost at 0.60: Brier = (0.58^2 + 0.60^2) / 2 = (0.3364 + 0.36) / 2 = 0.3482
    assert d["market_reference"]["brier"] == pytest.approx(0.3482) and d["market_reference"]["n"] == 2
    # model: won at 0.47, lost at 0.55: Brier = (0.53^2 + 0.55^2) / 2 = (0.2809 + 0.3025) / 2 = 0.2917
    assert d["model"]["brier"] == pytest.approx(0.2917)
    # signals: lost at 0.25, won at 0.75: Brier = (0.0625 + 0.0625) / 2 = 0.0625
    assert s["observations"] == 2 and s["pushes_not_scored"] == 1 and s["no_reference_at_fire"] == 1
    assert s["pinnacle_at_fire"]["brier"] == pytest.approx(0.0625)
    assert doc["inputs"]["n"] == 4 and doc["inputs"]["from"] == "2026-12-01T11:00:00+00:00" and doc["inputs"]["to"] == "2026-12-02T11:00:00+00:00"
