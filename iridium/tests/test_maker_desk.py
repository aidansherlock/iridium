"""The maker desk on the pricing bridge: the resting-bid plan next to the taker price, and the settlement-rule warnings.
The plan is Pinnacle's no-vig probability run through Kalshi's published fee schedule (iridium/core/ev.py); no venue is asked."""
import re
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.markets import bridge
from iridium.markets.contracts import settlement_divergence_warnings
from iridium.markets.view import OutcomeView
from iridium.models import Quote

A = pytest.approx
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
START = NOW + timedelta(hours=6)
DISCLAIMER = "General contract summary only; verify the full exchange rulebook before trading."


def settings(**kw):
    base = dict(bankroll=1000.0, kelly_fraction=0.25, max_stake_pct=0.03, venues=["all"], kalshi_fee_rate=0.07, polymarket_fee_rate=None,
                min_stake=1.0, kalshi_min_qty=1, polymarket_min_qty=5, quote_stale_min=30, quote_expire_min=90)
    return Settings(**{**base, **kw})


def book(decimal, name="draftkings", point=None, market="h2h"):
    t = NOW - timedelta(minutes=1)
    return Quote(name, market, "Boston Celtics", decimal, point, t, t)


def kalshi(price=0.55, **kw):
    t = NOW - timedelta(minutes=1)
    return Quote("kalshi", "h2h", "Boston Celtics", 1.0 / price, None, t, t, verification="book_read", depth=[(price, 1000.0)], **kw)


def view(fair, *quotes, point=None, source="pinnacle", ref_age_min=1.0):
    return OutcomeView("Boston Celtics", point, fair=fair, fair_source=source, quotes=list(quotes), ref_ts=NOW - timedelta(minutes=ref_age_min))


def plan(ov, s=None, sport="nba", three_way=False):
    return bridge.best_for(ov, s or settings(), NOW, START, sport, three_way)["maker_plan"]


# ---- the plan on the bridge ----------------------------------------------------------------------------------------
def test_best_for_carries_both_maker_plans_at_the_default_size():
    mp = plan(view(0.60, book(1.70)))
    assert (mp["status"], mp["reason"], mp["contracts"], mp["min_ev"], mp["fair_prob"]) == ("ok", None, 100.0, A(0.015), 0.60)
    zero, tier = mp["maker_zero"], mp["maker_fee_tier"]
    assert (zero["target_maker_bid_cents"], zero["maker_fee_total"], zero["fee_saved_total"]) == (59, 0.0, A(1.70))
    assert zero["maker_ev"] == A(0.016949, abs=1e-6) and (zero["cancel_trigger_prob"], zero["cancel_trigger_american"]) == (A(0.59), -144)
    assert (tier["target_maker_bid_cents"], tier["maker_fee_total"]) == (58, A(0.43))
    assert tier["maker_ev"] == A(0.026870, abs=1e-6) and (tier["cancel_trigger_prob"], tier["cancel_trigger_american"]) == (A(0.5843), -141)
    assert zero["taker_max_ask_cents"] == 57


def test_the_plan_needs_no_kalshi_quote_and_leaves_the_taker_answer_alone():
    ov = view(0.60, book(1.70))                                 # a sportsbook price only: nothing was read from Kalshi
    r = bridge.best_for(ov, settings(), NOW, START, "nba")
    assert r["maker_plan"]["status"] == "ok" and r["best"].venue == "draftkings"
    assert r["ev"] == A(0.60 * 0.70 - 0.40) and r["stake"] > 0 and r["reasons"] == []     # the taker side, as before


def test_the_users_size_and_edge_buffer_are_used():
    s = settings()
    s.maker_default_contracts, s.maker_min_ev_pct = 10.0, 3.0   # type: ignore[attr-defined]
    mp = plan(view(0.60, book(1.70)), s)
    assert (mp["contracts"], mp["min_ev"]) == (10.0, A(0.03))
    assert mp["maker_zero"]["target_maker_bid_cents"] == 58     # 0.60 / 0.59 - 1 = 1.69% is under 3%; 0.60 / 0.58 - 1 = 3.45%
    assert mp["maker_fee_tier"]["maker_fee_total"] == A(0.05)   # 0.0175 x 10 x 0.57 x 0.43 = 0.0429, up to 5c
    assert mp["maker_fee_tier"]["target_maker_bid_cents"] == 57 # 58c + 0.5c = 0.585 is 2.56%; 57c + 0.5c = 0.575 is 4.35%


@pytest.mark.parametrize("ov, sport, reason", [
    (view(None, book(1.70)), "nba", "missing_inputs"),
    (view(0.60, book(1.70), source="consensus"), "nba", "no_pinnacle_reference"),
    (view(0.60, book(1.70), ref_age_min=45.0), "nba", "reference_stale"),
    (view(0.60, book(1.70), ref_age_min=600.0), "nba", "reference_expired"),
    (view(0.60, book(1.70)), "nfl", "settlement_unknown"),                       # an NFL game can tie; no rule was declared
    (view(0.60, book(1.70, point=-3.0, market="spreads"), point=-3.0), "nba", "settlement_unknown"),   # a whole-number line can push
])
def test_no_plan_without_its_inputs(ov, sport, reason):
    mp = plan(ov, sport=sport)
    assert (mp["status"], mp["reason"], mp["maker_zero"], mp["maker_fee_tier"]) == ("unknown", reason, None, None)


def test_a_declared_tie_rule_is_priced_into_the_plan():
    mp = plan(view(0.60, book(1.70), kalshi(0.55, tie_rule="loss")), sport="nfl")
    assert (mp["status"], mp["tie_rule"], mp["p_tie"]) == ("ok", "loss", A(0.003))
    z = mp["maker_zero"]
    assert z["target_maker_bid_cents"] == 58                    # P(win) = 0.60 x 0.997 = 0.5982; 0.5982 / 0.59 - 1 = 1.39%, 0.5982 / 0.58 - 1 = 3.14%
    assert z["cancel_trigger_prob"] == A(0.58 / 0.997, abs=1e-9)


