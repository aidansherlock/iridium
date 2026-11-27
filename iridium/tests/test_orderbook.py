"""The Kalshi order-book logger (engine/orderbook.py): asks derived from bids, strict game matching, duplicate trades,
and one pass of the loop against a stand-in feed (no network)."""
from datetime import datetime, timedelta, timezone

from iridium.config import Settings
from iridium.engine import orderbook as ob

UTC = timezone.utc
NOW = datetime(2026, 11, 27, 18, 0, tzinfo=UTC)
START = datetime(2026, 11, 28, 0, 40, tzinfo=UTC)                     # Iridium's start; Kalshi expects expiration at 00:30 + 3 h
EXP = "2026-11-28T03:30:00Z"
GAMES = [{"id": "g-knicks", "sport": "nba", "home": "New York Knicks", "away": "Miami Heat", "commence": START.isoformat()},
         {"id": "g-clippers", "sport": "nba", "home": "Los Angeles Clippers", "away": "Memphis Grizzlies", "commence": START.isoformat()},
         {"id": "g-ohio-st", "sport": "ncaaf", "home": "Ohio State Buckeyes", "away": "Michigan Wolverines", "commence": START.isoformat()},
         {"id": "g-habs", "sport": "nhl", "home": "Montréal Canadiens", "away": "St Louis Blues", "commence": START.isoformat()}]


def test_asks_are_the_other_sides_bids_seen_from_across():
    yes_bids = [["0.3700", "5943.42"], ["0.3800", "3762.70"], ["0.3900", "96.00"]]       # as Kalshi sends them: ascending, best last
    no_bids = [["0.5800", "34755.70"], ["0.5900", "28459.19"], ["0.6000", "6776.03"]]
    a = ob.asks(yes_bids, no_bids)
    assert a["yes"] == [["0.4000", "6776.03"], ["0.4100", "28459.19"], ["0.4200", "34755.70"]]     # YES ask at X = NO bid at 1 - X, same size, best first
    assert a["no"] == [["0.6100", "96.00"], ["0.6200", "3762.70"], ["0.6300", "5943.42"]]          # NO ask at X = YES bid at 1 - X
    assert float(a["yes"][0][0]) > float(yes_bids[-1][0]) and float(a["no"][0][0]) > float(no_bids[-1][0])    # the best ask sits above the best bid
    assert ob.asks([], no_bids)["no"] == [] and ob.asks([["0.0010", "5"]], [])["no"] == [["0.9990", "5"]]    # an empty side, and a sub-cent price, stay exact


def test_a_game_matches_only_when_both_teams_and_the_start_agree():
    game, side_of, why = ob.match_event(["Miami", "New York"], "nba", EXP, GAMES)
    assert game["id"] == "g-knicks" and side_of == {"Miami": "away", "New York": "home"} and why == "teams and start time"
    assert ob.match_event(["Los Angeles C", "Memphis"], "nba", EXP, GAMES)[0]["id"] == "g-clippers"       # the trailing letter is the nickname's initial
    assert ob.match_event(["Montreal", "St. Louis"], "nhl", EXP, GAMES)[0]["id"] == "g-habs"              # accents and full stops do not matter
    assert ob.match_event(["Ohio St.", "Michigan"], "ncaaf", EXP, GAMES)[0]["id"] == "g-ohio-st"
    # --- these must stay unmatched
    assert ob.match_event(["Ohio", "Michigan"], "ncaaf", EXP, GAMES)[0] is None                           # Ohio is not Ohio State
    assert ob.match_event(["Los Angeles L", "Memphis"], "nba", EXP, GAMES)[0] is None                     # the Lakers are not the Clippers
    assert ob.match_event(["Miami", "New York"], "nhl", EXP, GAMES)[0] is None                            # another league
    game, _s, why = ob.match_event(["Miami", "New York"], "nba", "2026-11-29T03:30:00Z", GAMES)           # the same teams a day later
    assert game is None and why == "no tracked game with these two teams near this start time"
    twice = GAMES + [dict(GAMES[0], id="g-knicks-2", commence=(START + timedelta(hours=1)).isoformat())]
    game, _s, why = ob.match_event(["Miami", "New York"], "nba", EXP, twice)
    assert game is None and why.startswith("2 tracked games fit")                                         # two candidates: not guessed
    assert not ob.team_matches("Virginia", "Virginia Tech Hokies") and not ob.team_matches("Miami", "Miami (OH) RedHawks") and not ob.team_matches("Texas", "Texas A&M Aggies")
    assert ob.team_matches("Texas A&M", "Texas A&M Aggies") and ob.team_matches("North Carolina", "North Carolina Tar Heels") and ob.team_matches("New York R", "New York Rangers")


