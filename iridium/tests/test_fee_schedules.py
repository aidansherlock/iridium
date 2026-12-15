"""The Polymarket US schedule against its own published table (docs.polymarket.us/fees, read 15 December 2026), and the venue as Iridium prices it."""
from datetime import datetime, timezone

import pytest

from iridium.config import Settings
from iridium.markets import US_MARKETS, book_class, book_name, bridge
from iridium.markets.fees import SCHEDULES, polymarket_us_fee, polymarket_us_rate

BEFORE, AFTER = datetime(2026, 12, 17, 17, 59, tzinfo=timezone.utc), datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("price,taker,maker", [(0.01, 0.13, 0.03), (0.10, 1.02, 0.27), (0.25, 1.78, 0.56), (0.50, 1.92, 0.75), (0.90, 0.63, 0.27)])
def test_combo_fees_match_the_published_table(price, taker, maker):
    assert polymarket_us_fee(price, 100, 0.0695, combo=True, when=BEFORE) == pytest.approx(taker, abs=0.0051)     # the table rounds a half cent to even
    assert round(polymarket_us_fee(price, 100, combo=True, maker=True), 2) == maker


def test_the_combo_change_starts_at_its_published_minute():
    gap = polymarket_us_fee(0.90, 100, 0.0695, combo=True, when=AFTER) - polymarket_us_fee(0.90, 100, 0.0695, combo=True, when=BEFORE)
    assert gap == pytest.approx(0.60 * 0.90 ** 8 * 100 * 0.90 * 0.10, abs=1e-4)


def test_tiers_and_an_unknown_volume_reads_the_dearest():
    assert [polymarket_us_rate(v) for v in (None, 0, 9_999, 10_000, 50_000, 250_000)] == [0.11, 0.11, 0.11, 0.10, 0.09, 0.0695]
    assert all(s["read_on"] and s["source"].startswith("https://") for s in SCHEDULES.values())


def test_polymarket_us_is_a_us_prediction_market_with_a_fee():
    assert bridge.contract_fee("polymarket_us", 0.50, Settings(), 100) == pytest.approx(2.75)       # 0.11 x 100 x 0.25, never zero
    assert book_class("polymarket_us") == "prediction" and "polymarket_us" in US_MARKETS and book_name("polymarket_us") == "Polymarket US"
