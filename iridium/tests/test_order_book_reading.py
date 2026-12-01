"""Reading a Kalshi order book (iridium/markets/contracts.py kalshi_asks). Kalshi lists bids on each side; the price to buy
YES is one dollar minus the best bid on NO. A book with nothing in it yields no asks: never a guessed price, never a crash."""
import pytest

from iridium.markets.contracts import kalshi_asks

A = pytest.approx


def test_the_yes_ask_is_a_dollar_minus_the_no_bid_in_both_payload_shapes():
    cents = {"yes": [[42, 13]], "no": [[55, 3], [50, 10]]}
    dollars = {"yes_dollars": [["0.4200", "13.00"]], "no_dollars": [["0.5500", "3.00"], ["0.5000", "10.00"]]}
    for book in (cents, dollars, {"orderbook": cents}, {"orderbook_fp": dollars}):
        assert kalshi_asks(book, "yes") == [(A(0.45), 3.0), (A(0.50), 10.0)]      # cheapest first
        assert kalshi_asks(book, "no") == [(A(0.58), 13.0)]


def test_a_level_that_is_not_a_price_and_a_size_is_dropped():
    book = {"no": [[55, 3], [0, 5], [100, 5], [40, 0], ["x", 2], [60]]}
    assert kalshi_asks(book, "yes") == [(A(0.45), 3.0)]


@pytest.mark.parametrize("book", [None, {}, {"orderbook": {}}, {"orderbook_fp": {}}, {"orderbook": {"yes": None, "no": None}}, {"orderbook_fp": {}, "orderbook": {}}])
def test_an_empty_book_yields_no_asks(book):
    assert kalshi_asks(book, "yes") == [] and kalshi_asks(book, "no") == []