def trade(i, ticker="KXNBAGAME-26NOV27MIANYK-MIA"):
    return {"trade_id": f"t-{i}", "ticker": ticker, "created_time": f"2026-11-27T17:{i:02d}:00Z", "yes_price_dollars": "0.4000", "no_price_dollars": "0.6000", "count_fp": "12.50", "taker_side": "yes", "is_block_trade": False}


def test_a_trade_polled_twice_is_stored_once(tmp_path):
    con = ob.connect(tmp_path / "orderbook.db")
    assert ob.save_trades(con, [trade(1), trade(2), trade(3)], NOW) == 3
    assert ob.save_trades(con, [trade(2), trade(3), trade(4)], NOW) == 1                                  # the overlap of the next poll
    assert ob.save_trades(con, [trade(4)], NOW) == 0
    assert con.execute("SELECT COUNT(*), COUNT(DISTINCT trade_id) FROM trades").fetchone()[:] == (4, 4)
    assert con.execute("SELECT trades FROM daily WHERE day='2026-11-27'").fetchone()[0] == 4              # the day's count is of new trades only
    assert con.execute("SELECT yes_price, count FROM trades WHERE trade_id='t-1'").fetchone()[:] == ("0.4000", "12.50")      # kept as received


class FakeFeed:
    """Kalshi's four public calls, answered from memory."""

    def __init__(self):
        self.fail_books, self.calls = False, []
        self.book = {"yes_dollars": [[f"0.{20 + i:02d}00", "10.00"] for i in range(15)], "no_dollars": [["0.6000", "7.50"]]}

    def series(self, series):
        return {"title": "NBA Game", "fee_type": "quadratic_with_maker_fees", "fee_multiplier": 1}

    def events(self, series):
        mk = lambda ev, team, code: {"ticker": f"{ev}-{code}", "event_ticker": ev, "yes_sub_title": team, "status": "active", "expected_expiration_time": EXP}      # noqa: E731
        if series != "KXNBAGAME":
            return []
        return [{"event_ticker": "KXNBAGAME-26NOV27MIANYK", "title": "Miami vs New York", "markets": [mk("KXNBAGAME-26NOV27MIANYK", "Miami", "MIA"), mk("KXNBAGAME-26NOV27MIANYK", "New York", "NYK")]},
                {"event_ticker": "KXNBAGAME-26NOV27BKNTOR", "title": "Brooklyn vs Toronto", "markets": [mk("KXNBAGAME-26NOV27BKNTOR", "Brooklyn", "BKN"), mk("KXNBAGAME-26NOV27BKNTOR", "Toronto", "TOR")]}]

    def orderbooks(self, tickers):
        self.calls.append(list(tickers))
        if self.fail_books:
            raise RuntimeError("HTTP 429")
        return {t: self.book for t in tickers}

    def trades(self, ticker, min_ts=None, max_pages=100):
        yield [trade(1, ticker), trade(2, ticker)]


