"""Session Guard: the day, each rule, the log, the replay of a history through the same rules, and the weekly mirror."""
from datetime import datetime, timedelta, timezone

import pytest

from iridium.data.store import Store
from iridium.engine import guard, presentation, reportcard
from iridium.journal import Journal

NOW = datetime(2026, 12, 9, 20, tzinfo=timezone.utc)          # 3 PM Eastern, a Wednesday


def ago(minutes):
    return NOW - timedelta(minutes=minutes)


def bet(minutes, stake=10.0, pnl=None, done=None, **more):
    return {"at": ago(minutes), "stake": stake, "pnl": pnl, "resolved": None if done is None else ago(done), "kind": "moneyline", "outside": False, "short": False, "live": False, "start": None, **more}


def trips(bets=(), entry=None, bank=1000.0, cash=(), now=NOW, **rules):
    state = guard.day(sorted(bets, key=lambda b: b["at"]), list(cash), now, bank)
    return [t["rule"] for t in guard.evaluate(state, {**guard.DEFAULTS, **rules}, entry)]


def test_a_quiet_day_trips_nothing():
    assert trips([bet(60)], bet(0)) == []


def test_the_fourth_ticket_of_the_day_is_stopped_and_yesterday_does_not_count():
    three = [bet(m) for m in (30, 60, 90)]
    assert trips(three[:2]) == [] and trips(three) == ["budget"] and trips(three, budget=5) == [] and trips(three, budget=None) == []
    assert trips([bet(m + 24 * 60) for m in (30, 60, 90)]) == []
    night = datetime(2026, 12, 10, 4, 30, tzinfo=timezone.utc)                # 11:30 PM Eastern is the same betting day
    assert trips(three, now=night) == ["budget"]


def test_a_large_win_pauses_tickets_for_an_hour():
    won = lambda done, pnl=60.0: [bet(200, 50, pnl, done)]
    assert trips(won(10)) == ["win"] and trips(won(61)) == [] and trips(won(10, 49.0)) == []
    state = guard.day(won(10), [], NOW, 1000.0)
    assert guard.evaluate(state, guard.DEFAULTS)[0]["until"] == (NOW + timedelta(minutes=50)).isoformat()


def test_the_loss_stop_holds_for_the_day_even_after_a_win_back():
    lost = [bet(300, 60, -60.0, 120)]
    assert trips(lost) == ["loss"] and trips(lost, loss_pct=0.10) == []
    assert trips(lost + [bet(110, 10, 30.0, 70)]) == ["loss"]
    assert trips([bet(300, 60, -60.0, 60 * 20)]) == []                       # it landed yesterday


def test_a_result_not_in_yet_is_never_used():
    assert trips([bet(300, 60, -60.0, -5)]) == []                            # it lands five minutes from now


def test_a_stake_over_twice_the_usual_asks():
    usual = [bet(60 * 24 * d, 10.0) for d in range(1, 6)]
    assert trips(usual, bet(0, 20.0)) == [] and trips(usual, bet(0, 20.5)) == ["size"]
    assert trips(usual[:4], bet(0, 500.0)) == []                             # fewer than five bets is not a usual stake
    old = [bet(60 * 24 * (31 + d), 10.0) for d in range(6)]
    assert trips(old, bet(0, 500.0)) == []                                   # thirty days back, no further


def test_after_the_start_needs_the_switch_and_a_record():
    late = bet(0, live=True)
    assert trips([], late) == ["live"] and trips([], late, live=True) == ["live"]
    record = [bet(60 * 24 * 40 + i, 10.0, 1.0, 60 * 24 * 39, live=True) for i in range(guard.LIVE_RECORD)]
    assert trips(record, late, live=True) == [] and trips(record, late) == ["live"]