def test_a_half_point_spread_plans_like_a_moneyline():
    mp = plan(view(0.60, book(1.70, point=-3.5, market="spreads"), point=-3.5))
    assert mp["status"] == "ok" and mp["maker_zero"]["target_maker_bid_cents"] == 59


# ---- the settlement-rule warnings ----------------------------------------------------------------------------------
def codes(sport, market="h2h", tie_rule=None, three_way=False):
    return {w["code"]: w for w in settlement_divergence_warnings(sport, market, tie_rule, three_way)}


def test_every_warning_has_the_same_shape_and_the_disclaimer():
    for sport, three_way in (("mlb", False), ("soccer", True), ("nfl", False), ("nba", False), ("nhl", False), ("tennis", False)):
        for w in settlement_divergence_warnings(sport, "h2h", None, three_way):
            assert set(w) == {"code", "severity", "title", "detail", "disclaimer"}
            assert w["severity"] in ("warn", "info") and w["disclaimer"] == DISCLAIMER and w["title"] and w["detail"]
            text = w["title"] + " " + w["detail"]
            assert "—" not in text and not re.search(r"\b(guaranteed|sharp money|verified picks|winning|lock|fixed)\b", text, re.I)


def test_the_summary_reminder_is_always_there():
    for sport in ("mlb", "nba", "soccer", "tennis"):
        assert codes(sport)["summary_not_full_rules"]["severity"] == "info"


def test_mlb_postponement_and_soccer_draw():
    assert codes("mlb")["mlb_postponement"]["severity"] == "warn" and "mlb_postponement" not in codes("nba")
    assert codes("soccer", three_way=True)["soccer_regulation_draw"]["severity"] == "warn"
    assert "soccer_regulation_draw" in codes("soccer") and "soccer_regulation_draw" not in codes("mlb")


def test_tie_rules():
    assert codes("nfl")["tie_rule_unknown"]["severity"] == "warn"                    # a tie is possible and no rule is declared
    assert "unknown tie rule blocks EV sizing" in codes("nfl")["tie_rule_unknown"]["detail"]
    assert codes("nfl", tie_rule="loss")["tie_rule_differs"]["severity"] == "warn" and "tie_rule_unknown" not in codes("nfl", tie_rule="loss")
    assert "tie_rule_differs" in codes("nhl", tie_rule="split")                      # declared as something other than a refund
    assert codes("nba")["overtime_rule_unverified"]["severity"] == "info"            # no tie possible, rule simply not read
    assert not {"tie_rule_unknown", "tie_rule_differs", "overtime_rule_unverified"} & set(codes("nba", tie_rule="push"))
    assert "tie_rule_unknown" not in codes("nfl", market="totals")                   # a total has no tie; its push is the line's


def test_best_for_carries_the_warnings():
    r = bridge.best_for(view(0.60, book(1.70)), settings(), NOW, START, "mlb")
    assert {"mlb_postponement", "summary_not_full_rules"} <= {w["code"] for w in r["settlement_warnings"]}
    assert bridge.best_for(view(0.60, book(1.70)), settings(), NOW, START)["settlement_warnings"] == []     # no sport named: nothing to say


# ---- the gated consensus reference and the inventory lean ---------------------------------------------------------
def _pair(name, d):
    t = NOW - timedelta(minutes=1)
    return Quote(name, "h2h", "Boston Celtics", d, None, t, t), Quote(name, "h2h", "New York Knicks", d, None, t, t)


def test_three_fresh_low_hold_books_stand_in_for_a_missing_pinnacle():
    ov = view(0.50, book(1.91), source="consensus")
    ov.ref_books = [_pair("draftkings", 1.91), _pair("fanduel", 1.92), _pair("betmgm", 1.93)]
    mp = plan(ov)
    assert (mp["status"], mp["reference_kind"], mp["reference_books"], mp["fair_source"]) == ("ok", "sharp_consensus", 3, "consensus")
    assert mp["min_ev"] == pytest.approx(0.025)                               # the 1.5% buffer, one point wider
    assert mp["maker_zero"]["target_maker_bid_cents"] == 48                   # 50 / 1.025 = 48.78c, so 48c is the highest whole cent
    ov.ref_books = ov.ref_books[:2]
    assert plan(ov)["reason"] == "no_pinnacle_reference"                      # two books are not a consensus


def test_the_bid_leans_against_money_already_on_the_game():
    flat, full = plan(view(0.55, book(1.70))), plan(view(0.55, book(1.70)))
    bridge.apply_inventory(flat, 0.0, 50.0, settings())
    bridge.apply_inventory(full, 40.0, 50.0, settings())
    z0, z1 = flat["maker_zero"], full["maker_zero"]
    assert (flat["inventory_lean_pts"], flat["reducing_risk"], z0["skewed_maker_bid_cents"], z0["unwind_maker_ask_cents"]) == (0.0, False, 54, 56)
    assert full["inventory_lean_pts"] == pytest.approx(0.024) and full["reducing_risk"] is True and full["inventory_utilization"] == 0.8
    assert (z1["target_maker_bid_cents"], z1["skewed_maker_bid_cents"], z1["unwind_maker_ask_cents"]) == (54, 51, 54)   # 52.6 / 1.015 = 51.82c
    unknown = plan(view(0.60, book(1.70)), sport="nfl")
    bridge.apply_inventory(unknown, 40.0, 50.0, settings())
    assert "inventory_lean_pts" not in unknown                                # an unknown plan stays unknown
