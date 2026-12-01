"""Direct-venue binding on recorded-shape fixtures: one game event that lists several markets must still bind.

Phase 0 of the props/Kalshi build wrote these against the unchanged code and they failed as predicted: sibling
markets of ONE venue event (a market per team; moneyline + spread + total; home / tie / away) all name both teams
and share a close time, so `bind()` saw several near candidates and answered "ambiguous": no quote at all.
Phase 5 binds the EVENT and treats each of its markets as its own contract; the xfail marks are gone.
The fixtures are synthetic (iridium/tests/fixtures/synthetic_*.json); no venue was called. http=object() makes any
network use fail, so an order-book read falls back to the list's indicative prices.
"""
import json
from pathlib import Path

from iridium.data.kalshi import Kalshi
from iridium.data.polymarket import Polymarket
from iridium.models import parse_iso

FIX = Path(__file__).parent / "fixtures"


def load(name):
    d = json.loads((FIX / name).read_text(encoding="utf-8"))
    e = d["_event"]
    return d["markets"], e["home"], e["away"], parse_iso(e["commence"])


def test_kalshi_sibling_markets_bind_to_one_event():
    markets, home, away, commence = load("synthetic_kalshi_game_event.json")
    quotes = Kalshi(http=object()).find_game(home, away, markets, commence=commence)
    by_ticker = {q.contract_id: q.outcome for q in quotes if q.outcome in (home, away)}
    assert by_ticker == {"KXMLBGAME-26SEP16NYYBOS-NYY": away, "KXMLBGAME-26SEP16NYYBOS-BOS": home}     # each team's YES, on its own ticker


def test_kalshi_soccer_three_way_binds_home_tie_away():
    markets, home, away, commence = load("synthetic_kalshi_soccer_3way.json")
    quotes = Kalshi(http=object()).find_game(home, away, markets, commence=commence)
    yes = {q.contract_id: q.outcome for q in quotes if q.outcome in (home, away, "Draw")}
    assert yes == {"KXEPLGAME-26NOV22ARSCHE-ARS": home, "KXEPLGAME-26NOV22ARSCHE-TIE": "Draw", "KXEPLGAME-26NOV22ARSCHE-CHE": away}


def test_polymarket_game_with_moneyline_spread_total_binds_the_moneyline():
    markets, home, away, commence = load("synthetic_polymarket_game.json")
    quotes = Polymarket(http=object()).find_game(home, away, markets, commence=commence)
    assert {q.outcome: q.contract_id for q in quotes if q.market == "h2h"} == {home: "tok-ml-kc", away: "tok-ml-buf"}
    assert all(q.point is None for q in quotes if q.market == "h2h")                                    # a spread or total price never lands on the moneyline
