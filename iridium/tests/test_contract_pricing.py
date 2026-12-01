"""The live contract pricing (iridium/markets/bridge.py) pinned to answers worked out by hand: the order book walk, the fee
on the whole order, the all-in cost per share, the EV and stake at that cost, tie and push cash flows, and the order a fixed
budget buys. Audit finding 4 (docs/audit/PHASE0-2026-11-30.md). If one of these fails, the app is pricing wrongly.

Every case uses a 1,000 bankroll, quarter Kelly, a 3% cap and Kalshi's 7% fee rate, rounded up to the cent once per order."""
from datetime import datetime, timedelta, timezone

import pytest

from iridium.config import Settings
from iridium.markets import bridge
from iridium.markets.view import OutcomeView
from iridium.models import Quote, VenuePrice

A = pytest.approx
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
START = NOW + timedelta(hours=6)             # between 2 and 24 hours out: the base freshness limits apply
DEEP = [(0.50, 1000.0)]


def settings(**kw):
    base = dict(bankroll=1000.0, kelly_fraction=0.25, max_stake_pct=0.03, venues=["all"], kalshi_fee_rate=0.07, polymarket_fee_rate=None,
                min_stake=1.0, kalshi_min_qty=1, polymarket_min_qty=5, quote_stale_min=30, quote_expire_min=90)
    return Settings(**{**base, **kw})


def contract(depth, venue="kalshi", age_min=1.0, **kw):
    t = NOW - timedelta(minutes=age_min)
    return Quote(venue, "h2h", "Boston Celtics", 1.0 / depth[0][0], None, t, t, verification="book_read", depth=list(depth), **kw)


def book(decimal, name="draftkings", point=None, market="h2h"):
    t = NOW - timedelta(minutes=1)
    return Quote(name, market, "Boston Celtics", decimal, point, t, t)


def view(fair, *quotes, point=None):
    return OutcomeView("Boston Celtics", point, fair=fair, fair_source="pinnacle", quotes=list(quotes), ref_ts=NOW - timedelta(minutes=1))


def price(ov, s, qty=None):
    return bridge.venue_prices(ov, s, NOW, START, qty)[0]


def share(cost, tie_rule=None, venue="kalshi"):
    """A contract already priced at an all-in `cost` per share."""
    return VenuePrice(venue, 1.0 / cost, 0.50, tie_rule=tie_rule)


# ---- the fee for an order --------------------------------------------------------------------------------------------
def test_the_fee_follows_the_venue_and_a_published_rate_wins():
    s = settings()
    assert bridge.contract_fee("kalshi", 0.50, s, 100) == A(1.75)                      # 0.07 x 100 x 0.25
    assert bridge.contract_fee("kalshi", 0.50, s, 100, fee_rate=0.035) == A(0.88)      # the market's own rate: 0.875, up to 0.88
    assert bridge.contract_fee("polymarket", 0.40, s, 100) is None                     # no rate known: unknown, never zero
    assert bridge.contract_fee("polymarket", 0.40, s, 100, fee_rate=0.02) == A(0.48)   # 100 x 0.40 x 0.60 x 0.02
    assert bridge.contract_fee("draftkings", 0.50, s, 100) == 0.0                      # a sportsbook price has no fee on top


# ---- one venue price: fill, fee, all-in cost ---------------------------------------------------------------------------
def test_one_share_at_50c_costs_52c_all_in():
    v = price(view(0.60, contract(DEEP)), settings())
    assert (v.raw_price, v.fee, v.fill_qty, v.partial) == (A(0.50), A(0.02), 1.0, False)   # 0.0175 rounds up to 2c
    assert v.decimal == A(1 / 0.52)


def test_the_fee_is_spread_over_the_whole_order():
    v = price(view(0.60, contract(DEEP)), settings(), qty=100)
    assert v.fee == A(1.75)
    assert v.decimal == A(1 / 0.5175)                      # 50c + 1.75 / 100, not 50c + 2c


def test_a_large_order_walks_up_the_book():
    asks = [(0.40, 50.0), (0.45, 50.0), (0.50, 100.0)]
    v = price(view(0.60, contract(asks)), settings(), qty=120)
    assert v.raw_price == A(0.4375)                        # (50 x 0.40 + 50 x 0.45 + 20 x 0.50) / 120 = 52.50 / 120
    assert v.fee == A(2.07)                                # 0.07 x 120 x 0.4375 x 0.5625 = 2.0672, up to 2.07
    assert v.decimal == A(1 / 0.45475)                     # 0.4375 + 2.07 / 120
    assert (v.fill_qty, v.partial) == (120.0, False)