def test_one_pass_stores_the_book_as_received_and_a_failed_window_becomes_a_gap(tmp_path, monkeypatch):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", kalshi_logger_series=["nba:KXNBAGAME"], kalshi_log_unmatched=False)      # stated here, never taken from a .env
    monkeypatch.setattr(ob, "iridium_games", lambda path, now: GAMES)
    clock = [NOW]
    feed = FakeFeed()
    lg = ob.Logger(s, feed=feed, now_fn=lambda: clock[0])
    assert ob.db_path(s) == tmp_path / "orderbook.db"                                                     # its own file, next to the main database
    r = lg.cycle()
    assert r == {"snapshots": 2, "trades": 2, "gaps": 0} and feed.calls == [["KXNBAGAME-26NOV27MIANYK-MIA", "KXNBAGAME-26NOV27MIANYK-NYK"]]     # one batch; the unmatched game is not logged
    m = dict(lg.con.execute("SELECT * FROM markets WHERE ticker='KXNBAGAME-26NOV27MIANYK-MIA'").fetchone())
    assert (m["match_status"], m["iridium_event_id"], m["iridium_side"], m["commence"], m["fee_type"], m["fee_multiplier"]) == ("matched", "g-knicks", "away", START.isoformat(), "quadratic_with_maker_fees", 1.0)
    snap = ob.read_snapshot(lg.con.execute("SELECT * FROM snapshots WHERE ticker='KXNBAGAME-26NOV27MIANYK-MIA'").fetchone())
    assert snap["ts"] == NOW.isoformat() and snap["yes_bids"] == feed.book["yes_dollars"][-10:] and snap["yes_levels"] == 15 and snap["yes_total"] == 150.0     # the 10 best of 15, as received; the total is of all 15
    assert snap["no_bids"] == [["0.6000", "7.50"]] and snap["asks"]["yes"] == [["0.4000", "7.50"]]
    st = ob.status(s, NOW)
    assert (st["markets_tracked"], st["unmatched"], st["snapshots_today"], st["trades_today"], st["gaps_today"]) == (2, 1, 2, 2, 0) and st["last_snapshot"] == NOW.isoformat()
    assert st["unmatched_list"][0]["title"] == "Brooklyn vs Toronto" and st["unmatched_list"][0]["reason"] == "no tracked game with these two teams near this start time"
    # --- nothing is due again until the far interval has passed; then a failed request is written down, not skipped
    clock[0] = NOW + timedelta(seconds=600)
    assert lg.cycle()["snapshots"] == 0
    clock[0] = NOW + timedelta(seconds=900)
    feed.fail_books = True
    assert lg.cycle() == {"snapshots": 0, "trades": 0, "gaps": 1}
    gap = dict(lg.con.execute("SELECT * FROM gaps").fetchone())
    assert (gap["kind"], gap["n_markets"], gap["reason"]) == ("snapshot", 2, "HTTP 429") and ob.status(s, clock[0])["gaps_today"] == 1
    # --- inside the near window the cadence is 120 s, and logging stops at the start
    feed.fail_books = False
    clock[0] = START - timedelta(hours=2)
    lg.backoff_until = None
    r = lg.cycle()
    assert r["snapshots"] == 2 and r["gaps"] == 1                                                        # hours with no snapshot: one "missed" gap, then back on schedule
    clock[0] += timedelta(seconds=100)
    assert lg.cycle()["snapshots"] == 0
    clock[0] += timedelta(seconds=20)
    assert lg.cycle()["snapshots"] == 2
    clock[0] = START + timedelta(seconds=1)
    assert lg.cycle()["snapshots"] == 0 and lg.con.execute("SELECT COUNT(*) FROM markets WHERE final_trades_ts IS NOT NULL").fetchone()[0] == 2
    assert not ob.enabled(s)                                                                              # no key = demo: `serve` does not start it


