"""Audit of 21 December 2026, wave 2 (journal). Every expected number is worked by hand in the comment beside it."""
import pytest

from iridium.data.store import Store
from iridium.journal import Journal


@pytest.fixture()
def j(tmp_path):
    return Journal(Store(tmp_path / "j.sqlite"))


def bet(j, **kw):
    return j.add({"market": "h2h", "side": "Home", "odds_decimal": 2.0, "stake": 100, "venue": "draftkings", "environment": "live", **kw})["id"]


def log(j, rid):
    return [(c["field"], c["old_value"], c["new_value"]) for c in j.corrections(rid, 50)]


# ------------------------------------------------------------------ P0-3: a settled row changes only when something changed
def test_a_note_edit_leaves_a_hand_entered_amount_alone(j):
    rid = bet(j)
    j.settle(rid, "WIN", profit=95.0)              # the book paid 95 (a promotion, a partial cash-out): typed by hand
    j.update(rid, {"notes": "typo fixed"}, note="typo")
    assert j.get(rid)["profit"] == 95.0            # not rebuilt to 100 from the price
    assert [f for f, _o, _n in log(j, rid) if f == "profit"] == ["profit"]       # only the settle's own profit row; the edit added none


def test_settling_again_with_nothing_new_changes_nothing(j):
    rid = bet(j)
    first = j.settle(rid, "WIN")
    n = len(log(j, rid))
    again = j.settle(rid, "WIN", by="result_feed")
    assert (again["settled_at"], again["settled_by"], again["profit"]) == (first["settled_at"], "user", 100.0) and len(log(j, rid)) == n
    # a real correction is still written, and the row keeps the time it was first settled
    fixed = j.settle(rid, "LOSS", by="user")
    assert (fixed["result"], fixed["profit"], fixed["settled_at"]) == ("LOSS", -100.0, first["settled_at"])


def test_the_edit_dialogs_rounded_price_is_not_a_price_change(j):
    # 1.91 shows as -110 in the dialog, which sends back 1 + 100/110 = 1.9091. Stake 100 at 1.91 won 91.00; that must not become 90.91.
    rid = bet(j, odds_decimal=1.91)
    j.settle(rid, "WIN")
    j.update(rid, {"notes": "x", "stake": 100, "odds_decimal": 1 + 100 / 110}, note="note only")
    row = j.get(rid)
    assert (row["odds_decimal"], row["profit"]) == (1.91, 91.0)
    # a real price change still recomputes: -105 is 1 + 100/105 = 1.952381, and 100 x 0.952381 = 95.24
    j.update(rid, {"odds_decimal": 1 + 100 / 105}, note="wrong price")
    assert j.get(rid)["profit"] == 95.24
