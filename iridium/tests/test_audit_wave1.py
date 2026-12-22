"""Audit of 21 December 2026, wave 1 (capital). Every expected number is worked by hand in the comment beside it."""
import json
from datetime import timedelta

import pytest

from iridium import sports
from iridium.config import Settings
from iridium.engine import board as B, lens, portfolio, ticket
from iridium.markets import view
from iridium.models import Event, Quote, Snapshot, utcnow
from iridium.signals.scoring import Confluence


def desk(prices, market="totals", sport="nhl", fair=(2.00, 2.00), open_=None, **user):
    """One game through the real pricing path: Pinnacle at `fair`, and per venue the price on Over (or Home)."""
    now = utcnow()
    t, side, other, point = now - timedelta(minutes=1), *(("Over", "Under", 6.5) if market == "totals" else ("Home", "Away", None))
    s = Settings(odds_api_key="")
    for k, v in user.items():
        setattr(s, k, v)
    ev = Event("g1", sport, sport, "Home", "Away", now + timedelta(hours=5))
    qs = [Quote("pinnacle", market, side, fair[0], point, t, t), Quote("pinnacle", market, other, fair[1], point, t, t)]
    for b, d in prices.items():
        qs += [Quote(b, market, side, d, point, t, t), Quote(b, market, other, 1.70, point, t, t)]
    mv = view.build(Snapshot(ev, now, qs), market, three_way=False)
    picks = B.build_picks(ev, sports.get(sport), {market: mv}, [Confluence(side=side, market=market, score=70.0)], [], s, None, now, "live")
    board = B.assemble(picks, s, open_ or {})
    pick = next(p for p in board.picks if p.side == side)
    last = json.loads(json.dumps({"board": board.to_dict()}, default=str))
    return pick, last, s, now


# ------------------------------------------------------------------ C1: the re-quote keeps to the venues the gate allowed
def test_the_stake_stays_at_a_venue_that_settles_like_the_reference():
    # NHL total, fair 0.50. DraftKings 2.06 counts overtime: EV 3.0%, quarter Kelly 0.25 x 0.03 / 1.06 of 1,000 = 7.08.
    # 1xBet 2.27 settles on regulation time: a different bet, shown and never sized, however much better it looks.
    pick, _last, _s, _now = desk({"draftkings": 2.06, "onexbet": 2.27}, my_books=["draftkings", "onexbet"])
    assert (pick.best_venue.venue, pick.stake, pick.eligibility) == ("draftkings", 7.08, "eligible")
    # ESPN Bet's rule has not been read: unknown is not "the same"
    pick, _last, _s, _now = desk({"draftkings": 2.06, "espnbet": 2.10})
    assert (pick.best_venue.venue, pick.stake) == ("draftkings", 7.08)


def test_the_stake_stays_out_of_a_group_the_tripwire_flagged():
    # NBA moneyline, fair 0.50. Three international books at 2.08 sit 4% above the reference together: the group is withheld.
    # DraftKings 2.02 is judged on its own: EV 1.0%, 0.25 x 0.01 / 1.02 of 1,000 = 2.45, and the stake stays there.
    pick, _last, _s, _now = desk({"draftkings": 2.02, "sport888": 2.08, "williamhill": 2.08, "betsson": 2.08}, market="h2h", sport="nba", my_books=["draftkings", "sport888"])
    assert (pick.best_venue.venue, pick.stake) == ("draftkings", 2.45)


