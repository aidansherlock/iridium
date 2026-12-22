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


# ------------------------------------------------------------------ N1: a venue contract settles a tie by its own rule
def test_a_tie_is_graded_by_the_venues_own_rule_and_an_unknown_rule_is_left_pending(tmp_path):
    import json
    from datetime import datetime, timezone
    from iridium.engine import settle
    from iridium.models import Event, selection_key
    st = Store(tmp_path / "t.sqlite")
    j = Journal(st)
    ev = Event("tie", "nfl", "americanfootball_nfl", "Home", "Away", datetime(2026, 11, 8, 18, 0, tzinfo=timezone.utc), "live", {})
    st.upsert_event(ev)
    add = lambda **kw: j.add({"market": "h2h", "side": "Home", "odds_decimal": 2.5, "stake": 100, "event_id": "tie", "environment": "live", **kw})["id"]
    book = add(venue="draftkings")
    loss = add(venue="kalshi", quote={"book": "kalshi", "tie_rule": "loss"})
    half = add(venue="kalshi", quote={"book": "kalshi", "tie_rule": "half"})
    unknown = add(venue="kalshi")
    for venue, rule in (("draftkings", None), ("kalshi", "loss")):
        st.execute("INSERT INTO decisions(created,scan_id,environment,run_id,sport,event_id,selection_key,market,side,point,venue,decimal,stake,eligibility,payload) "
                   "VALUES('2026-11-08T12:00:00+00:00',1,'live','live','nfl','tie',?,'h2h','Home',NULL,?,2.5,100,'eligible',?)",
                   (selection_key("tie", "h2h", "Home", None) + venue, venue, json.dumps({"best_venue": {"venue": venue, "tie_rule": rule}})))
    st.save_result("tie", 20, 20)                                       # a tied NFL game: a sportsbook moneyline refunds the stake
    j.settle_from_results("live")
    settle.settle_decisions(st, "live")
    got = lambda rid: (j.get(rid)["result"], j.get(rid)["profit"])
    assert got(book) == ("PUSH", 0.0)
    assert got(loss) == ("LOSS", -100.0)                                # the YES share loses on a tie
    assert got(half) == ("PUSH", 25.0)                                  # resolves 50-50: 100 x (0.5 x 2.5 - 1) = +25
    assert got(unknown) == ("PENDING", None)                            # the contract's tie rule was never recorded: not guessed
    assert [r["result"] for r in st.query("SELECT result FROM decisions ORDER BY id")] == ["PUSH", "LOSS"]
    # a row already settled PUSH at a venue that may not refund is listed for review, never rewritten
    j.settle(unknown, "PUSH")
    assert [x["id"] for x in settle.tie_review(st, "live")["journal"]] == [unknown] and got(unknown) == ("PUSH", 0.0)


# ------------------------------------------------------------------ P0-4: a Protected contract is not graded as the ordinary one
def test_which_contract_a_journal_prop_bet_bought():
    from iridium.engine.propgrade import bet_protected
    plain = {"prop_key": "k", "book": "kalshi", "contract_id": "TD-1", "flags": ""}
    prot = {"prop_key": "k", "book": "kalshi", "contract_id": "TD-1P", "flags": "protected"}
    bet = lambda **q: {"venue": "kalshi", "quote_json": __import__("json").dumps(q) if q else None}
    assert bet_protected(bet(contract_id="TD-1P"), "k", [plain, prot]) is True          # the saved quote names the Protected contract
    assert bet_protected(bet(contract_id="TD-1"), "k", [plain, prot]) is False
    assert bet_protected(bet(), "k", [plain, prot]) is None                             # typed by hand, both exist: cannot tell which was bought
    assert bet_protected(bet(), "k", [plain]) is False                                  # no Protected contract was offered on this proposition
    assert bet_protected({"venue": "draftkings", "quote_json": None}, "k", [plain, prot]) is False     # a sportsbook has no such contract


def test_a_hand_typed_bet_where_a_protected_contract_exists_is_left_pending(tmp_path):
    from iridium.tests import test_prop_grading as g
    world = g.world.__wrapped__(tmp_path) if hasattr(g.world, "__wrapped__") else g.world.__pytest_wrapped__.obj(tmp_path)
    _s, store, _ev, _nfl, bets = world
    cols = [r[1] for r in store.query("PRAGMA table_info(prop_quotes)") if r[1] != "id"]
    row = dict(store.query("SELECT * FROM prop_quotes WHERE book='kalshi' AND prop_key LIKE '%|TD|%' AND prop_key LIKE '%00-07%' LIMIT 1")[0])
    row.update(contract_id="KXTD-VANCE-P", flags="protected")
    store.execute(f"INSERT INTO prop_quotes({','.join(cols)}) VALUES({','.join('?' * len(cols))})", tuple(row[c] for c in cols))
    g.settle(world, g.T_EXPIRED)
    assert Journal(store).get(bets["vance"])["result"] == "PENDING"                     # was settled as the ordinary contract
    assert Journal(store).get(bets["hale"])["result"] != "PENDING"                      # a sportsbook bet in the same game still settles
    # a row settled before this rule is listed for review and left as it is
    from iridium.engine import propgrade
    Journal(store).settle(bets["vance"], "LOSS", by="prop_stats")
    assert [x["id"] for x in propgrade.protected_review(store, "live")] == [bets["vance"]] and Journal(store).get(bets["vance"])["result"] == "LOSS"
