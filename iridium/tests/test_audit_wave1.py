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
