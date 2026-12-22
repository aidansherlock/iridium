"""Venue groups and the board re-read for a venue scope, with no new scan.

The scan stores each contract with every venue's price. Which of those venues the reader can use is a choice that changes
after the scan (a different set of books, a different scope). The board is re-read for that choice from the stored prices:
the best venue in scope, the stake at that price, and the plan under the risk caps. Nothing is fetched, nothing stored is
changed, and the sealed decisions stay as they were written.

(The maker target named in this file's title is not built here: see the report. Two unmerged branches already hold a
maker plan, and a third version would give a second, different target bid for the same contract.)

Hand figures for one game, bankroll 1,000, quarter Kelly, 3% cap per bet, Pinnacle 2.18 / 1.74:
the no-vig probability p of the Sabres is a little under .444. At decimal d the edge per unit is p*d - 1 and the full
Kelly fraction is (p*d - 1) / (d - 1). The tests use the engine's own p and check the arithmetic on top of it."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium import markets, sports
from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine import board as board_mod
from iridium.engine.scan import run_scan
from iridium.markets import view
from iridium.models import Event, Quote, Snapshot
from iridium.signals.scoring import Confluence

A = pytest.approx
NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
START = NOW + timedelta(hours=6)


def settings(**kw):
    base = dict(bankroll=1000.0, kelly_fraction=0.25, max_stake_pct=0.03, venues=["all"], min_stake=1.0, quote_stale_min=30, quote_expire_min=90, odds_api_key="")
    s = Settings(**{**base, **{k: v for k, v in kw.items() if k not in ("my_books", "limited_books")}})
    s.my_books = list(kw.get("my_books", []))                # type: ignore[attr-defined]
    s.limited_books = list(kw.get("limited_books", []))      # type: ignore[attr-defined]
    return s


def game(n, prices):
    """One NHL game: Pinnacle 2.18 / 1.74 and, per venue, the home price (the away price is set well under fair)."""
    home, away = f"Home {n}", f"Away {n}"
    ev = Event(f"g{n}", "nhl", "icehockey_nhl", home, away, START)
    t = NOW - timedelta(minutes=1)
    qs = [Quote("pinnacle", "h2h", home, 2.18, None, t, t), Quote("pinnacle", "h2h", away, 1.74, None, t, t)]
    for book, d in prices.items():
        qs += [Quote(book, "h2h", home, d, None, t, t), Quote(book, "h2h", away, 1.60, None, t, t)]
    return ev, Snapshot(ev, NOW, qs)


def board_of(games, s):
    """The stored board (a plain dict, as a scan leaves it) for these games, scanned with every venue allowed."""
    picks = []
    for ev, snap in games:
        mv = view.build(snap, "h2h", three_way=False)
        assert mv is not None
        picks += board_mod.build_picks(ev, sports.get("nhl"), {"h2h": mv}, [Confluence(side=ev.home, market="h2h", score=70.0)], [], s, None, NOW, "live")
    b = board_mod.assemble(picks, s, {}).to_dict()
    for p in b["picks"]:
        p["scan_at"] = NOW.isoformat()
    return json.loads(json.dumps(b, default=str))


def project(b, s, scope, store=None):
    return board_mod.project_board_scope(b, s, store, NOW, scope)


def by_event(b):
    return {p["event"]["id"]: p for p in b["picks"]}


# ---- the venue groups ---------------------------------------------------------------------------------------------
def test_every_book_in_the_directory_has_a_group():
    rows = {r["key"]: r for r in markets.book_directory()}
    assert {r["group"] for r in rows.values()} == {"us_markets", "us_books", "offshore", "international"}
    for key, group in {"kalshi": "us_markets", "polymarket": "us_markets", "polymarket_us": "us_markets", "novig": "us_markets", "prophetx": "us_markets", "betopenly": "us_markets",
                       "draftkings": "us_books", "fanduel": "us_books", "betmgm": "us_books", "williamhill_us": "us_books", "espnbet": "us_books",
                       "fanatics": "us_books", "betrivers": "us_books", "hardrockbet": "us_books", "ballybet": "us_books", "betparx": "us_books", "fliff": "us_books",
                       "bovada": "offshore", "betonlineag": "offshore", "lowvig": "offshore", "betus": "offshore", "mybookieag": "offshore",
                       "onexbet": "international", "sport888": "international", "marathonbet": "international", "pinnacle": "international", "bet365": "international"}.items():
        assert rows[key]["group"] == group, key
    assert markets.venue_group("unibet_se") == "international" and markets.venue_group("a_book_nobody_listed") == "international"   # unknown is never assumed to be a US venue
    assert "barstool" not in markets.POPULAR_BOOKS and markets.book_name("barstool") == "Barstool"                                  # an old journal row still reads cleanly


def test_books_for_scope():
    us_markets = {"kalshi", "polymarket", "polymarket_us", "novig", "prophetx", "betopenly"}
    assert markets.books_for_scope("us_markets", []) == us_markets
    us_all = markets.books_for_scope("us_all", [])
    assert us_all is not None and us_markets < us_all and {"draftkings", "fanduel", "betmgm"} <= us_all
    assert not us_all & {"bovada", "onexbet", "pinnacle", "unibet_se"}
    assert markets.books_for_scope("my_books", ["DraftKings", "bovada"]) == {"draftkings", "bovada"}
    assert markets.books_for_scope("my_books", []) == us_all                # no list yet: the US set, never every book in the world
    assert markets.books_for_scope("all", ["draftkings"]) is None
    with pytest.raises(ValueError):
        markets.books_for_scope("everything", [])


# ---- the board, re-read for a scope ---------------------------------------------------------------------------------
PRICES = {"onexbet": 2.60, "bovada": 2.45, "draftkings": 2.34, "betopenly": 2.30}


def test_each_scope_takes_its_own_best_venue_and_sizes_the_stake_at_that_price():
    s = settings()
    b = board_of([game(1, PRICES)], s)
    stored = b["picks"][0]
    assert stored["best_venue"]["venue"] == "draftkings"                   # with no list of its own the scan seals a stake at a US venue only
    p = stored["fair_prob"]
    # US markets: the only venue is BetOpenly, an exchange whose commission has not been read. Shown, fee unknown, no stake.
    m = project(b, s, "us_markets")["picks"][0]
    assert m["best_venue"]["venue"] == "betopenly" and m["stake"] == 0 and "fee_unknown" in m["reason_codes"]
    for scope, venue, d in (("all", "onexbet", 2.60), ("us_all", "draftkings", 2.34)):
        out = project(b, s, scope)
        got = out["picks"][0]
        assert out["scope"] == scope
        assert got["best_venue"]["venue"] == venue and got["best_venue"]["decimal"] == d, scope
        assert got["ev"] == A(p * d - 1, abs=1e-9)
        stake = min(0.25 * (p * d - 1) / (d - 1), 0.03) * 1000.0
        assert got["stake"] == A(stake, abs=0.011), scope
        assert out["portfolio"]["planned"] == A(got["stake"], abs=1e-9)
        assert got["eligibility"] == "eligible"


def test_my_venues_is_the_readers_own_list_and_a_limited_book_is_never_used():
    b = board_of([game(1, PRICES)], settings())
    mine = project(b, settings(my_books=["bovada", "betopenly"]), "my_books")["picks"][0]
    assert mine["best_venue"]["venue"] == "bovada"
    limited = project(b, settings(my_books=["bovada", "betopenly"], limited_books=["bovada"]), "my_books")["picks"][0]
    assert limited["best_venue"]["venue"] == "betopenly"
    auto_mine = project(b, settings(my_books=["bovada"]), "auto")
    assert auto_mine["scope"] == "my_books" and auto_mine["picks"][0]["best_venue"]["venue"] == "bovada"
    auto_none = project(b, settings(), "auto")
    assert auto_none["scope"] == "us_all" and auto_none["picks"][0]["best_venue"]["venue"] == "draftkings"


def test_a_contract_with_no_venue_in_scope_has_no_stake_and_says_why():
    b = board_of([game(1, {"onexbet": 2.60})], settings())
    got = project(b, settings(), "us_all")["picks"][0]
    assert got["stake"] == 0 and got["best_venue"] is None
    assert "no_price_at_my_books" in got["reason_codes"] and got["eligibility"] == "watch_price"
    assert got["best_anywhere"]["venue"] == "onexbet"                      # the price is still shown; it is only not counted


def test_a_scope_frees_the_cap_that_an_out_of_scope_book_was_using():
    # five games where only an offshore book shows a large edge take the whole 150 cap (5 x the 3% bet cap); the sixth game's
    # US price then gets nothing. In the US scope those five are not counted and the sixth is sized.
    s = settings()
    games = [game(n, {"onexbet": 3.20}) for n in range(1, 6)] + [game(6, {"draftkings": 2.34})]
    b = board_of(games, s)
    everything = project(b, s, "all")
    assert everything["portfolio"]["planned"] == A(150.0) and everything["portfolio"]["remaining"] == A(0.0)
    assert by_event(everything)["g6"]["stake"] == 0 and "exposure_limit" in by_event(everything)["g6"]["reason_codes"]
    us = project(b, s, "us_all")
    six = by_event(us)["g6"]
    assert six["stake"] > 1 and six["best_venue"]["venue"] == "draftkings" and "exposure_limit" not in six["reason_codes"]
    assert us["portfolio"]["planned"] == A(six["stake"]) and not us["portfolio"]["binding_counts"]
    assert all(by_event(us)[f"g{n}"]["stake"] == 0 for n in range(1, 6))


def test_reading_for_a_scope_changes_nothing_that_was_stored(tmp_path):
    s = settings()
    b = board_of([game(1, PRICES), game(2, {"onexbet": 3.20})], s)
    before = json.dumps(b, sort_keys=True)
    store = Store(tmp_path / "iridium.sqlite")
    rows = lambda: [tuple(r) for r in store.query("SELECT * FROM decisions")]
    was = rows()
    for scope in ("us_markets", "us_all", "my_books", "all", "auto"):
        project(b, s, scope, store)
    assert json.dumps(b, sort_keys=True) == before
    assert rows() == was


def test_an_unknown_scope_is_refused():
    with pytest.raises(ValueError):
        project(board_of([game(1, PRICES)], settings()), settings(), "everything")


# ---- the route --------------------------------------------------------------------------------------------------------
@pytest.fixture
def desk(tmp_path, monkeypatch):
    wire = []
    import urllib.request

    def refuse(req, *a, **k):
        wire.append(getattr(req, "full_url", str(req)))
        raise AssertionError("a request reached the wire: " + wire[-1])

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    st = Store(s.db_path)
    run_scan(s, st, ["nba", "nhl"], mode="demo", log_to_ledger=True, settle=False)
    return create_app(s).client(), st, wire


def test_the_board_route_takes_a_scope_and_spends_nothing(desk):
    c, st, wire = desk
    decisions = lambda: [tuple(r) for r in st.query("SELECT * FROM decisions ORDER BY id")]
    was = decisions()
    credits = c.get("/api/status").json().get("credits_remaining")
    plain = c.get("/api/board").json()
    assert plain["scope"] == "us_all" and [x["key"] for x in plain["available_scopes"]] == ["us_markets", "us_all", "my_books", "all"]
    for scope in ("us_markets", "us_all", "my_books", "all"):
        r = c.get("/api/board?scope=" + scope)
        assert r.status_code == 200
        b = r.json()
        assert b["scope"] == scope and {"picks", "portfolio", "as_of", "current_counts", "available_scopes"} <= set(b)
        assert len(b["picks"]) == len(plain["picks"])
        allowed = markets.books_for_scope(scope, [])
        for p in b["picks"]:
            v = p["best_venue"]
            assert v is None or allowed is None or v["venue"] in allowed or v["venue"].startswith("demo_"), (scope, v["venue"])
            assert p["stake"] == 0 or p["current"]["eligibility"] in ("eligible", "research_only")
        assert b["portfolio"]["planned"] == A(sum(p["stake"] for p in b["picks"]), abs=0.011)
    assert c.get("/api/board?scope=everything").status_code == 400
    assert decisions() == was                                            # the sealed record is as the scan wrote it
    assert c.get("/api/status").json().get("credits_remaining") == credits
    assert wire == []                                                    # commercial mode, and any mode: reading a scope asks nobody


def test_all_global_reads_every_venue_from_the_stored_prices_and_the_scan_seals_none_of_it():
    s = settings()
    b = board_of([game(1, PRICES), game(2, {"onexbet": 3.20})], s)
    sealed = {p["event"]["id"]: p for p in b["picks"]}
    assert sealed["g2"]["stake"] == 0 and sealed["g2"]["reason_codes"] == ["no_price_at_my_books"]     # priced only outside the US venues: recorded, not sized
    out = {p["event"]["id"]: p for p in project(b, s, "all")["picks"]}
    assert out["g1"]["best_venue"]["venue"] == "onexbet" and out["g2"]["best_venue"]["venue"] == "onexbet" and out["g2"]["stake"] > 0
    assert {p["event"]["id"]: p for p in b["picks"]} == sealed                                         # the stored board is untouched


def test_a_contract_with_an_undeclared_settlement_still_reads_unverified():
    # the scan could not compare it (the venue has not said how a tie settles). Nothing about the passing of time settles that,
    # so the read-time state must not soften it to an ordinary price watch.
    t = (NOW - timedelta(minutes=1)).isoformat()
    d = {"commence": START.isoformat(), "stake": 0.0, "ev": 0.0, "eligibility": "unverified", "reason_codes": ["settlement_unknown"], "freshness": {},
         "best_venue": {"venue": "kalshi", "verification": "book_read", "source_ts": t, "captured_ts": t, "fee_known": True}}
    cur = board_mod.project_status(d, settings(), NOW)
    assert cur["eligibility"] == "unverified" and "settlement_unknown" in cur["reasons"] and cur["changed"] is False
    d["reason_codes"] = ["contract_mismatch"]
    assert board_mod.project_status(d, settings(), NOW)["eligibility"] == "unverified"