def test_a_thin_book_fills_what_it_has_and_says_so():
    v = price(view(0.60, contract([(0.40, 50.0)])), settings(), qty=120)
    assert (v.fill_qty, v.partial, v.raw_price) == (50.0, True, A(0.40))
    assert v.fee == A(0.84)                                # 0.07 x 50 x 0.40 x 0.60, on the 50 that fill
    assert v.decimal == A(1 / 0.4168)                      # 0.40 + 0.84 / 50


def test_an_unknown_fee_is_not_priced_as_zero_and_is_not_usable():
    v = price(view(0.60, contract(DEEP, venue="polymarket")), settings())
    assert (v.fee_known, bridge.usable(v)) == (False, False)
    v = price(view(0.60, contract(DEEP, venue="polymarket", fee_rate=0.02)), settings(), qty=100)
    assert (v.fee_known, v.fee) == (True, A(0.5))          # 100 x 0.50 x 0.50 x 0.02
    assert v.decimal == A(1 / 0.505)


def test_a_sportsbook_price_passes_through_and_the_best_payout_is_first():
    vs = bridge.venue_prices(view(0.60, contract(DEEP), book(2.0)), settings(), NOW, START)
    assert [(v.venue, v.raw_price, v.fee) for v in vs] == [("draftkings", None, 0.0), ("kalshi", A(0.50), A(0.02))]
    assert [v.decimal for v in vs] == [A(2.0), A(1 / 0.52)]    # the same 50c is worth less after the fee


# ---- EV and stake at the all-in cost -------------------------------------------------------------------------------------
def test_a_sportsbook_pick_at_even_money():
    r = bridge.best_for(view(0.55, book(2.0)), settings(), NOW, START, "nba")
    assert (r["ev"], r["edge"], r["full_kelly"]) == (A(0.10), A(0.05), A(0.10))     # 0.55 x 1 - 0.45; Kelly (0.55 - 0.45) / 1
    assert (r["kelly_pct"], r["stake"], r["reasons"]) == (A(0.025), A(25.0), [])    # a quarter of 10% of 1,000


def test_a_contract_stake_is_capped_and_sized_in_whole_contracts():
    # 60% fair, 50c ask. One share costs 52c: Kelly (0.60 - 0.52) / 0.48 = 16.7%, a quarter is 4.2%, over the 3% cap: 30.00.
    # 30.00 / 0.50 = 60 contracts. At 60 the fee is 1.05, so the cost is 0.5175 and the stake is still capped: settled.
    r = bridge.best_for(view(0.60, contract(DEEP)), settings(), NOW, START, "nba")
    assert (r["quantity"], r["stake"], r["kelly_pct"]) == (60, A(30.0), A(0.03))
    assert r["best"].fee == A(1.05) and r["best"].decimal == A(1 / 0.5175)
    assert r["ev"] == A(0.0825 / 0.5175)                   # +15.94% per dollar of all-in cost
    assert r["edge"] == A(0.0825)
    assert r["full_kelly"] == A(0.0825 / 0.4825)
    assert "capped at 3%" in r["stake_note"]


def test_the_size_and_the_fee_are_solved_together():
    # 55% fair, 50c ask, under the cap, so the stake moves with the fee:
    #   contracts   fee     cost per share      Kelly        quarter-Kelly stake   contracts it buys
    #       1       0.02    0.52                6.25%        15.6                  31
    #      31       0.55    0.5 + 0.55 / 31     6.69%        16.72                 33
    #      33       0.58    0.5 + 0.58 / 33     6.72%        16.80                 34
    #      34       0.60    0.5 + 0.60 / 34     6.71%        16.77                 34   settled
    r = bridge.best_for(view(0.55, contract(DEEP)), settings(), NOW, START, "nba")
    cost = 0.5 + 0.60 / 34
    assert (r["quantity"], r["stake"]) == (34, A(16.77))
    assert r["best"].fee == A(0.60)
    assert r["ev"] == A(0.0625)                            # 0.55 / cost - 1, and 0.55 x 34 / 17.60 is exactly 1.0625
    assert r["full_kelly"] == A((0.55 - cost) / (1 - cost))
    assert r["kelly_pct"] == A(0.016768, abs=1e-6)


def test_zero_stays_zero_when_the_fee_eats_the_edge():
    # 59c against a 60% fair looks like an edge. The fee on one share is 0.07 x 0.59 x 0.41 = 1.7c, up to 2c: 61c all-in.
    r = bridge.best_for(view(0.60, contract([(0.59, 1000.0)])), settings(), NOW, START, "nba")
    assert r["ev"] == A(-0.01 / 0.61)
    assert (r["stake"], r["kelly_pct"], r["reasons"]) == (0.0, 0.0, ["nonpositive_net_ev"])


def test_an_unknown_fee_carries_no_stake():
    r = bridge.best_for(view(0.60, contract(DEEP, venue="polymarket")), settings(), NOW, START, "nba")
    assert (r["stake"], r["ev"], r["reasons"]) == (0.0, None, ["fee_unknown"])


