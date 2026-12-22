"""A price that settles under another rule than the reference is shown, never sized, never opened as a paper order.

The slate is six real NHL games as the live scan of 27 November 2026 priced them (docs/audit/SETTLEMENT-BASIS-2026-12.md):
five European books priced Over 6.5 at 2.05 to 2.27 while Pinnacle and every US book priced it at 1.80 to 1.93, because their
total stops at 60 minutes and Pinnacle's counts overtime. Before the fix that scan opened six paper orders at those books."""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data.providers import Provider
from iridium.data.store import Store
from iridium.engine import scan
from iridium.models import Event, Quote, Snapshot, parse_iso, utcnow
from iridium.stats.profile import TeamProfile

SLATE = json.loads((Path(__file__).parent / "fixtures" / "nhl_slate_2026_11_27.json").read_text(encoding="utf-8"))
APART = {"onexbet", "unibet_nl", "marathonbet", "coolbet", "tipico_de"}


class Replay(Provider):
    """The stored slate, with every clock moved so that the scan moment is now."""
    name = "replay"

    def __init__(self, store, drop=()):
        self.store, self.drop = store, set(drop)
        self.shift = utcnow() - parse_iso(SLATE["scan_at"])
        self.rows = {e["id"]: e for e in SLATE["events"]}

    def events(self, sport):
        return [Event(e["id"], "nhl", e["league"], e["home"], e["away"], parse_iso(e["commence"]) + self.shift, "live") for e in SLATE["events"]] if sport == "nhl" else []

    def capture(self, event):
        ts = parse_iso(SLATE["scan_at"]) + self.shift
        quotes = [Quote(book, market, outcome, dec, point, (parse_iso(src) + self.shift) if src else None, ts, tie_rule=tie)
                  for _ts, book, market, outcome, dec, point, src, tie in self.rows[event.id]["quotes"] if book not in self.drop]
        snap = Snapshot(event, ts, quotes)
        self.store.save_snapshot(snap)
        return snap

    def profiles(self, event):
        today = utcnow().date()
        return TeamProfile("nhl", event.home, today, today, source="none"), TeamProfile("nhl", event.away, today, today, source="none")


@pytest.fixture()
def scanned(tmp_path):
    s = Settings(db_path=tmp_path / "d.sqlite", demo=False, odds_api_key="")
    store = Store(s.db_path)
    return store, scan.run_scan(s, store, ["nhl"], "live", provider=Replay(store))


def test_the_six_real_games_open_no_paper_order_at_a_book_that_stops_at_sixty_minutes(scanned):
    store, res = scanned
    orders = [dict(r) for r in store.query("SELECT venue, market, side FROM paper_orders")]
    assert [o for o in orders if o["venue"] in APART] == []
    staked = [dict(r) for r in store.query("SELECT venue FROM decisions WHERE stake > 0")]
    assert [d for d in staked if d["venue"] in APART] == []


def test_a_gap_against_a_regulation_time_price_is_no_longer_a_signal_at_all(scanned):
    # Until the audit's C9 fix these six Overs reached the board (unsized, with the reason shown) because the "value gap" was read
    # against a book that settles at sixty minutes. That gap compares two different bets, so it is no evidence: no signal fires,
    # and with no other evidence on the slate no pick is formed. The per-price verdict itself is tested below (item B onwards).
    store, res = scanned
    assert [p for p in res.board.picks if p.market == "totals" and p.side == "Over"] == []
    assert store.query("SELECT COUNT(*) FROM signal_ledger WHERE type='value_gap'")[0][0] == 0


# ------------------------------------------------------------------ item C: the venue scope applies to what gets sealed
def _side(prices, fair=0.55):
    from iridium.markets.view import OutcomeView
    now = utcnow()
    return OutcomeView("Home", None, fair=fair, fair_source="pinnacle", ref_ts=now, quotes=[Quote(b, "h2h", "Home", d, None, now, now) for b, d in prices.items()])


def _priced(prices, **user):
    from iridium.markets import bridge
    s = Settings(odds_api_key="")
    for k, v in user.items():
        setattr(s, k, v)
    return bridge.best_for(_side(prices), s, utcnow(), utcnow() + timedelta(hours=5), "nba")


