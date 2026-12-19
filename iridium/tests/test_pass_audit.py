"""Passed against taken (iridium/engine/pass_audit.py): the same calls, split by whether a journal entry points at them."""
import pytest

from iridium.data.store import Store
from iridium.engine import pass_audit
from iridium.journal import Journal
from iridium.tests.test_record_publish import call

A = pytest.approx


def bet(store, **kw):
    store.execute("INSERT INTO journal(created, environment, selection_key, decision_id) VALUES('2026-12-01T10:05:00+00:00', ?, ?, ?)",
                  (kw.get("env", "live"), kw.get("key"), kw.get("decision_id")))


def test_calls_are_split_by_the_journal_and_each_cohort_is_graded_alike(tmp_path):
    s = Store(tmp_path / "iridium.sqlite")
    Journal(s)
    # five calls at decimal 2.0 (price 0.50): a, b taken (one by key, one by decision id); c, d, e passed
    for key, clv, result in (("a", 0.03, "WIN"), ("b", 0.01, "WIN"), ("c", -0.02, "LOSS"), ("d", 0.01, "WIN"), ("e", -0.01, "LOSS")):
        call(s, key, "2026-12-01T10:00:00+00:00", 2.0, 0.52, 0.5 + clv, clv, result)
    bet(s, key="a")
    bet(s, decision_id=s.query("SELECT id FROM decisions WHERE selection_key='b'")[0]["id"])
    bet(s, key="c", env="demo")                                            # another environment's bet takes nothing here
    before = s.query("SELECT count(*) AS n FROM decisions")[0]["n"], s.query("SELECT count(*) AS n FROM journal")[0]["n"]
    taken, passed = pass_audit.cohorts(s, "live")["cohorts"]
    assert (taken["cohort"], taken["n"], taken["graded_close"], taken["beat_rate"], taken["avg_clv_points"]) == ("Taken", 2, 2, 1.0, A(0.02))
    assert (taken["price_wins"]["actual_wins"], taken["price_wins"]["expected_wins"]) == (2, A(1.0))
    assert (passed["cohort"], passed["n"], passed["beat_rate"], passed["avg_clv_points"]) == ("Passed", 3, A(1 / 3), A(-0.02 / 3))
    assert (passed["price_wins"]["actual_wins"], passed["price_wins"]["expected_wins"]) == (1, A(1.5))
    assert (s.query("SELECT count(*) AS n FROM decisions")[0]["n"], s.query("SELECT count(*) AS n FROM journal")[0]["n"]) == before   # nothing written


def test_an_empty_cohort_is_unknown_not_zero(tmp_path):
    s = Store(tmp_path / "iridium.sqlite")
    call(s, "a", "2026-12-01T10:00:00+00:00", 2.0, 0.52, 0.53, 0.03, "WIN")
    taken, passed = pass_audit.cohorts(s, "live")["cohorts"]                # no journal table at all
    assert (taken["n"], taken["beat_rate"], taken["avg_clv_points"], taken["clv_t"], taken["price_wins"]["expected_wins"]) == (0, None, None, None, None)
    assert passed["n"] == 1 and passed["clv_t"] is None                    # one call: no t-statistic
