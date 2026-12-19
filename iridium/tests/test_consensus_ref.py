"""The gated consensus reference, pinned to numbers worked out by hand."""
import pytest

from iridium.markets.consensus import devigged_consensus_reference as ref

A = pytest.approx


def q(book, d_side, d_other, status="fresh", clock_error=""):
    return {"book": book, "d_side": d_side, "d_other": d_other, "status": status, "clock_error": clock_error}


EVEN = [q("a", 1.91, 1.91), q("b", 1.92, 1.92), q("c", 1.93, 1.93)]          # each book is 50-50 after any devig


def test_three_even_books_agree_on_a_half():
    r = ref(EVEN)
    assert r["p_fair"] == A(0.5) and r["std_p"] == A(0.0, abs=1e-9) and r["n_books"] == 3
    assert r["reference_kind"] == "sharp_consensus" and r["extra_sigma_buffer"] == 0.01 and r["books"] == ["a", "b", "c"]


def test_two_books_are_not_a_consensus():
    assert ref(EVEN[:2]) is None


def test_a_stale_or_wide_book_does_not_count():
    assert ref(EVEN[:2] + [q("c", 1.93, 1.93, status="stale")]) is None
    assert ref(EVEN[:2] + [q("c", 1.93, 1.93, clock_error="future")]) is None
    assert ref(EVEN[:2] + [q("c", 1.85, 1.85)]) is None                      # hold 8.1%, over the 5.5% gate


def test_books_that_disagree_return_nothing():
    assert ref([q("a", 1.75, 2.10), q("b", 1.91, 1.91), q("c", 2.10, 1.75)]) is None     # fair 54.5%, 50%, 45.5%: spread 4.5 points
