"""Fix 2 of the new-user round: a sportsbook marked as limited is never a usable price and never gets a stake."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine.scan import apply_user_settings, run_scan
from iridium.journal import Journal
from iridium.markets import bridge


@pytest.fixture()
def desk(tmp_path):
    db = tmp_path / "iridium.sqlite"
    s = Settings(db_path=db, odds_api_key="")
    run_scan(s, Store(db), ["nba", "nhl", "nfl"], mode="demo", log_to_ledger=False, settle=False)
    app = create_app(s)
    return app, app.client(), s, db


def test_the_setting_is_stored_clean(desk):
    _app, c, _s, _db = desk
    assert c.get("/api/settings").json()["limited_books"] == []
    saved = c.post("/api/settings", json={"limited_books": [" DraftKings ", "fanduel", "", "draftkings"]}).json()
    assert saved["limited_books"] == ["draftkings", "fanduel"]
    assert c.get("/api/status").json()["user"]["limited_books"] == ["draftkings", "fanduel"]
    assert c.post("/api/settings", json={"limited_books": []}).json()["limited_books"] == []


def test_a_limited_book_is_left_out_of_the_usable_prices(desk):
    _app, _c, s, db = desk

    class V:                                    # the two attributes allowed() reads
        def __init__(self, venue):
            self.venue = venue

    quotes = [V("draftkings"), V("fanduel"), V("pinnacle")]
    assert [v.venue for v in bridge.allowed(quotes, s)] == ["draftkings", "fanduel", "pinnacle"]
    Journal(Store(db)).save_settings({"limited_books": ["draftkings"]})
    mine = apply_user_settings(s, Store(db))
    assert mine.limited_books == ["draftkings"]
    assert [v.venue for v in bridge.allowed(quotes, mine)] == ["fanduel", "pinnacle"]
    # with "my books" chosen as well, the limited one still drops out
    Journal(Store(db)).save_settings({"my_books": ["draftkings", "fanduel"]})
    assert [v.venue for v in bridge.allowed(quotes, apply_user_settings(s, Store(db)))] == ["fanduel"]


def test_marking_a_book_takes_the_stake_off_its_rows_at_once_and_the_next_scan_prices_elsewhere(desk):
    _app, c, s, db = desk
    board = c.get("/api/board").json()
    priced = [p for p in board["picks"] if p.get("best_venue")]
    assert priced, "the demo board should have priced rows"
    book = priced[0]["best_venue"]["venue"].lower()
    c.post("/api/settings", json={"limited_books": [book]})
    # at once, with no new scan, in the reader's own venue scope: no row is priced at that book any more
    scoped = c.get("/api/board").json()
    assert all((p.get("best_venue") or {}).get("venue", "").lower() != book for p in scoped["picks"])
    # and on the board as the scan left it (All Global): every stored row whose best price was at that book is no longer actionable
    after = c.get("/api/board?scope=all").json()
    hit = [p for p in after["picks"] if p.get("best_venue") and p["best_venue"]["venue"].lower() == book]
    assert hit
    for p in hit:
        assert p["current"]["actionable"] is False
        assert "no_price_at_my_books" in p["current"]["reasons"]
    others = [p for p in after["picks"] if p.get("best_venue") and p["best_venue"]["venue"].lower() != book]
    assert all("no_price_at_my_books" not in p["current"]["reasons"] for p in others)
    # the Lens's venue ladder leaves the book out, so no stake is worked out there
    import urllib.parse
    w = c.get("/api/whatif?selection_key=" + urllib.parse.quote(hit[0]["selection_key"]))
    assert w.status_code == 200
    ladder = w.json()["venues"]
    assert ladder and all(str(r.get("venue", "")).lower() != book for r in ladder)
    # the next scan never chooses that book
    run_scan(s, Store(db), ["nba", "nhl", "nfl"], mode="demo", log_to_ledger=False, settle=False)
    again = create_app(s).client().get("/api/board").json()
    assert all((p.get("best_venue") or {}).get("venue", "").lower() != book for p in again["picks"])
    assert any(p.get("best_venue") for p in again["picks"]), "other books are still priced"


def test_untick_brings_the_book_back(desk):
    _app, c, _s, _db = desk
    board = c.get("/api/board").json()
    book = next(p["best_venue"]["venue"].lower() for p in board["picks"] if p.get("best_venue"))
    c.post("/api/settings", json={"limited_books": [book]})
    c.post("/api/settings", json={"limited_books": []})
    after = c.get("/api/board").json()
    assert all("no_price_at_my_books" not in p["current"]["reasons"] or p["reason_codes"].count("no_price_at_my_books") for p in after["picks"] if p.get("best_venue"))