# ------------------------------------------------------------------ C2: the ticket and the Lens say the same
def test_the_ticket_and_the_lens_give_no_stake_at_a_venue_on_another_rule():
    pick, last, s, now = desk({"draftkings": 2.06, "onexbet": 2.27}, my_books=["draftkings", "onexbet"])
    t = ticket.build(last, s, pick.selection, now, venue="onexbet", bank=1000.0)
    assert "settlement_basis" in t["reasons"] and t["stake"]["amount"] == 0 and t["eligible"] is False
    assert "settlement_basis" not in ticket.build(last, s, pick.selection, now, venue="draftkings", bank=1000.0)["reasons"]      # the comparable venue is unaffected
    rows = {r["venue"]: r for r in lens.whatif(last, s, pick.selection)["venues"]}
    assert rows["onexbet"]["stake"] == 0 and rows["onexbet"]["kelly_pct"] == 0 and rows["onexbet"]["not_sized"] == "settlement_basis"
    assert rows["draftkings"]["stake"] == 7.08 and rows["draftkings"]["not_sized"] == ""


# ------------------------------------------------------------------ P0-1: exposure that cannot be read is unknown, not zero
class Store_:
    """A store whose journal (or paper) read fails, as a locked database does."""
    def __init__(self, journal=None, paper=None):
        self.journal, self.paper = journal, paper

    def query(self, sql, args=()):
        rows = self.paper if "paper_orders" in sql else self.journal
        if rows is None:
            raise OSError("database is locked")
        return rows


BET = {"event_id": "g9", "side": "Home", "venue": "draftkings", "stake": 50.0, "market": "h2h"}


def test_open_bets_that_cannot_be_read_are_unknown_and_nothing_is_sized():
    ex = portfolio.open_exposure(Store_(journal=None, paper=[]), "live")
    assert ex["unknown"] is True and ex["total"] is None
    # the same board that sizes 7.08 with a readable journal sizes nothing while the journal is unread
    pick, last, _s, _now = desk({"draftkings": 2.06}, open_=ex)
    assert pick.stake == 0 and pick.eligibility == "watch_price" and "exposure_unknown" in pick.reason_codes
    pf = last["board"]["portfolio"]
    assert pf["exposure_unknown"] is True and pf["open"] is None and pf["remaining"] is None and pf["planned"] == 0


def test_a_bad_row_leaves_the_total_unknown_not_partly_counted():
    ex = portfolio.open_exposure(Store_(journal=[BET, dict(BET, stake="fifty")], paper=[]), "live")
    assert ex["unknown"] is True and ex["total"] is None and ex["by_venue"] == {}


def test_a_failed_paper_read_does_not_hide_the_real_bets():
    ex = portfolio.open_exposure(Store_(journal=[BET, BET, BET], paper=None), "live")
    assert ex["total"] == 150.0 and not ex.get("unknown") and ex["paper"]["total"] is None       # 3 x 50


def test_settings_that_cannot_be_read_size_nothing():
    from iridium.engine import scan

    class Locked:
        def query(self, *a, **k):
            raise OSError("database is locked")
        execute = executescript = query

    s = scan.apply_user_settings(Settings(odds_api_key=""), Locked())
    assert s.settings_unread is True
    pick, _last, _s, _now = desk({"draftkings": 2.06}, settings_unread=True)
    assert pick.stake == 0 and "exposure_unknown" in pick.reason_codes


# ------------------------------------------------------------------ P0-2: the stake fits the venue it ends at
VENUE_5 = {"max_venue_exposure_pct": 0.05}       # venue cap 5% of 1,000 = 50


def replan(pick, s, first, open_):
    """Plan this pick again as if the scan had first priced it at `first` (the allocator re-chooses the venue at the final size)."""
    pick.best_venue = next(v for v in pick.all_venues if v.venue == first)
    pick.stake, pick.portfolio, pick.eligibility = 7.08, {}, "eligible"
    return portfolio.allocate([pick], s, open_)