def test_hours_parlays_short_markets_and_a_second_deposit():
    small = datetime(2026, 12, 9, 6, 30, tzinfo=timezone.utc)                 # 1:30 AM Eastern
    assert trips(now=small) == ["hours"] and trips(now=small, hours_from=0) == []
    assert trips(hours_from=18, hours_to=2) == ["hours"] and trips(now=small, hours_from=18, hours_to=2) == []       # a window over midnight
    assert trips([], bet(0, kind="parlay")) == ["parlays"] and trips([], bet(0, kind="parlay"), parlays=True) == []
    assert trips([], bet(0, short=True)) == ["short"] and trips([], bet(0, short=True), short=True) == []
    cash = [{"at": ago(60), "amount": 20.0}, {"at": ago(30), "amount": 20.0}]
    assert trips(cash=cash[:1]) == [] and trips(cash=cash) == ["redeposit"] and trips(cash=cash, redeposit=False) == []


def test_a_missing_bankroll_is_said_not_guessed():
    state = guard.day([bet(300, 60, -60.0, 120)], [], NOW, None)
    assert guard.evaluate(state, guard.DEFAULTS) == []
    assert {u["rule"] for u in guard.unknown(state, guard.DEFAULTS)} == {"win", "loss", "size"}


def test_the_day_is_added_up_from_the_bets():
    s = guard.day([bet(500, 10, 15.0, 100), bet(400, 30, -30.0, 45, kind="parlay"), bet(20, 60)], [{"at": ago(60), "amount": 25.0}], NOW, 500.0)
    assert (s["bets"], s["risked"], s["result"], s["since_result"], s["deposits"], s["deposited"], s["hour"]) == (3, 100.0, -15.0, 45, 1, 25.0, 15)
    assert s["side_share"] == pytest.approx(0.30)


# ------------------------------------------------------------------ the same rules over a history
def position(minutes, stake, pnl, **more):
    t = ago(minutes)
    return {"first_ts": t.isoformat(), "stake": stake, "pnl": pnl, "resolved": t + timedelta(hours=2), "market_type": "moneyline", "sport": "mlb", "live": False, "start": None, "sold": 0.0, "payout": 1.0,
            "closes": [], "venue": "kalshi", **more}


def test_the_report_cards_what_if_is_the_guards_own_verdict(monkeypatch):
    ps = [position(60 * 24 * 3 - 10 * i, 10.0, -float(i + 1)) for i in range(6)] + [position(50, 10, -9.0, market_type="parlay"), position(40, 10, 4.0, live=True)]
    ps.sort(key=lambda p: p["first_ts"])
    rows = {r["key"]: r for r in reportcard.what_if(ps)}
    assert rows["three_a_day"]["bets"] == 5 and rows["three_a_day"]["pnl"] == -(1 + 2 + 3 + 9 - 4)
    assert rows["no_parlays"]["bets"] == 7 and rows["no_live"]["bets"] == 7
    monkeypatch.setattr(guard, "evaluate", lambda *a, **k: [])
    assert {r["key"]: r for r in reportcard.what_if(ps)}["three_a_day"]["bets"] == 8        # nothing else decides it


def test_a_replay_prices_each_rule_over_the_history():
    ps = sorted([position(60 * 24 * 3 - 10 * i, 10.0, -float(i + 1)) for i in range(6)] + [position(50, 10, -9.0, market_type="parlay")], key=lambda p: p["first_ts"])
    r = guard.record_of(guard.replay(ps, []))
    by = {x["rule"]: x for x in r["rules"]}
    assert by["budget"]["n"] == 3 and by["budget"]["pnl"] == -(4 + 5 + 6) and by["parlays"]["pnl"] == -9.0
    assert r["kept"]["n"] == 3 and r["kept"]["pnl"] == -6.0 and r["all"]["pnl"] == -30.0


# ------------------------------------------------------------------ stored: the day from the journal and the imports, and the log
@pytest.fixture()
def desk(tmp_path):
    return Store(tmp_path / "g.sqlite")


def record(store, **more):
    row = {"market": "h2h", "side": "Team A", "odds_american": 100, "stake": 10, "environment": "live", "venue": "draftkings", **more}
    return Journal(store).add(row)


