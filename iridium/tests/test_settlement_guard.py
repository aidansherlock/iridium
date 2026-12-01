"""A three-way regulation line is a different contract from a two-way line that includes overtime.

Pinnacle's NHL moneyline settles with overtime and the shootout. A European book's 1X2 line (home, away, draw) settles at
sixty minutes, so its home price of 2.95 is for a narrower event than Pinnacle's 2.18. Set beside the Pinnacle no-vig
probability it looks like a 30% edge that is not there. Such a line must never enter a two-way market view: not as a price,
not as a best venue, not as a cent of the plan.

Hand check of the clean venue: Pinnacle 2.18 / 1.74 gives implied .4587 and .5747. At 2.30 the Sabres pay more than fair
(about .44), a small real edge; at 2.95 they would pay about thirty points more than fair."""
from datetime import datetime, timedelta, timezone

from iridium import sports
from iridium.config import Settings
from iridium.engine import board as board_mod
from iridium.markets import view
from iridium.models import Event, Quote, Snapshot
from iridium.signals.scoring import Confluence

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
START = NOW + timedelta(hours=6)
HOME, AWAY = "Buffalo Sabres", "Edmonton Oilers"


def settings(**kw):
    base = dict(bankroll=1000.0, kelly_fraction=0.25, max_stake_pct=0.03, venues=["all"], min_stake=1.0, quote_stale_min=30, quote_expire_min=90)
    return Settings(**{**base, **kw})


def q(book, outcome, decimal):
    t = NOW - timedelta(minutes=1)
    return Quote(book, "h2h", outcome, decimal, None, t, t)


def nhl(*extra):
    ev = Event("nhl-buf-edm", "nhl", "icehockey_nhl", HOME, AWAY, START)
    quotes = [q("pinnacle", HOME, 2.18), q("pinnacle", AWAY, 1.74),
              q("unibet_se", HOME, 2.95), q("unibet_se", AWAY, 2.05), q("unibet_se", "Draw", 4.20),
              q("betopenly", HOME, 2.30), q("betopenly", AWAY, 1.68), *extra]
    return ev, Snapshot(ev, NOW, quotes)


def two_way(snap):
    mv = view.build(snap, "h2h", three_way=False)
    assert mv is not None
    return mv


def books(mv, side=HOME):
    return sorted({x.book for x in mv.outcomes[side].quotes})


def test_a_three_way_regulation_line_is_not_in_a_two_way_view():
    _, snap = nhl()
    mv = two_way(snap)
    assert books(mv) == ["betopenly", "pinnacle"]
    assert books(mv, AWAY) == ["betopenly", "pinnacle"]
    assert "Draw" not in mv.outcomes


def test_a_two_outcome_line_that_names_a_draw_is_not_a_two_way_line():
    # a book that sent only "home" and "Draw" (or "Tie", or "X") is still quoting the regulation market
    for label in ("Draw", " tie ", "X"):
        _, snap = nhl(q("onexbet", HOME, 2.90), q("onexbet", label, 4.10))
        assert "onexbet" not in books(two_way(snap)), label


def test_the_three_way_line_never_becomes_the_best_venue_or_a_cent_of_the_plan():
    ev, snap = nhl()
    s = settings()
    mv = two_way(snap)
    conf = Confluence(side=HOME, market="h2h", score=70.0)
    picks = board_mod.build_picks(ev, sports.get("nhl"), {"h2h": mv}, [conf], [], s, None, NOW, "live")
    b = board_mod.assemble(picks, s, {})
    assert len(b.picks) == 1
    p = b.picks[0]
    assert [v.venue for v in p.all_venues] == ["betopenly", "pinnacle"]
    assert p.best_venue is not None and p.best_venue.venue == "betopenly" and p.best_venue.decimal == 2.30
    assert p.eligibility == "eligible" and 0 < p.ev < 0.05                 # the real edge at 2.30, a few points: nowhere near thirty
    assert 1.0 <= p.stake < 10.0                                           # quarter Kelly on a small edge, not the 3% cap a false 30% edge takes
    assert b.portfolio["planned"] == p.stake
    assert "unibet_se" not in str(p.to_dict())


def test_a_three_way_market_takes_three_outcomes_and_only_three():
    ev = Event("epl-ars-che", "soccer", "soccer_epl", "Arsenal", "Chelsea", START)
    three = [q("pinnacle", "Arsenal", 2.10), q("pinnacle", "Chelsea", 3.60), q("pinnacle", "Draw", 3.50)]
    two = [q("drawnobet", "Arsenal", 1.55), q("drawnobet", "Chelsea", 2.45)]           # draw no bet: another contract again
    mv = view.build(Snapshot(ev, NOW, three + two), "h2h", three_way=True)
    assert mv is not None
    assert books(mv, "Arsenal") == ["pinnacle"] and "Draw" in mv.outcomes
