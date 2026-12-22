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
    assert (back["status"], back["clv_points"]) == ("qualified", 0.0238)
    # logged two days later and dated the game day itself: made some time that day, before or after the close is not on record
    same_day = research.qualified_close(st, row(start + timedelta(days=2), "2026-11-08"))
    assert (same_day["status"], same_day["reasons"]) == ("unavailable", ["bet_time_unknown"])
    assert research.qualified_close(st, {**row(start, "2026-11-08"), "placed_at": None})["reasons"] == ["bet_time_unknown"]      # no time at all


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
    assert [(x["id"], x["state"]) for x in settle.unresolved_items(st, "live")["held"]] == [(unknown, "tie_rule_unknown")]      # the held bet is listed with its reason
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


# ------------------------------------------------------------------ D1: a fallback reference is shown, never sized or scored as Pinnacle
def test_a_reference_that_is_not_pinnacle_carries_no_stake_and_no_pinnacle_signal():
    from datetime import datetime, timedelta, timezone
    from dataclasses import replace
    from iridium import sports
    from iridium.markets import bridge, view
    from iridium.models import Event, Quote, Snapshot
    from iridium.signals.pinnacle import PinnacleSignalEngine
    from iridium.tests.test_contract_pricing import settings
    now = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
    ev = Event("g", "nba", "basketball_nba", "Home", "Away", now + timedelta(hours=6), "live", {})
    def snap(at, with_pinnacle):
        q = lambda b, side, d: Quote(b, "h2h", side, d, None, at, at)
        sharp = "pinnacle" if with_pinnacle else "betonlineag"                  # Pinnacle suspended: the only sharp-ish line is BetOnline
        return Snapshot(ev, at, [q(sharp, "Home", 1.80), q(sharp, "Away", 2.10), q("draftkings", "Home", 2.05), q("draftkings", "Away", 1.83)])
    for with_pinnacle, source in ((True, "pinnacle"), (False, "semi_sharp")):
        ov = view.build(snap(now - timedelta(minutes=1), with_pinnacle), "h2h").outcomes["Home"]
        r = bridge.best_for(ov, settings(), now, ev.commence, "nba")
        assert ov.fair_source == source and ov.fair is not None                 # the fallback is still shown as the reference, under its own name
        if with_pinnacle:
            assert r["stake"] > 0 and "no_pinnacle_reference" not in r["reasons"]
        else:
            assert r["stake"] == 0 and r["reasons"] == ["no_pinnacle_reference"] and r["best"].venue == "draftkings"
    history = lambda with_pinnacle: [snap(now - timedelta(minutes=m), with_pinnacle) for m in (90, 60, 30, 1)]
    engine = PinnacleSignalEngine(sports.get("nba"))
    assert engine.evaluate(history(False), now) == []                           # no Pinnacle price, no Pinnacle movement score


# ------------------------------------------------------------------ P1-6: a draw is a game nobody won
def test_four_draws_are_not_a_perfect_record_for_the_away_side():
    from datetime import date, datetime, timedelta, timezone
    from iridium import sports
    from iridium.models import Event
    from iridium.signals import stat_signals
    from iridium.stats.matchup import PastGame
    from iridium.stats.profile import TeamProfile
    spec, asof = sports.get("soccer"), date(2026, 12, 1)
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    ev = Event("m", "soccer", "soccer_epl", "Alpha FC", "Beta FC", now + timedelta(hours=6), "live", {})
    def signals(scores):
        games = [PastGame(asof - timedelta(days=7 * (i + 1)), "Alpha FC", "Beta FC", h, a) for i, (h, a) in enumerate(scores)]
        prof = lambda team: TeamProfile("soccer", team, asof, date(2026, 8, 1), games=games)
        return stat_signals.evaluate_matchups(spec, ev, prof("Alpha FC"), prof("Beta FC"), now)[0]
    assert [s for s in signals([(1, 1)] * 4) if s.type == "h2h_edge"] == []           # 0 wins each of 4: was "Beta FC has won 100% of 4 games"
    away = [s for s in signals([(0, 2)] * 4) if s.type == "h2h_edge"]                 # Beta really won all four
    assert [(s.side, s.evidence["win_pct_decayed"]) for s in away] == [("Beta FC", 1.0)]
    home = [s for s in signals([(2, 0), (2, 0), (2, 0), (1, 1)]) if s.type == "h2h_edge"]
    assert [s.side for s in home] == ["Alpha FC"] and 0.5 < home[0].evidence["win_pct_decayed"] < 1.0     # 3 wins and a draw: under 100%


