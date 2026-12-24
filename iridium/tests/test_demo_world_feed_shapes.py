"""The demo world carries the shapes a real feed has, so the chart and the Execution block have something to draw:
one suspended capture, venues that lag the reference by different amounts, and one read order book. All of it is demo."""
from datetime import datetime, timezone

from iridium.data.sample import DemoWorld, SOFT_BOOKS


def _history():
    w = DemoWorld(7, datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc))
    ev = w.upcoming_events(["nba"], per_sport=1)[0]
    return w.history(ev, scenario="steam_home")[0]


def test_one_book_is_suspended_for_one_capture_and_only_on_the_moneyline():
    snaps = _history()
    off = [(i, q.book, q.market) for i, s in enumerate(snaps) for q in s.quotes if q.status == "suspended"]
    assert {i for i, _b, _m in off} == {len(snaps) // 2}
    assert len({b for _i, b, _m in off}) == 1 and off[0][1] in SOFT_BOOKS and {m for _i, _b, m in off} == {"h2h"}


def test_the_last_kalshi_moneyline_is_a_read_book_of_five_rising_asks():
    snaps = _history()
    last = [q for q in snaps[-1].quotes if q.book == "kalshi" and q.market == "h2h"]
    assert last and all(q.verification == "book_read" and len(q.depth) == 5 for q in last)
    for q in last:
        prices = [p for p, _n in q.depth]
        assert prices == sorted(prices) and len(set(prices)) == 5 and all(0 < p <= 0.99 for p in prices)
        assert abs(1 / q.decimal - prices[0]) < 1e-9 and q.size == q.depth[0][1] and all(n >= 40 for _p, n in q.depth)
    assert not [q for s in snaps[:-1] for q in s.quotes if q.depth]                       # earlier captures show a price only
    assert not [q for q in snaps[-1].quotes if q.depth and q.book != "kalshi"]             # no other venue's book was read


def test_books_follow_the_reference_at_different_delays():
    snaps = _history()
    names = {q.outcome for q in snaps[0].quotes if q.market == "h2h"}
    side = sorted(names)[0]
    path = lambda book: [round(next(1 / q.decimal for q in s.quotes if q.book == book and q.market == "h2h" and q.outcome == side), 3) for s in snaps]
    pin = path("pinnacle")
    big = max(range(1, len(pin)), key=lambda i: abs(pin[i] - pin[i - 1]))                  # the capture where the reference moved most
    lags = set()
    for b in SOFT_BOOKS:
        p = path(b)
        lags.add(next((k for k in range(0, len(p) - big) if abs(p[big + k] - p[big - 1]) > abs(pin[big] - pin[big - 1]) / 2), None))
    assert len(lags) >= 2                                                                  # not every book moves in the same capture
