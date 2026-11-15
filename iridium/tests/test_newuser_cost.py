"""Fix 3 of the new-user round: what a scan costs, what the free plan covers, and a warning before a scan runs past it."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data import http as http_mod
from iridium.data.store import Store
from iridium.newuser import cost


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("the cost picture must never make a network request")
    monkeypatch.setattr(http_mod.Http, "request", no_network)
    db = tmp_path / "iridium.sqlite"
    s = Settings(db_path=db, odds_api_key="", sports=["nfl", "nba", "nhl"], odds_regions="us,eu,us_ex", odds_markets="h2h,spreads,totals", auto_rescan_min=0, credits_reserve=50)
    return create_app(s), s, Store(db)


def test_iridium_is_free_and_says_so(desk):
    app, _s, _st = desk
    c = app.client().get("/api/cost").json()
    assert c["price"] == {"iridium": "free in the beta", "subscription": False, "card_on_file": False}
    assert c["free_tier"] == 500


def test_a_scan_is_priced_and_the_free_plan_is_counted_in_scans(desk):
    app, _s, _st = desk
    c = app.client().get("/api/cost").json()
    # three leagues x three regions x three markets, plus the scores call per league
    assert c["leagues"] == 3 and c["regions"] == 3 and c["markets"] == 3
    assert c["per_scan"] >= 27
    assert c["free_scans_per_month"] == 500 // c["per_scan"]
    assert c["free_scans_per_week"] == (c["free_scans_per_month"] * 7) // 30
    # fewer leagues cost less, and the count follows
    one = app.client().get("/api/cost?sports=nba").json()
    assert one["leagues"] == 1 and one["per_scan"] * 3 == c["per_scan"]
    assert one["free_scans_per_month"] == 500 // one["per_scan"]


def test_it_is_answered_with_no_key_and_spends_nothing(desk):
    app, s, st = desk
    assert not s.live_possible
    assert app.client().get("/api/cost").status_code == 200       # the fixture fails the test if anything reaches the network
    assert st.meta_get("odds_api_remaining") in (None, "")


def test_no_warning_while_nothing_is_known_or_plenty_is_left(desk):
    app, s, st = desk
    c = cost.plan(s, st)
    assert c["remaining"] is None and c["warn"] is False and c["free_plan"] is None
    st.meta_set("odds_api_remaining", "400"); st.meta_set("odds_api_used", "100")
    c = cost.plan(s, st)
    assert c["free_plan"] is True and c["warn"] is False


def test_a_scan_that_needs_more_than_is_left_is_flagged_before_it_runs(desk):
    app, s, st = desk
    per = cost.plan(s, st)["per_scan"]
    st.meta_set("odds_api_remaining", str(per - 1)); st.meta_set("odds_api_used", str(500 - (per - 1)))
    c = app.client().get("/api/cost").json()
    assert c["short"] is True and c["warn"] is True and c["free_plan"] is True and c["remaining"] == per - 1


def test_a_scan_that_would_break_the_reserve_is_flagged_too(desk):
    app, s, st = desk
    per = cost.plan(s, st)["per_scan"]
    st.meta_set("odds_api_remaining", str(per + 10)); st.meta_set("odds_api_used", "0")     # fits, but leaves 10, under the reserve of 50
    c = cost.plan(s, st)
    assert c["short"] is False and c["under_reserve"] is True and c["warn"] is True


def test_a_paid_plan_is_not_called_the_free_one(desk):
    app, s, st = desk
    st.meta_set("odds_api_remaining", "19000"); st.meta_set("odds_api_used", "1000")
    c = cost.plan(s, st)
    assert c["free_plan"] is False and c["warn"] is False


def test_automatic_scans_are_added_up_for_the_month(tmp_path):
    db = tmp_path / "iridium.sqlite"
    s = Settings(db_path=db, odds_api_key="", sports=["nba"], auto_rescan_min=30)
    c = cost.plan(s, Store(db))
    assert c["automation"]["monthly_up_to"] == int(c["per_scan"] * 1440)      # 30 days of one scan every 30 minutes
    assert c["automation"]["over_free_tier"] is True
    assert cost.plan(Settings(db_path=db, odds_api_key="", sports=["nba"], auto_rescan_min=0), Store(db))["automation"] is None