def test_with_no_list_of_your_own_a_stake_needs_a_us_venue():
    r = _priced({"williamhill": 2.10, "draftkings": 1.70})                 # the only price with value is at a UK book
    assert r["best_anywhere"].venue == "williamhill"                        # the decision still records the best price anywhere
    assert r["stake"] == 0 and (r["best"] is None or r["best"].venue == "draftkings")
    r = _priced({"williamhill": 2.10})
    assert r["stake"] == 0 and r["reasons"] == ["no_price_at_my_books"] and "My Venues" in r["stake_note"]


def test_a_us_venue_with_value_is_still_sized_and_a_named_book_is_the_readers_choice():
    r = _priced({"williamhill": 2.10, "draftkings": 2.00})
    assert r["best"].venue == "draftkings" and r["stake"] > 0
    r = _priced({"williamhill": 2.10, "draftkings": 1.70}, my_books=["williamhill"])
    assert r["best"].venue == "williamhill" and r["stake"] > 0


def test_the_replayed_slate_seals_no_stake_outside_the_us_venues(scanned):
    from iridium.markets import US_BOOKS, US_MARKETS
    store, _res = scanned
    for table in ("paper_orders", "decisions"):
        outside = [r["venue"] for r in store.query(f"SELECT venue FROM {table} WHERE stake > 0") if r["venue"] not in US_BOOKS | US_MARKETS]
        assert outside == [], table


# ------------------------------------------------------------------ item D: the tripwire needs no registry
def test_three_books_of_one_group_all_far_above_the_reference_get_no_stake():
    from iridium.markets import bridge
    # NBA is in no registry entry. Three international books sit 9% above Pinnacle's no-vig price on the same side:
    prices = {"sport888": 2.00, "williamhill": 1.99, "betsson": 1.98, "draftkings": 1.75}
    assert bridge.suspect_groups(_side(prices)) == {"international"}
    r = _priced(prices, my_books=["sport888", "draftkings"])
    assert r["stake"] == 0 and r["best"].venue == "draftkings"            # the group is withheld; the other venue is judged on its own price
    r = _priced(prices, my_books=["sport888"])
    assert r["stake"] == 0 and r["reasons"] == ["settlement_suspect"] and "possibly a different settlement rule" in r["stake_note"]


def test_two_books_or_a_small_gap_do_not_trip_it():
    from iridium.markets import bridge
    assert bridge.suspect_groups(_side({"sport888": 2.00, "williamhill": 1.99, "draftkings": 1.75})) == set()                    # two books
    assert bridge.suspect_groups(_side({"sport888": 1.87, "williamhill": 1.86, "betsson": 1.86})) == set()                       # 2.9% and under
    assert bridge.suspect_groups(_side({"sport888": 2.00, "draftkings": 2.00, "bovada": 2.00})) == set()                         # three groups, one book each
    r = _priced({"sport888": 2.00, "williamhill": 1.99, "draftkings": 1.75}, my_books=["sport888"])
    assert r["stake"] > 0


def test_decisions_made_under_the_new_rules_carry_their_own_policy_version(scanned):
    store, _res = scanned
    from iridium.engine import board
    assert board.POLICY_VERSION == "decision-policy/5"
    assert {r["policy_version"] for r in store.query("SELECT policy_version FROM decisions")} <= {"decision-policy/5"}      # this slate seals none since C9; any it did would carry the version


# ------------------------------------------------------------------ a game that has started is not scanned
def test_a_game_already_being_played_writes_nothing_to_the_ledger(tmp_path):
    """On 21 November 2026 a scan priced two NBA games 26 and 56 minutes after tip-off: live book prices beside Pinnacle's
    read as 100% edges and 23 signal rows were sealed for games that could never be close-graded."""
    s = Settings(db_path=tmp_path / "d.sqlite", demo=False, odds_api_key="")
    store = Store(s.db_path)
    live_id = SLATE["events"][0]["id"]

    class InPlay(Replay):
        def events(self, sport):
            evs = super().events(sport)
            for e in evs:
                if e.id == live_id:
                    e.commence = utcnow() - timedelta(minutes=26)
            return evs

    res = scan.run_scan(s, store, ["nhl"], "live", provider=InPlay(store))
    for table in ("signal_ledger", "decisions", "quotes", "model_forecasts"):
        assert store.query(f"SELECT COUNT(*) FROM {table} WHERE event_id=?", (live_id,))[0][0] == 0, table
    assert store.query("SELECT COUNT(DISTINCT event_id) FROM signal_ledger")[0][0] == 5        # the other five games are scanned as before
    assert res.data_health["sports"]["nhl"]["started"] == 1 and res.data_health["sports"]["nhl"]["analysed"] == 5