# ------------------------------------------------------------------ P1-7: last season, missing lines and doubleheaders
def test_pitcher_form_is_read_from_this_season_and_needs_three_starts():
    from datetime import date, timedelta
    from iridium.stats.matchup import StarterLog, pitcher_vs_opponent
    asof, season = date(2026, 4, 20), date(2026, 3, 26)
    old = [StarterLog(date(2025, 9, 1) + timedelta(days=5 * i), "X", "T", 6.0, 1.0) for i in range(5)]       # last year: 1.50
    new = lambda n, er: [StarterLog(season + timedelta(days=5 * (i + 1)), "X", "T", 6.0, er) for i in range(n)]
    # two starts this year at 7 ER in 6 IP. Mixed with last year the last five read 17 ER in 30 IP = 5.10 against a "season" of
    # 19 in 42 = 4.07, which was COLD. Two starts are not a form: nothing is said.
    thin = pitcher_vs_opponent("P", "Y", old + new(2, 7.0), asof, season_start=season)
    assert (thin.form, thin.era_season, thin.era_l5) == ("NEUTRAL", None, None)
    # six starts this year, one clean then five at 7 ER: season 35 ER in 36 IP = 8.75, last five 35 in 30 = 10.50: COLD on this year's own figures
    cold = pitcher_vs_opponent("P", "Y", old + [StarterLog(season + timedelta(days=1), "X", "T", 6.0, 0.0)] + new(5, 7.0), asof, season_start=season)
    assert (cold.form, cold.era_season, cold.era_l5) == ("COLD", 8.75, 10.5)


def test_a_start_with_a_missing_stat_line_is_skipped_and_a_doubleheader_keeps_both_games():
    from datetime import date, datetime, timedelta, timezone
    from iridium.data.mlb_statsapi import MLBStatsAPI
    from iridium.stats.matchup import PastGame, game_key
    api = MLBStatsAPI.__new__(MLBStatsAPI)
    full = {"gamesStarted": 1, "inningsPitched": "6.0", "earnedRuns": 2, "strikeOuts": 7, "baseOnBalls": 1, "hits": 5}
    api.pitcher_gamelog = lambda pid, yr: [{"date": "2026-04-10", "stat": full}, {"date": "2026-04-15", "stat": {"gamesStarted": 1, "inningsPitched": "5.0"}}] if yr == 2026 else []
    logs = api._starter_logs(1, 2026, "T")
    assert [(l.when, l.earned_runs) for l in logs] == [(date(2026, 4, 10), 2.0)]       # the start with no ER, K, BB or H is not a clean outing
    # the two games of a doubleheader are two games
    a, b = PastGame(date(2026, 6, 1), "H", "A", 5, 3), PastGame(date(2026, 6, 1), "H", "A", 2, 1)
    assert game_key(a) != game_key(b) and game_key(a) == game_key(PastGame(date(2026, 6, 1), "H", "A", 5, 3))
    # and today's starter is the one of the game being priced, not of the day's last game
    class Http:
        def get_json(self, *a, **k):
            g = lambda pk, t, name: {"gamePk": pk, "gameDate": t, "teams": {"home": {"team": {"id": 10}, "probablePitcher": {"id": pk, "fullName": name}}, "away": {"team": {"id": 20}}}}
            return {"dates": [{"games": [g(1, "2026-06-01T17:05:00Z", "Day Starter"), g(2, "2026-06-01T23:05:00Z", "Night Starter")]}]}
    api.http = Http()
    pick = lambda hour: api.probables(date(2026, 6, 1), datetime(2026, 6, 1, hour, 5, tzinfo=timezone.utc))[10]["pitcher_name"]
    assert (pick(17), pick(23)) == ("Day Starter", "Night Starter")


def test_team_averages_are_not_formed_from_last_season():
    from datetime import date, datetime, timezone
    from iridium.data import licensed
    from iridium.stats.profile import TeamProfile
    game = lambda d, hs, as_: {"date": d, "home": "T", "away": "O", "home_score": hs, "away_score": as_}
    last = [game(date(2025, 11, 2 + 4 * i), 35, 10) for i in range(6)]                 # last season: +25 a game
    def form(this_season):
        prof = TeamProfile("nfl", "T", date(2026, 9, 28), date(2026, 9, 1))
        licensed.fill_team_form(prof, "nfl", last + this_season, datetime(2026, 9, 28, 17, 0, tzinfo=timezone.utc), "nflverse")
        return prof
    two = form([game(date(2026, 9, 13), 10, 20), game(date(2026, 9, 20), 13, 20)])
    assert "point_diff" not in two.stats and "games" not in two.stats and two.context["rest_days"] == 8.0   # week 3: two games, no season figure
    three = form([game(date(2026, 9, 6), 10, 20), game(date(2026, 9, 13), 10, 20), game(date(2026, 9, 20), 13, 20)])
    assert three.stats["games"] == 3.0 and three.stats["point_diff"] == pytest.approx(-9.0)       # (-10 - 10 - 7) / 3


# ------------------------------------------------------------------ D2, D7, C8, C9
def test_a_college_team_is_not_bound_to_the_school_that_only_opens_its_name():
    from iridium.data.cfbd import CollegeData
    api = CollegeData.__new__(CollegeData)
    api._schools = ["Michigan", "Michigan State", "Ohio", "Ohio State"]
    assert api.school("Michigan Wolverines") == "Michigan" and api.school("Michigan State Spartans") == "Michigan State"
    assert api.school("Michigan St Spartans") is None        # "St" is short for the other school's next word: not bound to Michigan
    assert api.school("Ohio Bobcats") == "Ohio"
    api._schools = ["Miami", "Miami (OH)"]
    assert api.school("Miami Ohio RedHawks") is None and api.school("Miami (OH) RedHawks") == "Miami (OH)" and api.school("Miami Hurricanes") == "Miami"


