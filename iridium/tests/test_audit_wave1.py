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
    # NBA moneyline, fair 0.50. Three US sportsbooks at 2.08 sit 4% above the reference together: the group is withheld.
    # Novig 2.02 is alone in its group: EV 1.0%, 0.25 x 0.01 / 1.02 of 1,000 = 2.45, and it stays there.
    pick, _last, _s, _now = desk({"novig": 2.02, "draftkings": 2.08, "fanduel": 2.08, "betmgm": 2.08}, market="h2h", sport="nba")
    assert (pick.best_venue.venue, pick.stake) == ("novig", 2.45)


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