def test_a_better_price_with_less_room_gets_the_smaller_amount():
    # NBA moneyline, fair 0.50. First priced at FanDuel 2.06: EV 3.0%, 0.25 x 0.03 / 1.06 of 1,000 = 7.08.
    # DraftKings 2.10 is the better price (EV 5.0%) but 46 of its 50 cap is in use: 4.00 of room.
    # The rule Aidan chose: the better price at the smaller amount. DraftKings, 4.00, its venue ends at exactly 50.
    pick, _last, s, _now = desk({"fanduel": 2.06, "draftkings": 2.10}, market="h2h", sport="nba", user_limits=VENUE_5)
    summary = replan(pick, s, "fanduel", {"total": 46.0, "n": 1, "by_event": {}, "by_team": {}, "by_venue": {"draftkings": 46.0}})
    assert (pick.best_venue.venue, pick.stake) == ("draftkings", 4.0)
    assert round(pick.ev, 4) == 0.05 and round(pick.edge, 4) == round(0.5 - 1 / 2.10, 4)       # the venue it ends at, not the first one
    plan = pick.portfolio
    assert plan["approved_stake"] == 4.0 and plan["binding"] == "venue" and plan["room_left"]["venue"] == 0.0 and plan["quote"]["total_debit"] == 4.0
    assert summary["planned"] == 4.0 and summary["remaining"] == 100.0                           # 150 - 46 - 4


def test_a_stake_under_the_smallest_order_is_zero_everywhere():
    # 49.40 of DraftKings' 50 in use: 0.60 of room, under the 1.00 minimum order. No stake, and no approved amount left behind.
    pick, _last, _s, _now = desk({"draftkings": 2.10}, market="h2h", sport="nba", user_limits=VENUE_5,
                                 open_={"total": 49.4, "n": 1, "by_event": {}, "by_team": {}, "by_venue": {"draftkings": 49.4}})
    assert pick.stake == 0 and pick.portfolio["approved_stake"] == 0 and "exposure_limit" in pick.reason_codes


# ------------------------------------------------------------------ C4: ticket stakes stay inside the plan the cap was drawn from
def test_a_ticket_never_stakes_more_than_the_plan_approved():
    # The plan approved 2.00 for this contract and 100 of room is left over. The room belongs to the whole board, so three
    # tickets that each claimed it would total far more than the cap on screen. Each ticket stops at its own 2.00.
    from iridium.tests import test_ticket as TT
    t = TT.build(portfolio={"approved_stake": 2.0, "room_left": {"total": 100.0, "event": 4.0}})
    # Kalshi at 0.50: 3 contracts cost 1.50 plus a fee of ceil(0.07 x 3 x 0.5 x 0.5 x 100) / 100 = 0.06, so 1.56. A 4th (2.07) would not fit 2.00.
    assert t["stake"]["amount"] == 1.56
    assert TT.build(portfolio={"approved_stake": 0.0, "room_left": {"total": 100.0}})["stake"]["amount"] == 0      # nothing approved: nothing staked


# ------------------------------------------------------------------ C7, I-1: the order size is counted on the order itself
def test_a_budget_that_buys_a_whole_number_of_contracts_buys_all_of_them():
    # 1.20 at 0.20 with no fee is exactly 6 contracts (1.2 / 0.2 is 5.999... in floating point, which used to buy 5)
    from iridium.markets import bridge
    from iridium.models import VenuePrice
    q = bridge.quote_at_size(VenuePrice(venue="polymarket", decimal=5.0, raw_price=0.20, size=1000.0, fee_rate=0.0), 1.20, Settings(odds_api_key=""), 0.30)
    assert (q["quantity"], q["total_debit"]) == (6.0, 1.20)


def test_the_smallest_order_is_checked_on_the_stake_not_on_the_size_typed_in():
    # Kalshi minimum 5 contracts. The plan allows 2.60: 5 contracts at 0.50 = 2.50 plus a fee of ceil(0.07 x 5 x 0.25 x 100) / 100 = 0.09, so 2.59.
    # Asking to see a 6.00 order walks into the 0.52 level; that display price used to be divided into the stake (2.59 / 0.529 = 4.9 "contracts").
    from iridium.tests import test_ticket as TT
    t = TT.build(asks=((0.50, 5.0), (0.52, 1000.0)), s=TT.settings(kalshi_min_qty=5), size=6.0, portfolio={"approved_stake": 2.60})
    assert t["reasons"] == [] and t["stake"]["amount"] == 2.59
    # and 4 contracts (approved 2.10: 2.00 + 0.07) is under the minimum, whatever size is typed
    t = TT.build(asks=((0.50, 5.0), (0.52, 1000.0)), s=TT.settings(kalshi_min_qty=5), size=2.6, portfolio={"approved_stake": 2.10})
    assert t["stake"]["amount"] == 0 and "smallest order" in t["stake"]["note"]