def test_the_days_bets_come_from_the_journal_and_the_imports_once_each(desk):
    record(desk); record(desk, entry_kind="saved_selection", stake=0); record(desk, environment="demo")
    record(desk, placed_on="2026-01-05")                                      # written down later: not a bet of today
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    assert guard.today(desk, "live", now, 1000.0)["bets"] == 1
    record(desk, venue="kalshi")
    desk.execute("INSERT INTO trade_fills(uid,venue,market_id,event,market_type,sport,side,action,price,contracts,cost,fee,role,ts) VALUES('u','kalshi','KXMLBGAME-X','e','moneyline','mlb','yes','buy',0.5,10,5,0.1,'taker',?)", (now.isoformat(),))
    assert guard.today(desk, "live", now + timedelta(seconds=1), 1000.0)["bets"] == 2      # the Kalshi bet is in both, and counted once


def test_the_samples_own_bets_are_not_the_readers_day(desk):
    record(desk, environment="demo", flags=[presentation.FLAG])
    assert guard.today(desk, "demo", datetime.now(timezone.utc) + timedelta(seconds=1), 1000.0)["bets"] == 0


def test_a_deposit_typed_and_imported_is_counted_once(desk):
    now = datetime.now(timezone.utc)
    guard.log(desk, "live", "deposit", amount=50.0)
    desk.execute("INSERT INTO trade_cash(uid,venue,kind,amount,fee,ts) VALUES('c','kalshi','deposit',50,0,?)", (now.isoformat(),))
    later = now + timedelta(seconds=2)
    assert guard.today(desk, "live", later, 1000.0)["deposits"] == 1
    guard.log(desk, "live", "deposit", amount=50.0)
    assert guard.today(desk, "live", later, 1000.0)["deposits"] == 2


def test_the_log_cannot_be_changed(desk):
    guard.log(desk, "live", "skipped", reason="the price moved")
    for sql in ("UPDATE guard_log SET reason='x'", "DELETE FROM guard_log"):
        with pytest.raises(Exception, match="sealed"):
            desk.execute(sql)


def test_rules_are_the_users_and_loosening_one_takes_a_reason(desk):
    assert guard.rules(desk) == guard.DEFAULTS
    assert guard.save_rules(desk, {"budget": 2, "hours_from": 8})["budget"] == 2                 # tighter: no reason asked
    with pytest.raises(ValueError, match="reason"):
        guard.save_rules(desk, {"budget": 6})
    with pytest.raises(ValueError, match="reason"):
        guard.save_rules(desk, {"parlays": True})
    assert guard.rules(desk)["budget"] == 2 and guard.rules(desk)["parlays"] is False
    assert guard.save_rules(desk, {"budget": None}, "I only place two a week now")["budget"] is None
    row = desk.query("SELECT * FROM guard_log WHERE action='rules'")[-1]
    assert row["reason"] == "I only place two a week now" and "budget" in row["rules"]
    for bad in ({"budget": -1}, {"loss_pct": 5}, {"hours_from": 25}, {"nope": 1}, {"budget": "x"}, {"budget": True}, {"parlays": "yes"}, {"win_pct": float("nan")}):
        with pytest.raises(ValueError):
            guard.save_rules(desk, bad, "because I said so")


# ------------------------------------------------------------------ what became of every ticket
def ticket(store, i, result=None, close=None, stake=20.0, cost=0.5, hours=30, env="live"):
    made = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    store.execute("INSERT INTO decisions(created,environment,run_id,selection_key,event_id,decimal,result,close_status,clv_points) VALUES(?,?,?,?,?,?,?,?,?)",
                  (made, env, env, f"k{i}", f"e{i}", 2.0, result, "qualified" if close is not None else None, None if close is None else close - 0.5))
    did = store.query("SELECT last_insert_rowid()")[0][0]
    store.execute("INSERT INTO tickets(created,environment,run_id,selection_key,decision_id,event_id,commence,market,side,cost,stake,payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,'{}')",
                  (made, env, env, f"k{i}", did, f"e{i}", made, "h2h", "Team", cost, stake))
    return store.query("SELECT last_insert_rowid()")[0][0]