def test_a_price_watch_never_reads_a_price_that_is_not_current():
    from iridium.engine.watch import _best_price
    row = lambda venue, d, status: {"venue": venue, "decimal": d, "quote_status": status}
    assert _best_price({"all_venues": [row("a", 2.50, "expired"), row("b", 2.20, "fresh")]}, None)["venue"] == "b"
    assert _best_price({"all_venues": [row("a", 2.50, "expired"), row("b", 2.60, "suspended")]}, None) is None        # was: 2.60, the suspended one
    assert _best_price({"all_venues": [], "best_venue": row("a", 2.50, "stale")}, None) is None


def test_no_arbitrage_or_value_gap_is_read_across_two_settlement_rules():
    from datetime import datetime, timedelta, timezone
    from iridium import sports
    from iridium.models import Event, Quote, Snapshot
    from iridium.signals import market
    from iridium.tests.test_contract_pricing import settings
    now = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
    ev = Event("n", "nhl", "icehockey_nhl", "Home", "Away", now + timedelta(hours=6), "live", {})
    at = now - timedelta(minutes=1)
    q = lambda b, side, d: Quote(b, "totals", side, d, 5.5, at, at)
    base = [q("pinnacle", "Over", 1.91), q("pinnacle", "Under", 1.91), q("draftkings", "Over", 1.95), q("draftkings", "Under", 1.87),
            q("onexbet", "Over", 2.40), q("onexbet", "Under", 1.50)]                    # 1xBet settles this total on regulation time only
    mine = settings()
    mine.my_books = ["draftkings", "onexbet", "fanduel"]                              # the reader holds an account at all three
    def fired(quotes):
        sigs = market.evaluate(sports.get("nhl"), Snapshot(ev, now, quotes), "power", now, mine)
        return sorted((s.type, s.side, s.evidence.get("best_book")) for s in sigs if s.type in ("arbitrage", "potential_arbitrage", "value_gap"))
    # Over 2.40 at 1xBet with Under 1.87 at DraftKings is 0.4167 + 0.5348 = 0.9515, but the two bets settle on different periods: not an arbitrage.
    # Over 2.40 against a fair 0.50 is not 8.3 points of value either: it is a price for a different bet.
    assert fired(base) == []
    # a price on the reference's own rule still counts: FanDuel Over 2.10 is 0.4762 implied, 2.4 points under the fair 0.50
    assert fired(base + [q("fanduel", "Over", 2.10), q("fanduel", "Under", 1.80)]) == [("value_gap", "Over", "fanduel")]


# ------------------------------------------------------------------ found by the independent review of this wave
def test_a_score_corrected_to_a_tie_regrades_by_the_venue_rule_with_the_half_payout(tmp_path):
    from datetime import datetime, timezone
    from iridium.config import Settings
    from iridium.engine import settle
    from iridium.models import Event
    st = Store(tmp_path / "r.sqlite")
    j = Journal(st)
    st.upsert_event(Event("g", "nfl", "americanfootball_nfl", "Home", "Away", datetime(2026, 11, 8, 18, 0, tzinfo=timezone.utc), "live", {}))
    add = lambda **kw: j.add({"market": "h2h", "side": "Home", "odds_decimal": 2.5, "stake": 100, "event_id": "g", "environment": "live", "venue": "kalshi", **kw})["id"]
    half, unknown = add(quote={"book": "kalshi", "tie_rule": "half"}), add()
    st.save_result("g", 24, 20)
    j.settle_from_results("live")
    assert [j.get(i)["result"] for i in (half, unknown)] == ["WIN", "WIN"]
    st.save_result("g", 20, 20, source="correction")                     # the score is corrected to a tie
    out = settle.regrade_event(st, Settings(odds_api_key=""), "g")
    assert (j.get(half)["result"], j.get(half)["profit"]) == ("PUSH", 25.0)          # 100 x (0.5 x 2.5 - 1)
    assert j.get(unknown)["result"] == "WIN"                                         # no rule on record: not rewritten...
    assert [c["id"] for c in out["changes"] if c["table"] == "journal" and c["new"] is None] == [unknown]     # ...and said in the audit record


def test_execution_and_the_saved_prop_quote_follow_the_same_rules(tmp_path):
    from iridium.engine import proppipe, research
    st = Store(tmp_path / "e.sqlite")
    j = Journal(st)
    bet(j)
    bet(j, stake=0, entry_kind="saved_selection")
    assert research.execution(st, "live")["bets"] == 1                               # a saved selection is not an executed bet
    q = proppipe.quote_dict({"id": 7, "book": "kalshi", "decimal": 2.0, "point": 0.5, "source_ts": None, "captured_ts": None, "verification": "book_read", "status": "open",
                             "market_key": "kalshi:td", "contract_id": "TD-1P", "flags": "protected"})
    assert (q["contract_id"], q["protected"]) == ("TD-1P", True)                     # so a bet logged from it is graded as the Protected contract