def test_history_logged_before_a_game_is_tracked_is_kept_when_the_match_arrives(tmp_path, monkeypatch):
    """KALSHI_LOG_UNMATCHED=true: a market is logged before any scan has seen its game. When a later scan adds the game,
    the market is matched and everything logged earlier is still there, under the same ticker."""
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", kalshi_logger_series=["nba:KXNBAGAME"], kalshi_log_unmatched=True)
    tracked = []                                                                                          # Iridium knows no game yet
    monkeypatch.setattr(ob, "iridium_games", lambda path, now: list(tracked))
    clock = [NOW]
    lg = ob.Logger(s, feed=FakeFeed(), now_fn=lambda: clock[0])
    mia = "KXNBAGAME-26NOV27MIANYK-MIA"
    assert lg.cycle() == {"snapshots": 4, "trades": 2, "gaps": 0}                                         # both games, though neither is matched
    before = dict(lg.con.execute("SELECT * FROM markets WHERE ticker=?", (mia,)).fetchone())
    assert (before["match_status"], before["iridium_event_id"], before["commence"]) == ("unmatched", None, None)
    st = ob.status(s, NOW)
    assert (st["mode"], st["markets_logged"], st["markets_tracked"], st["why_none"]) == ("all open game markets", 4, 0, "")
    early_snaps = [r["id"] for r in lg.con.execute("SELECT id FROM snapshots WHERE ticker=? ORDER BY id", (mia,))]
    early_trades = [r["trade_id"] for r in lg.con.execute("SELECT trade_id FROM trades WHERE ticker=? ORDER BY trade_id", (mia,))]
    assert len(early_snaps) == 1 and early_trades == ["t-1", "t-2"]
    # --- a live scan now sees the Knicks game; the next discovery pass matches the market
    tracked.extend(GAMES)
    clock[0] = NOW + timedelta(seconds=900)
    assert lg.cycle()["snapshots"] == 4
    after = dict(lg.con.execute("SELECT * FROM markets WHERE ticker=?", (mia,)).fetchone())
    assert (after["match_status"], after["iridium_event_id"], after["iridium_side"], after["commence"], after["matched_ts"]) == ("matched", "g-knicks", "away", START.isoformat(), clock[0].isoformat())
    assert after["first_seen"] == NOW.isoformat()                                                         # the market row is the same row
    snaps = [r["id"] for r in lg.con.execute("SELECT id FROM snapshots WHERE ticker=? ORDER BY id", (mia,))]
    assert snaps[:1] == early_snaps and len(snaps) == 2                                                   # the earlier snapshot is still there, with a new one after it
    assert [r["trade_id"] for r in lg.con.execute("SELECT trade_id FROM trades WHERE ticker=? ORDER BY trade_id", (mia,))] == early_trades
    assert ob.status(s, clock[0])["markets_tracked"] == 2 and ob.status(s, clock[0])["unmatched"] == 1


def test_the_status_says_which_mode_is_on_and_why_nothing_is_logged(tmp_path, monkeypatch):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", kalshi_logger_series=["nba:KXNBAGAME"], kalshi_log_unmatched=False)      # stated here, never taken from a .env
    assert ob.status(s, NOW)["why_none"] == "The logger has not run yet, so there is no file." and ob.status(s, NOW)["mode"] == "matched games only"
    monkeypatch.setattr(ob, "iridium_games", lambda path, now: [])
    lg = ob.Logger(s, feed=FakeFeed(), now_fn=lambda: NOW)
    assert lg.cycle()["snapshots"] == 0                                                                   # matched games only, and no game is tracked
    st = ob.status(s, NOW)
    assert st["markets_logged"] == 0 and st["unmatched"] == 2 and st["why_none"].startswith("No Kalshi game is matched to a game Iridium tracks")


def test_kalshis_published_start_decides_the_match_and_a_stale_expiration_does_not():
    """Seen live on 2026-11-27: a flexed NFL game whose milestone said 01:20 while its expiration still said 21:00 (the old slot + 3 h)."""
    flexed = [{"id": "g-snf", "sport": "nfl", "home": "Cleveland Browns", "away": "Las Vegas Raiders", "commence": "2026-11-30T01:20:00+00:00"}]
    stale_exp = "2026-11-29T21:00:00Z"
    assert ob.match_event(["Las Vegas", "Cleveland"], "nfl", stale_exp, flexed)[0] is None                                    # by the expiration alone: no match
    game, side_of, _why = ob.match_event(["Las Vegas", "Cleveland"], "nfl", stale_exp, flexed, start="2026-11-30T01:20:00Z")
    assert game["id"] == "g-snf" and side_of == {"Las Vegas": "away", "Cleveland": "home"}
    assert ob.match_event(["Las Vegas", "Cleveland"], "nfl", stale_exp, flexed, start="2026-11-30T01:10:00Z")[0]["id"] == "g-snf"    # the feeds differ by minutes
    assert ob.match_event(["Las Vegas", "Cleveland"], "nfl", "2026-11-30T04:20:00Z", flexed, start="2026-11-29T18:00:00Z")[0] is None    # a published start hours away: unmatched
    assert ob.match_event(["Las Vegas", "Cleveland"], "nfl", None, flexed)[2] == "Kalshi gave no start time and no expected expiration time"