# ---- depth ---------------------------------------------------------------------------------------------------------------
def test_a_book_that_fills_under_three_quarters_of_the_order_carries_no_stake():
    r = bridge.best_for(view(0.60, contract([(0.50, 40.0)])), settings(), NOW, START, "nba")    # wants 60, 40 on offer, floor 45
    assert (r["quantity"], r["stake"], r["reasons"]) == (60, 0.0, ["insufficient_depth"])
    assert "Only 40 of 60" in r["stake_note"]


def test_a_book_that_fills_most_of_the_order_is_sized_to_what_it_can_fill():
    r = bridge.best_for(view(0.60, contract([(0.50, 50.0)])), settings(), NOW, START, "nba")    # wants 60, 50 on offer
    assert (r["quantity"], r["stake"], r["reasons"]) == (60, A(25.0), [])       # 50 x 0.50, not the 30.00 Kelly asked for
    assert r["best"].fee == A(0.88)                                             # 0.07 x 50 x 0.25 = 0.875, up to 0.88
    assert r["ev"] == A(0.0824 / 0.5176)                                        # cost 0.50 + 0.88 / 50


# ---- freshness -----------------------------------------------------------------------------------------------------------
def test_an_order_book_read_goes_stale_after_seven_and_a_half_minutes():
    # base limit 30 minutes, halved for a prediction market, halved again for an order-book read
    fresh = bridge.best_for(view(0.60, contract(DEEP, age_min=7)), settings(), NOW, START, "nba")
    stale = bridge.best_for(view(0.60, contract(DEEP, age_min=8)), settings(), NOW, START, "nba")
    assert (fresh["stake"], fresh["reasons"]) == (A(30.0), [])
    assert (stale["stake"], stale["reasons"]) == (0.0, ["quote_stale"])


def test_inside_two_hours_of_the_start_the_limit_halves_again():
    r = bridge.best_for(view(0.60, contract(DEEP, age_min=4)), settings(), NOW, NOW + timedelta(minutes=90), "nba")   # limit 3.75
    assert (r["stake"], r["reasons"]) == (0.0, ["quote_stale"])


# ---- ties and pushes -----------------------------------------------------------------------------------------------------
def test_a_tie_the_share_loses_on_turns_an_edge_into_a_loss():
    # 55% to win when the game is decided, a 10% tie, 52c all-in: the share wins 0.55 x 0.90 = 49.5% of the time
    r = bridge._ev_and_plan(view(0.55), share(0.52, "loss"), settings(), 0.10, False)
    assert r["ev"] == A(-0.025 / 0.52)                     # -4.81%
    assert r["plan"] is None


def test_each_declared_tie_rule_is_its_own_cash_flow():
    s = settings()
    win = bridge._ev_and_plan(view(0.55), share(0.52, "win"), s, 0.10, False)      # a NO share: the tie pays the full dollar
    assert win["ev"] == A(0.075 / 0.52)                    # 0.495 + 0.10 = 59.5c expected for 52c
    assert win["plan"].full_kelly == A(0.075 / 0.48) and win["plan"].stake == A(30.0)      # 15.6%, quarter 3.9%, capped
    half = bridge._ev_and_plan(view(0.55), share(0.52, "half"), s, 0.10, False)
    assert half["ev"] == A(0.025 / 0.52)                   # 0.495 + 0.10 x 0.50 = 54.5c
    assert half["plan"].stake == A(13.02)                  # Kelly 0.025 / 0.48 = 5.21%, quarter 1.30%


def test_a_refunded_tie_matches_the_sportsbook_at_the_same_price():
    s = settings()
    refund = bridge._ev_and_plan(view(0.55), share(0.50, "push"), s, 0.10, False)
    at_book = bridge._ev_and_plan(view(0.55), VenuePrice("draftkings", 2.0), s, 0.0, False, p_push=0.10)
    assert refund["ev"] == A(0.09) and at_book["ev"] == A(0.09)        # (0.55 - 0.45) x 0.90: a tenth of the time nothing happens
    assert refund["plan"].stake == A(25.0) and at_book["plan"].stake == A(25.0)     # Kelly sizes on the decided games: 10%


def test_an_nfl_moneyline_share_carries_the_tie():
    yes = contract(DEEP, tie_rule="loss")
    r = bridge.best_for(view(0.60, yes), settings(), NOW, START, "nfl")
    assert r["tie_probability"] == A(0.003)
    assert r["ev"] == A((0.60 * 0.997 - 0.5175) / 0.5175)              # 60 contracts at 0.5175, winning 59.82% of the time
    assert r["settlement"]["status"] == "declared" and r["stake"] == A(30.0)


def test_a_share_with_no_declared_tie_rule_is_not_compared():
    r = bridge.best_for(view(0.60, contract(DEEP)), settings(), NOW, START, "nfl")
    assert (r["stake"], r["ev"], r["reasons"]) == (0.0, None, ["settlement_unknown"])