# ------------------------------------------------------------------ found by the independent review of this wave
def test_unknown_exposure_is_said_on_the_ticket_the_live_view_and_the_plan():
    from iridium.engine.board import project_status
    from iridium.tests import test_ticket as TT
    t = TT.build(portfolio={"approved_stake": 0.0, "binding": "exposure_unknown"})
    assert t["eligible"] is False and "exposure_unknown" in t["reasons"] and t["stake"]["amount"] == 0 and "Worth taking" not in t["verdict"]
    pick, last, s, now = desk({"draftkings": 2.06}, open_={"unknown": True, "total": None, "n": None})
    assert "exposure_unknown" in project_status(last["board"]["picks"][0], s, now)["reasons"]       # the label survives the read at `now`
    assert pick.portfolio["exposure_before"] is None and pick.portfolio["exposure_after"] is None     # unknown, not 0.00


def test_a_stake_does_not_move_to_a_venue_too_full_to_take_the_smallest_order():
    # FanDuel 2.06 takes the whole 7.08. DraftKings 2.10 is the better price but has 0.50 of room, under the 1.00 minimum:
    # moving there would turn a fundable stake into none. It stays at FanDuel.
    pick, _last, s, _now = desk({"fanduel": 2.06, "draftkings": 2.10}, market="h2h", sport="nba", user_limits=VENUE_5)
    replan(pick, s, "fanduel", {"total": 49.5, "n": 1, "by_event": {}, "by_team": {}, "by_venue": {"draftkings": 49.5}})
    assert (pick.best_venue.venue, pick.stake) == ("fanduel", 7.08)


# ------------------------------------------------------------------ C3: an exchange's commission is unknown until its schedule is read
def test_an_exchange_price_is_shown_with_its_fee_unknown_and_is_never_sized():
    # ProphetX shows 2.10 against a fair 0.50. At no fee that is +5.0%; at a 5% commission on winnings it pays 2.045 and is +2.25%;
    # the schedule has not been read, so the fee is unknown, not zero: the price is listed and no stake is put on it.
    pick, _last, _s, _now = desk({"prophetx": 2.10}, market="h2h", sport="nba")
    row = next(v for v in pick.all_venues if v.venue == "prophetx")
    assert row.fee_known is False and pick.stake == 0 and "fee_unknown" in pick.reason_codes
    # a sportsbook beside it is still sized on its own price: DraftKings 2.06, 0.25 x 0.03 / 1.06 of 1,000 = 7.08
    pick, _last, _s, _now = desk({"prophetx": 2.10, "draftkings": 2.06}, market="h2h", sport="nba")
    assert (pick.best_venue.venue, pick.stake) == ("draftkings", 7.08)


def test_the_ticket_and_the_lens_do_not_size_an_exchange_either():
    pick, last, s, now = desk({"prophetx": 2.10, "draftkings": 2.06}, market="h2h", sport="nba")
    t = ticket.build(last, s, pick.selection, now, venue="prophetx", bank=1000.0)
    assert "fee_unknown" in t["reasons"] and t["stake"]["amount"] == 0 and t["eligible"] is False
    row = {r["venue"]: r for r in lens.whatif(last, s, pick.selection)["venues"]}["prophetx"]
    assert row["fee_known"] is False and row["stake"] == 0 and row["ev"] is None       # an EV at "no fee" would be a number nobody can get