def test_the_published_start_is_stored_and_a_file_made_before_the_column_gains_it(tmp_path, monkeypatch):
    import sqlite3
    old = tmp_path / "orderbook.db"
    con = sqlite3.connect(old)
    con.executescript(ob.SCHEMA.replace(" start_source TEXT,", ""))                                       # the first hour's file had no such column
    con.execute("INSERT INTO markets(ticker, event_ticker, series, sport, first_seen, last_seen) VALUES('OLD-1','OLD','KXNBAGAME','nba','a','b')")
    con.commit()
    con.close()
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", kalshi_logger_series=["nba:KXNBAGAME"], kalshi_log_unmatched=True)
    monkeypatch.setattr(ob, "iridium_games", lambda path, now: GAMES)

    class WithStart(FakeFeed):
        def events(self, series):
            evs = super().events(series)
            if evs:
                evs[0]["start_date"] = "2026-11-28T00:30:00Z"                                             # MIA at NYK has a milestone; BKN at TOR has none
            return evs
    lg = ob.Logger(s, feed=WithStart(), now_fn=lambda: NOW)
    lg.cycle()
    rows = {r["ticker"]: dict(r) for r in lg.con.execute("SELECT ticker, est_start, start_source, match_status FROM markets")}
    assert rows["OLD-1"]["start_source"] is None and len(rows) == 5                                       # the old row is untouched
    assert (rows["KXNBAGAME-26NOV27MIANYK-MIA"]["est_start"], rows["KXNBAGAME-26NOV27MIANYK-MIA"]["start_source"], rows["KXNBAGAME-26NOV27MIANYK-MIA"]["match_status"]) == ("2026-11-28T00:30:00+00:00", "kalshi_milestone", "matched")
    assert (rows["KXNBAGAME-26NOV27BKNTOR-BKN"]["est_start"], rows["KXNBAGAME-26NOV27BKNTOR-BKN"]["start_source"]) == ("2026-11-28T00:30:00+00:00", "expiration_minus_3h")


def test_serve_and_a_scheduled_logger_together_are_one_writer(tmp_path, monkeypatch):
    """Two loggers on one file (the dashboard's thread and the scheduled command). One writes; the other stands by and takes over only when the first has stopped."""
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", kalshi_logger_series=["nba:KXNBAGAME"], kalshi_log_unmatched=False)      # stated here, never taken from a .env
    monkeypatch.setattr(ob, "iridium_games", lambda path, now: GAMES)
    monkeypatch.setattr(ob, "TICK_S", 0.0)
    monkeypatch.setattr(ob, "STANDBY_S", 0.0)
    clock = [NOW]
    feed_a, feed_b = FakeFeed(), FakeFeed()
    a = ob.Logger(s, feed=feed_a, now_fn=lambda: clock[0])
    b = ob.Logger(s, feed=feed_b, now_fn=lambda: clock[0])
    assert a.run(max_seconds=0) == "stopped" and len(feed_a.calls) == 1                                    # A took the file and logged
    assert b.run(max_seconds=0) == "another logger is already writing this file" and feed_b.calls == []   # B, started a moment later, writes nothing
    assert b.run(max_seconds=0, standby=True) == "stood by: another logger was writing this file" and feed_b.calls == []
    assert a.con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 2                             # one writer's worth
    clock[0] = NOW + timedelta(seconds=ob.HEARTBEAT_S + 900)                                              # A has been gone for longer than a heartbeat
    assert b.run(max_seconds=0, standby=True) == "stopped" and len(feed_b.calls) == 1                     # B takes over
    assert a.run(max_seconds=0) == "another logger is already writing this file"                          # and A, coming back, does not write over it
    rows = a.con.execute("SELECT COUNT(*), COUNT(DISTINCT ticker || ts) FROM snapshots").fetchone()
    assert rows[0] == rows[1] == 4                                                                        # no snapshot was written twice