def test_blocked_and_skipped_tickets_are_graded_like_the_rest(desk):
    a, b, c, d = (ticket(desk, 1, "WIN", 0.55), ticket(desk, 2, "LOSS", 0.45), ticket(desk, 3, "WIN", 0.52), ticket(desk, 4))
    guard.log(desk, "live", "blocked", ["budget"], ticket_id=a)
    guard.log(desk, "live", "blocked", ["loss"], ticket_id=b)
    guard.log(desk, "live", "skipped", reason="did not like it", ticket_id=c)
    m = guard.mirror(desk, "live")
    assert m["blocked"] == {"n": 2, "known": 2, "pnl": 0.0} and m["skipped"] == {"n": 2, "known": 1, "pnl": 20.0}       # the fourth was never acted on
    assert m["close"]["n"] == 3 and m["close"]["mean"] == pytest.approx((0.05 - 0.05 + 0.02) / 3)


def test_a_blocked_ticket_taken_anyway_is_not_called_blocked(desk):
    a = ticket(desk, 1, "WIN", 0.55)
    guard.log(desk, "live", "blocked", ["budget"], ticket_id=a)
    guard.log(desk, "live", "took", ["budget"], reason="I know", ticket_id=a)
    assert guard.mirror(desk, "live")["blocked"]["n"] == 0


def test_the_mirror_prices_the_overrides_and_names_the_dearest_pattern(desk, monkeypatch):
    monkeypatch.setitem(guard.DEFAULTS, "hours_from", 0); monkeypatch.setitem(guard.DEFAULTS, "hours_to", 24)      # the pattern is read by the default rules; any hour will do
    for i, result in enumerate(("WIN", "LOSS", "LOSS", "LOSS", "PENDING")):
        row = record(desk, side=f"Team {i}")
        if result != "PENDING":
            Journal(desk).settle(row["id"], result)
        guard.log(desk, "live", "took", ["budget"] if i >= 3 else [], reason="one more" if i >= 3 else "", journal_id=row["id"], amount=10)
    m = guard.mirror(desk, "live", datetime.now(timezone.utc) + timedelta(seconds=1), 1000.0)
    assert m["overrides"] == {"n": 2, "known": 1, "pnl": -10.0}
    assert m["pattern"]["rule"] == "budget" and m["pattern"]["pnl"] == -10.0 and m["pattern"]["n"] == 2


def test_the_week_sees_a_second_deposit(desk, monkeypatch):
    monkeypatch.setitem(guard.DEFAULTS, "hours_from", 0); monkeypatch.setitem(guard.DEFAULTS, "hours_to", 24)
    guard.log(desk, "live", "deposit", amount=50.0); guard.log(desk, "live", "deposit", amount=50.0)
    Journal(desk).settle(record(desk)["id"], "LOSS")
    assert guard.mirror(desk, "live", datetime.now(timezone.utc) + timedelta(seconds=1), 1000.0)["pattern"]["rule"] == "redeposit"


def test_an_empty_week_says_nothing_happened(desk):
    m = guard.mirror(desk, "live")
    assert m["blocked"]["n"] == 0 and m["blocked"]["pnl"] is None and m["pattern"] is None and m["close"]["mean"] is None


def test_the_phone_text_holds_no_amount(desk):
    ticket(desk, 1, "LOSS", 0.45)
    text = guard.mirror_text(guard.mirror(desk, "live"))
    assert "$" not in text and "Pinnacle" in text


def test_the_weekly_push_goes_once_a_week_and_only_when_asked_for(desk):
    sent = []
    push = lambda title, body: sent.append(body)
    assert guard.push_weekly(desk, "live", push) is False and not sent
    guard.save_rules(desk, {"mirror_push": True})
    assert guard.push_weekly(desk, "demo", push) is False
    assert guard.push_weekly(desk, "live", push) is True and guard.push_weekly(desk, "live", push) is False and len(sent) == 1