def test_a_whole_number_spread_gives_back_the_push():
    # NBA margins spread about 12 points: a push on -3 is 0.3989 / 12 = 3.32% of games
    r = bridge.best_for(view(0.55, book(2.0, point=-3.0, market="spreads"), point=-3.0), settings(), NOW, START, "nba")
    assert r["push_probability"] == A(0.3989 / 12)
    assert r["ev"] == A(0.10 * (1 - 0.3989 / 12))
    assert r["stake"] == A(25.0)
    half = bridge.best_for(view(0.55, book(2.0, point=-3.5, market="spreads"), point=-3.5), settings(), NOW, START, "nba")
    assert (half["push_probability"], half["ev"]) == (0.0, A(0.10))


# ---- the order a fixed budget buys ---------------------------------------------------------------------------------------
def kalshi(depth, **kw):
    return VenuePrice("kalshi", 1.0 / depth[0][0], depth[0][0], depth=[list(a) for a in depth], **kw)


def test_a_budget_buys_the_most_contracts_whose_cost_and_fee_fit():
    # 50.00 to spend. 111 contracts: 20.00 + 22.50 + 11 x 0.50 = 48.00, fee 0.07 x 111 x 0.4324 x 0.5676 = 1.907 up to 1.91: 49.91.
    # 112 contracts: 48.50 + 1.93 = 50.43, over the budget.
    q = bridge.quote_at_size(kalshi([(0.40, 50.0), (0.45, 50.0), (0.50, 100.0)]), 50.0, settings(), 0.55)
    assert (q["quantity"], q["fee"], q["total_debit"], q["fits_budget"], q["partial"]) == (111.0, A(1.91), A(49.91), True, False)
    assert q["avg_price"] == A(48 / 111, abs=1e-4)
    assert q["cost_per_share"] == A(49.91 / 111, abs=1e-6)
    assert q["ev"] == A(0.55 * 111 / 49.91 - 1, abs=1e-6)              # +22.32%
    assert q["edge"] == A(0.55 - 49.91 / 111, abs=1e-6)
    assert q["levels"] == [[0.40, 50.0], [0.45, 50.0], [0.50, 11.0]]


def test_a_budget_larger_than_the_book_reports_the_shortfall():
    q = bridge.quote_at_size(kalshi([(0.40, 50.0)]), 50.0, settings(), 0.55)
    assert (q["quantity"], q["total_debit"], q["partial"], q["available"]) == (50.0, A(20.84), True, 50.0)    # 20.00 + 0.84


def test_a_budget_that_cannot_cover_one_share_and_its_fee_buys_nothing():
    q = bridge.quote_at_size(kalshi([(0.40, 50.0)]), 0.40, settings(), 0.55)        # one share is 40c + 2c
    assert (q["quantity"], q["total_debit"], q["ev"], q["min_qty_ok"]) == (0.0, 0.0, None, False)


def test_a_budget_quote_with_an_unknown_fee_buys_nothing():
    v = VenuePrice("polymarket", 2.0, 0.50, depth=[[0.50, 100.0]])
    q = bridge.quote_at_size(v, 50.0, settings(), 0.55)
    assert (q["quantity"], q["fee_known"], q["note"]) == (0.0, False, "fee unknown")


def test_a_budget_quote_checks_the_venue_minimum():
    v = VenuePrice("polymarket", 2.0, 0.50, depth=[[0.50, 100.0]], fee_rate=0.02)
    q = bridge.quote_at_size(v, 2.0, settings(), 0.55)     # 4 shares are 2.00 + 0.02, so 3: 1.50 + 0.015 = 1.515, shown to the cent
    assert (q["quantity"], q["fee"], q["total_debit"], q["min_qty_ok"]) == (3.0, A(0.015), A(1.515, abs=0.0051), False)   # minimum 5


def test_a_budget_quote_carries_the_tie():
    # 52.00 buys 100 at 50c (fee 1.75, total 51.75); 101 would be 50.50 + 1.77. Cost 0.5175 a share, a 10% tie the share loses on.
    q = bridge.quote_at_size(kalshi(DEEP, tie_rule="loss"), 52.0, settings(), 0.55, p_tie=0.10)
    assert (q["quantity"], q["total_debit"]) == (100.0, A(51.75))
    assert q["ev"] == A((0.495 - 0.5175) / 0.5175, abs=1e-6)           # -4.35%


def test_a_sportsbook_budget_is_the_stake():
    q = bridge.quote_at_size(VenuePrice("draftkings", 2.0), 25.0, settings(), 0.55, p_push=0.10)
    assert (q["quantity"], q["total_debit"], q["fee"], q["ev"], q["edge"]) == (25.0, 25.0, 0.0, A(0.09), A(0.05))
