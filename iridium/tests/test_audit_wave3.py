"""Audit of 21 December 2026, wave 3 (research accuracy). Every expected number is worked by hand in the comment beside it."""
import pytest

from iridium.data.store import Store
from iridium.journal import Journal


@pytest.fixture()
def j(tmp_path):
    return Journal(Store(tmp_path / "j.sqlite"))


def bet(j, **kw):
    return j.add({"market": "h2h", "side": "Home", "odds_decimal": 2.0, "stake": 100, "venue": "draftkings", "environment": "live", **kw})["id"]


# ------------------------------------------------------------------ T2: a saved selection is not a bet
def test_a_saved_selection_keeps_its_result_and_never_enters_the_record(j):
    j.settle(bet(j), "WIN")                                             # one real bet, won: +100
    for _ in range(2):
        j.settle(bet(j, stake=0, entry_kind="saved_selection"), "LOSS")   # two picks saved to watch, both lost
    rows = j.entries(limit=None, environment="live")
    s = j.summary(rows)
    assert (s.n, s.wins, s.losses, s.win_rate, s.streak) == (1, 1, 0, 1.0, 1)      # 1-0, not 1-2
    assert sum(d["bets"] for d in j.daily(rows)) == 1 and [x["n"] for x in j.breakdown(rows)["by_book"]] == [1]
    assert sorted(r["result"] for r in rows) == ["LOSS", "LOSS", "WIN"]              # the rows themselves are still graded and listed


# ------------------------------------------------------------------ N2: a close is a price captured AFTER the bet
def test_bet_clv_needs_a_close_captured_after_the_bet(tmp_path):
    from datetime import datetime, timedelta, timezone
    from iridium.engine import research
    from iridium.models import Event, Quote, Snapshot
    st = Store(tmp_path / "c.sqlite")
    start = datetime(2026, 11, 8, 18, 0, tzinfo=timezone.utc)
    ev = Event("g1", "nfl", "americanfootball_nfl", "Home", "Away", start, "live", {})
    at = start - timedelta(minutes=60)                                   # the only stored snapshot: one hour before the start
    st.save_snapshot(Snapshot(ev, at, [Quote("pinnacle", "h2h", "Home", 1.91, None, at, at), Quote("pinnacle", "h2h", "Away", 1.91, None, at, at)]))
    row = lambda placed_at, placed_on: {"event_id": "g1", "market": "h2h", "side": "Home", "odds_decimal": 2.10, "venue": "draftkings",
                                        "placed_at": placed_at.isoformat(), "placed_on": placed_on}
    # bet at 2.10 (implied 0.4762) against a no-vig close of 0.50: +0.0238 when the close came after the bet
    early = research.qualified_close(st, row(start - timedelta(minutes=90), "2026-11-08"))
    assert (early["status"], early["clv_points"]) == ("qualified", 0.0238)
    # the same snapshot is the price the bet was made INTO when the bet came 30 minutes after it: that is entry edge, not CLV
    late = research.qualified_close(st, row(start - timedelta(minutes=30), "2026-11-08"))
    assert (late["status"], late["reasons"]) == ("unavailable", ["close_before_bet"])
    # a bet logged two days later but dated three days before the game was placed before the close
    back = research.qualified_close(st, row(start + timedelta(days=2), "2026-11-05"))
    assert back["status"] == "qualified"
