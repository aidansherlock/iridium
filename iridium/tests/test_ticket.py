"""The bet ticket (iridium/engine/ticket.py) pinned to answers worked out by hand: fee, the walk through the book, the
break-even price, the stake after shrinking and caps, the score, what is saved, and the parlay check.

The base case: Pinnacle 1.80 / 2.10, so 54.03% by power and 53.97% by Shin; Kalshi asks 50c. At $1,000, quarter Kelly and a
3% cap the first pass buys 57 contracts for $29.50 (51.75c each), which asks for $11.39; 21 contracts cost $10.87."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import ticket as T
from iridium.journal import Journal

A = pytest.approx
NOW = datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)
KEY = "g1|h2h|Boston|"


def settings(**kw):
    return Settings(**{**dict(bankroll=1000.0, kelly_fraction=0.25, max_stake_pct=0.03, venues=["all"], kalshi_fee_rate=0.07, min_stake=1.0, kalshi_min_qty=1,
                              quote_stale_min=30, quote_expire_min=90), **kw})


def ts(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat()


def game(gid="g1", asks=((0.50, 1000.0),), age=1.0, start_h=3.0, pin=(1.80, 2.10), moved_min=10, move=0.03, venue="kalshi", second=None, **over):
    """One pick and its game as a saved scan holds them."""
    sides = ("Boston", "Miami")
    venues = [{"venue": venue, "decimal": 1 / (asks[0][0] + 0.02), "raw_price": asks[0][0], "fee": 0.02, "source_ts": ts(age), "captured_ts": ts(age), "point": None, "quote_status": "fresh",
               "verification": "book_read", "size": asks[0][1], "tie_rule": None, "fee_known": True, "fee_rate": None, "depth": [list(a) for a in asks], "contract": f"KX{gid}"}] if asks else []
    venues.append({"venue": "draftkings", "decimal": 1.95, "raw_price": None, "fee": 0.0, "source_ts": ts(age), "captured_ts": ts(age), "point": None, "quote_status": "fresh", "verification": "feed",
                   "size": None, "tie_rule": None, "fee_known": True, "fee_rate": None, "depth": None, "contract": None})
    ev = {"id": gid, "sport": "nba", "league": "basketball_nba", "home": "Boston", "away": "Miami", "commence": (NOW + timedelta(hours=start_h)).isoformat(), "environment": "live"}
    pick = {"event": ev, "selection_key": f"{gid}|h2h|Boston|", "market": "h2h", "side": "Boston", "point": None, "fair_prob": 0.5402783935917862, "fair_source": "pinnacle", "commence": ev["commence"],
            "best_venue": venues[0], "all_venues": venues, "decision_id": None, "scan_at": NOW.isoformat(), "stake": 25.0, "ev": 0.04, "contract": {}, "portfolio": {}, "eligibility": "eligible",
            "freshness": {"reference": {"status": "fresh", "age_min": age, "source": "pinnacle"}},
            "signals": [{"family": "pinnacle", "type": "psr", "evidence": {"net_prob_move": move, "story": {"path": [
                {"ts": ts(300), "fair": 0.54 - move}, {"ts": ts(moved_min), "fair": 0.54}, {"ts": ts(1), "fair": 0.5402}]}}}]}
    quotes = lambda i: ([{"book": "betonlineag", "class": "semi_sharp", "decimal": second[i], "point": None}] if second else [])
    market = {"sides": {s: {"fair": None, "pinnacle": {"decimal": pin[i], "point": None, "source_ts": ts(age)}, "quotes": quotes(i)} for i, s in enumerate(sides)}}
    pick.update(over)
    return pick, {"event": ev, "markets": {"h2h": market}}


def scan(*games):
    return {"environment": "live", "scan_id": 1, "board": {"picks": [g[0] for g in games]}, "events": [g[1] for g in games]}


def build(*a, s=None, bank=1000.0, venue=None, size=None, **kw):
    return T.build(scan(game(*a, **({"venue": venue} if venue == "polymarket" else {}), **kw)), s or settings(), KEY, NOW, venue=venue, size=size, bank=bank)


# ---- price, fee, fill, break-even --------------------------------------------------------------------------------------
def test_the_base_case_by_hand():
    t = build()
    assert t["eligible"] and t["reasons"] == []
    assert t["reference"]["power"] == A(0.540278, abs=1e-6) and t["reference"]["shin"] == A(0.539683, abs=1e-6) and t["reference"]["age_min"] == A(1.0)
    assert t["price"]["quantity"] == 21 and t["price"]["fee"] == A(0.37) and t["price"]["total"] == A(10.87)
    assert t["price"]["ask"] == A(0.50) and t["price"]["fill"] == A(0.50) and t["price"]["cost"] == A(10.87 / 21, abs=1e-5)
    assert t["edge"]["points"] == A(0.540278 - 10.87 / 21, abs=1e-5) and t["edge"]["dollars"] == A(21 * 0.540278 - 10.87, abs=0.01)
    assert t["break_even"]["price"] == A(0.52) and t["break_even"]["text"] == "Worth taking at 52¢ or better; now 50¢"
    assert t["stake"]["amount"] == A(10.87)


def test_the_fill_walks_the_book_for_the_size_asked():
    t = build(asks=((0.50, 20.0), (0.52, 1000.0)), size=50.0)
    q = t["price"]["quantity"]
    assert q > 20 and t["price"]["fill"] == A((20 * 0.50 + (q - 20) * 0.52) / q, abs=1e-4) and t["price"]["ask"] == A(0.50) and t["price"]["total"] <= 50.0


def test_a_price_past_the_break_even_is_not_worth_taking_and_has_no_stake():
    t = build(asks=((0.54, 1000.0),))
    assert t["edge"]["points"] < 0 and t["stake"]["amount"] == 0 and "nonpositive_net_ev" in t["reasons"]
    assert t["break_even"]["text"].endswith("now 54¢")


def test_an_unknown_fee_leaves_the_break_even_the_edge_and_the_stake_unknown_not_free():
    t = build(venue="polymarket", s=settings(polymarket_fee_rate=None))
    assert "fee_unknown" in t["reasons"] and not t["eligible"] and t["stake"]["amount"] == 0
    assert t["break_even"]["price"] is None and "unknown" in t["break_even"]["text"] and "or better" not in t["break_even"]["text"]
    assert t["edge"]["points"] is None and t["price"]["cost"] is None and t["maker"] is None


def test_a_sportsbook_price_has_no_fee_and_an_american_break_even():
    t = build(venue="draftkings")
    assert t["price"]["fee"] == 0 and t["price"]["cost"] == A(1 / 1.95) and t["maker"] is None
    assert t["break_even"]["text"] == "Worth taking at -117 or better; now -105"


# ---- not eligible ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kw,code", [
    (dict(age=45.0), "reference_stale"), (dict(age=200.0), "reference_expired"), (dict(start_h=-0.1), "event_started"),
    (dict(asks=((0.50, 5.0),)), "insufficient_depth"), (dict(fair_source="consensus"), "no_pinnacle_reference")])
def test_stale_thin_started_or_without_pinnacle_is_not_eligible_and_says_why(kw, code):
    t = build(**kw)
    assert not t["eligible"] and code in t["reasons"] and t["stake"]["amount"] == 0 and t["verdict"].startswith("Not eligible")


def test_an_order_book_that_was_not_read_is_thin_not_endless():
    p, e = game()
    p["all_venues"][0].update(depth=None, size=None, verification="feed")
    t = T.build(scan((p, e)), settings(), KEY, NOW, bank=1000.0)
    assert not t["eligible"] and "book_not_read" in t["reasons"] and t["stake"]["amount"] == 0


def test_a_missing_pinnacle_side_leaves_the_uncertainty_unknown_and_the_stake_zero():
    p, e = game()
    e["markets"]["h2h"]["sides"]["Miami"]["pinnacle"] = None
    t = T.build(scan((p, e)), settings(), KEY, NOW, bank=1000.0)
    assert t["reference"]["uncertainty"] is None and "uncertainty_unknown" in t["reasons"] and t["stake"]["amount"] == 0


# ---- the stake ---------------------------------------------------------------------------------------------------------
def test_the_stake_shrinks_to_zero_as_the_edge_reaches_the_uncertainty():
    assert T.governed(0.54, 0.50, 0.0, 0.25, 1.0) == A(0.25 * 0.04 / 0.50)
    assert T.governed(0.54, 0.50, 0.02, 0.25, 1.0) == A(0.25 * 0.08 * 0.5)
    assert T.governed(0.54, 0.50, 0.04, 0.25, 1.0) == 0 and T.governed(0.54, 0.50, 0.09, 0.25, 1.0) == 0 and T.governed(0.50, 0.54, 0.0, 0.25, 1.0) == 0


def test_the_cap_holds_and_the_room_left_under_the_limits_holds():
    assert T.governed(0.80, 0.50, 0.0, 0.25, 0.03) == A(0.03)
    t = build(portfolio={"approved_stake": 2.0, "room_left": {"total": 100.0, "event": 4.0}})
    assert 0 < t["stake"]["amount"] <= 6.0


def test_without_a_bankroll_no_stake_is_suggested():
    t = build(bank=None)
    assert t["stake"]["amount"] == 0 and t["stake"]["note"] == "Set your bankroll to see a stake." and t["price"]["cost"]


def test_the_bankroll_is_the_stated_one_moved_only_by_bets_settled_before_today(tmp_path, monkeypatch):
    monkeypatch.delenv("BANKROLL", raising=False)                                                            # the owner's .env may state one
    st = Store(tmp_path / "a.sqlite")
    j = Journal(st)
    assert T.day_bankroll(st, settings(), "live", NOW)["amount"] is None                                     # nothing stated yet
    assert T.day_bankroll(st, settings(), "demo", NOW)["amount"] == 1000.0                                   # the sample desk has a sample bankroll
    j.save_settings({"bankroll": 1000.0, "setup_done": True})
    st.meta_set("bankroll_set_at", (NOW - timedelta(days=3)).isoformat())
    for profit, at in ((200.0, NOW - timedelta(days=1)), (-50.0, NOW - timedelta(hours=1)), (999.0, NOW - timedelta(days=9))):
        st.execute("INSERT INTO journal(result,profit,settled_at,environment,stake,odds_decimal) VALUES('WIN',?,?,'live',10,2.0)", (profit, at.isoformat()))
    assert T.day_bankroll(st, settings(), "live", NOW)["amount"] == A(1200.0)                                # not today's result, not one from before it was stated
    j.save_settings({"bankroll": 500.0})
    assert T.day_bankroll(st, settings(), "live", NOW)["amount"] == A(500.0)


# ---- resting a bid ------------------------------------------------------------------------------------------------------
def test_the_resting_price_is_the_best_one_that_is_still_positive_and_below_the_ask():
    t = build()                                                  # 54c would still pay, but it would cross a 50c ask
    assert t["maker"]["price"] == A(0.49) and t["maker"]["fee_saved"] == A(0.37)
    wide = build(asks=((0.60, 1000.0),))["maker"]
    assert wide["price"] == A(0.54) and wide["price_if_fee"] == A(0.53)     # 0.0175 x .54 x .46 = 0.43c a contract: 54c would cost 54.4c or more against 54.03c
    assert t["maker"]["price_if_fee"] == A(0.49)                             # room to spare: the fee changes nothing


# ---- the score ----------------------------------------------------------------------------------------------------------
def test_the_score_counts_checks_and_an_unknown_is_not_a_pass():
    t = build(second=(1.80, 2.10))
    assert [c["pass"] for c in t["score"]["checks"]] == [True] * 6 and t["score"]["passed"] == 6 and t["score"]["band"] == "5 to 6"
    u = build()
    assert u["score"]["passed"] == 5 and next(c for c in u["score"]["checks"] if c["key"] == "second_source")["pass"] is None
    old = build(moved_min=200, move=0.002)
    assert old["score"]["passed"] == 3 and old["score"]["band"] == "3 to 4"


# ---- saved tickets and their grades --------------------------------------------------------------------------------------
def grade(st, i, close, decimal=2.0, clv=None):
    st.execute("UPDATE decisions SET close_status='qualified', close_fair=?, clv_points=? WHERE id=?", (close, close - 1 / decimal if clv is None else clv, i))


def saved(st, *games):
    Journal(st).save_settings({"bankroll": 1000.0, "setup_done": True})
    for g in games:
        p = g[0]
        p["decision_id"] = st.save_decision(1, "live", "nba", p["event"]["id"], p["selection_key"], "h2h", "Boston", None, "A", "eligible", [], 0, 0, 0.54, "pinnacle", None, 0.04, "kalshi", 2.0,
                                            None, None, 0.01, 10.0, "p", {}, run_id="live")
    return T.save(st, scan(*games), settings(), NOW)


def test_a_ticket_is_saved_once_for_a_price_worth_taking_and_cannot_be_rewritten(tmp_path):
    st = Store(tmp_path / "a.sqlite")
    assert saved(st, game(), game("g2", asks=((0.56, 1000.0),)), game("g3", age=45.0)) == 1                  # one worth taking, one too dear, one stale
    assert T.save(st, scan(game()), settings(), NOW) == 0
    with pytest.raises(Exception, match="sealed"):
        st.execute("UPDATE tickets SET cost=0.1")
    assert json.loads(st.query("SELECT payload FROM tickets")[0]["payload"])["selection_key"] == KEY


def test_the_band_table_grades_against_the_close_after_the_fee_and_stays_unproven_below_200(tmp_path):
    st = Store(tmp_path / "a.sqlite")
    saved(st, game(), game("g2"), game("g4"))
    grade(st, 1, 0.56), grade(st, 2, 0.51)                                                                  # cost 51.76c: one beats it, one does not
    b = T.scoreboard(st, "live")
    row = next(x for x in b["bands"] if x["band"] == "5 to 6")
    assert row["alerts"] == 3 and row["graded"] == 2 and row["beat"] == 1 and row["unproven"] and b["needed"] == 200
    assert row["clv"]["mean"] == A((0.56 + 0.51) / 2 - 10.87 / 21, abs=1e-4) and row["clv"]["lo"] < row["clv"]["mean"] < row["clv"]["hi"]
    assert [x["band"] for x in b["bands"]] == ["5 to 6", "3 to 4", "0 to 2"]


def test_a_moved_line_uses_the_adjusted_close(tmp_path):
    st = Store(tmp_path / "a.sqlite")
    saved(st, game())
    grade(st, 1, 0.50, clv=0.50 + 0.04 - 0.50)                                                              # the close was at a line worth 4 points more
    assert T.scoreboard(st, "live")["bands"][0]["clv"]["mean"] == A(0.54 - 10.87 / 21, abs=1e-4)


def test_posted_and_taken_outcomes_are_measured_from_recorded_asks(tmp_path):
    st = Store(tmp_path / "a.sqlite")
    saved(st, game(), game("g2"))
    for gid, ask, close in (("g1", 0.49, 0.45), ("g2", 0.55, 0.60)):                                        # the bid at 49c is reached only in the game that went wrong
        st.execute("INSERT INTO quotes(event_id,ts,book,market,outcome,decimal,point,captured_ts) VALUES(?,?,'kalshi','h2h','Boston',?,NULL,?)",
                   (gid, (NOW + timedelta(hours=1)).isoformat(), 1 / ask, (NOW + timedelta(hours=1)).isoformat()))
    grade(st, 1, 0.45), grade(st, 2, 0.60)
    r = T.scoreboard(st, "live")["resting"]
    assert r["taken"]["n"] == 2 and r["reached"]["n"] == 1 and r["missed"]["n"] == 1
    assert r["reached"]["mean"] == A(0.45 - 0.49) and r["missed"]["mean"] == A(0.60 - 0.49)


# ---- parlays -------------------------------------------------------------------------------------------------------------
def test_a_parlay_multiplies_the_legs_and_shows_what_the_quote_keeps():
    r = T.parlay(scan(game(), game("g2")), settings(), [KEY, "g2|h2h|Boston|"], 0.35, NOW, bank=1000.0)
    assert r["fair"] == A(0.5402784 ** 2, abs=1e-6) and r["keeps"] == A(1 - 0.5402784 ** 2 / 0.35, abs=1e-5) and r["text"] == "This quote keeps 16.6% for the seller"
    assert r["stake"] == 0
    cheap = T.parlay(scan(game(), game("g2")), settings(), [KEY, "g2|h2h|Boston|"], 0.10, NOW, bank=1000.0)
    assert cheap["stake"] == A(1000 * 0.03 / 2) and cheap["text"] == "This quote pays 191.9% more than the legs are worth"


def test_legs_in_one_game_are_not_multiplied_into_a_stake():
    a, e = game()
    b = {**a, "selection_key": "g1|totals|Over|210.5", "market": "h2h"}
    s = scan((a, e))
    s["board"]["picks"].append(b)
    r = T.parlay(s, settings(), [a["selection_key"], b["selection_key"]], 0.10, NOW, bank=1000.0)
    assert r["correlated"] and r["stake"] == 0 and "share a game" in r["note"]


def test_a_parlay_with_a_stale_leg_is_not_priced_and_one_leg_is_refused():
    r = T.parlay(scan(game(), game("g2", age=45.0)), settings(), [KEY, "g2|h2h|Boston|"], 0.10, NOW, bank=1000.0)
    assert r["fair"] is None and r["stake"] == 0 and "g2" in json.dumps(r["legs"])
    with pytest.raises(ValueError):
        T.parlay(scan(game()), settings(), [KEY], 0.10, NOW)


# ---- replay ---------------------------------------------------------------------------------------------------------------
def test_stored_scans_replayed_never_suggest_a_stake_on_stale_or_thin_inputs(tmp_path):
    from iridium.engine.scan import run_scan
    st = Store(tmp_path / "a.sqlite")
    s = settings(demo_mode=True) if "demo_mode" in Settings.__dataclass_fields__ else settings()
    run_scan(s, st, mode="demo")
    last = json.loads(st.meta_get("last_scan_json"))
    at = datetime.fromisoformat(last["finished"])
    staked = 0
    for minutes in (0, 20, 45, 120, 60 * 24 * 30):
        for p in last["board"]["picks"]:
            for v in [None] + [x["venue"] for x in p["all_venues"]]:
                t = T.build(last, s, p["selection_key"], at + timedelta(minutes=minutes), venue=v, bank=1000.0)
                staked += t["stake"]["amount"] > 0
                if t["stake"]["amount"] > 0:
                    # by hand: the Pinnacle price goes stale at 30 minutes, at 60 for a game more than a day away and at 15
                    # inside two hours of the start (horizon_scale). Which of these the demo day deals depends on the date.
                    away = (datetime.fromisoformat(p.get("commence") or p["event"]["commence"]) - at).total_seconds() / 60 - minutes
                    limit = 30.0 * (2.0 if away > 24 * 60 else 0.5 if away < 120 else 1.0)
                    assert minutes <= limit and t["eligible"] and t["reference"]["status"] == "fresh" and t["edge"]["points"] > t["reference"]["uncertainty"]
                if t["price"].get("kind") == "contract" and not t["price"].get("available"):
                    assert t["stake"]["amount"] == 0
    assert staked                                                # the check means nothing if no ticket ever had a stake


# ---- the three no-vig methods, the room for error and the large-gap recheck ---------------------------------------------
def test_the_reference_shows_all_three_no_vig_methods_by_hand():
    # 1/1.80 = 0.555556 and 1/2.10 = 0.476190 add to 1.031746, so proportional is 0.555556 / 1.031746 = 0.538462
    r = build()["reference"]
    assert r["proportional"] == A(0.538462, abs=1e-6) and r["power"] == A(0.540278, abs=1e-6) and r["shin"] == A(0.539683, abs=1e-6)
    assert build(pin=(1.80, None))["reference"]["proportional"] is None


def test_the_room_for_error_is_the_edge_less_the_doubt_and_unknown_without_the_doubt():
    # edge 0.540278 - 10.87 / 21 = 0.022659; doubt |0.540278 - 0.539683| + 0.005 x 1/30 = 0.000762; room 0.021897
    t = build()
    assert t["edge"]["room"] == A(0.021897, abs=2e-6) and t["recheck"] is False
    assert build(pin=(1.80, None))["edge"]["room"] is None


def test_a_gap_of_ten_points_or_more_asks_for_a_recheck_and_changes_no_stake():
    wide, near = build(asks=((0.40, 1000.0),)), build(asks=((0.50, 1000.0),))
    assert wide["edge"]["points"] >= 0.10 and wide["recheck"] is True and near["recheck"] is False
    assert wide["eligible"] and wide["reasons"] == [] and wide["stake"]["amount"] > near["stake"]["amount"]
