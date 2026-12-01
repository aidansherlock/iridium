"""Phase 2 judge: no prop fetch can burn credits. One planner decides every prop call, manual or automated.

The Http stand-in charges the way The Odds API does (unique markets returned x regions, reported in x-requests-last /
x-requests-used / x-requests-remaining) and serves the recorded-shape fixture. Nothing reaches the network.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data.odds_api import OddsAPI
from iridium.data.store import Store
from iridium.engine import propcredits as pc
from iridium.models import Event

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
PAYLOAD = json.loads((FIX / "synthetic_nfl_event_props.json").read_text(encoding="utf-8"))
META = json.loads((FIX / "synthetic_nfl_event_props.meta.json").read_text(encoding="utf-8"))


class ChargingHttp:
    """Charges like the provider and remembers every call."""

    def __init__(self, remaining=1000, used=0, payload=PAYLOAD):
        self.remaining, self.used, self.payload, self.calls, self.last_headers = remaining, used, payload, [], {}

    def get_json(self, url, params=None, cache_key=None, max_age=None, headers=None):
        m = re.search(r"/events/([^/]+)/odds", url)
        asked, regions = params["markets"].split(","), params["regions"].split(",")
        books = [dict(b, markets=[x for x in b["markets"] if x["key"] in asked]) for b in self.payload["bookmakers"]]
        returned = {x["key"] for b in books for x in b["markets"]}
        cost = len(returned) * len(regions)
        self.remaining, self.used = self.remaining - cost, self.used + cost
        self.last_headers = {"x-requests-remaining": str(self.remaining), "x-requests-used": str(self.used), "x-requests-last": str(cost)}
        self.calls.append({"event": m.group(1), "markets": asked, "regions": regions, "cost": cost})
        return dict(self.payload, id=m.group(1), bookmakers=[b for b in books if b["markets"]])


class NoNetwork:
    def __getattr__(self, name):
        raise AssertionError(f"demo mode touched the network ({name})")


def full_payload(sport="nfl"):
    """The fixture plus one book quoting every market in the sweep list, so a call bills exactly what was asked for."""
    have = {m["key"] for b in PAYLOAD["bookmakers"] for m in b["markets"]}
    extra = [{"key": k, "last_update": "2026-11-22T11:59:00Z", "outcomes": [{"name": "Over", "description": "Marcus Hale", "price": 1.9, "point": 0.5}]} for k in pc.sweep_markets(Settings(), sport) if k not in have]
    return dict(PAYLOAD, bookmakers=PAYLOAD["bookmakers"] + [{"key": "fanatics", "title": "Fanatics", "markets": extra}])


def slate(n=16, sport="nfl", league="americanfootball_nfl"):
    # deliberately out of order, so "nearest first" is the planner's doing
    return [Event(f"g{i:02d}", sport, league, f"Home {i}", f"Away {i}", NOW + timedelta(hours=1 + ((i * 7) % n)), "live") for i in range(n)]


def setup(tmp_path, **kw):
    s = Settings(db_path=tmp_path / "c.sqlite", odds_api_key="test-key-not-real", **kw)
    return s, Store(s.db_path)


def test_a_16_game_slate_with_a_300_credit_budget_never_spends_more_and_takes_the_nearest_games_first(tmp_path):
    s, store = setup(tmp_path, prop_daily_credits=300, credits_reserve=50)
    http = ChargingHttp(remaining=5000, payload=full_payload())
    events = slate()
    out = pc.sweep(store, s, events, OddsAPI(s.odds_api_key, http=http), now=NOW, fetch_only=True)
    per_event = len(pc.sweep_markets(s, "nfl")) * len(pc.regions(s))
    assert per_event == 20 and out["plan"]["estimate"] <= 300
    spent = sum(c["cost"] for c in http.calls)
    assert spent <= 300 and spent == out["actual"] == pc.spent_today(store, NOW)
    by_start = [e.id for e in sorted(events, key=lambda e: e.commence)]
    assert [c["event"] for c in http.calls] == by_start[:len(http.calls)] and len(http.calls) == 15          # 15 x 20 = 300; the 16th does not fit
    assert out["plan"]["skipped"] and out["plan"]["skipped"][0]["reason"] == "daily prop budget"
    again = pc.sweep(store, s, events, OddsAPI(s.odds_api_key, http=http), now=NOW + timedelta(minutes=5), fetch_only=True)      # the budget is per day, not per sweep
    assert again["actual"] == 0 and len(http.calls) == 15 and pc.spent_today(store, NOW) <= 300


def test_venue_markets_come_first_when_only_part_of_a_game_fits(tmp_path):
    s, store = setup(tmp_path, prop_daily_credits=8)
    plan = pc.plan(s, store, slate(1), now=NOW)
    got = plan["calls"][0]["markets"]
    assert plan["estimate"] == 8 and len(got) == 4 and all(m in pc.VENUE_COUNTERPART for m in got)
    assert "player_fantasy_points" not in pc.sweep_markets(Settings(), "nba") and "player_fantasy_points" in pc.sweep_markets(Settings(), "nba", ["player_points", "player_fantasy_points"], include_dfs=True)
    assert pc.sweep_markets(Settings(), "nba", ["player_points", "player_fantasy_points"]) == ["player_points"]      # DFS-only keys are left out unless asked for


def test_the_estimate_equals_the_actual_on_the_fixture_replay(tmp_path):
    s, store = setup(tmp_path, prop_daily_credits=100)
    asked = META["request"]["params"]["markets"].split(",")
    http = ChargingHttp(remaining=int(META["headers"]["x-requests-remaining"]) + int(META["headers"]["x-requests-last"]), used=int(META["headers"]["x-requests-used"]) - int(META["headers"]["x-requests-last"]))
    ev = Event("synthetic-nfl-0001", "nfl", "americanfootball_nfl", "Kansas City Chiefs", "Buffalo Bills", NOW + timedelta(hours=6), "live")
    out = pc.sweep(store, s, [ev], OddsAPI(s.odds_api_key, http=http), markets={"nfl": asked}, now=NOW, fetch_only=True)
    assert out["plan"]["estimate"] == out["actual"] == int(META["headers"]["x-requests-last"]) == 14
    assert http.last_headers == META["headers"]                                              # the replay ends on the recorded headers
    row = pc.log(store)[-1]
    assert (row["estimated"], row["actual"], row["automated"], row["event_id"]) == (14, 14, True, "synthetic-nfl-0001")
    assert store.meta_get("odds_api_remaining") == META["headers"]["x-requests-remaining"]


def test_the_reserve_blocks_automation_and_is_never_overridden_automatically(tmp_path):
    s, store = setup(tmp_path, prop_daily_credits=500, credits_reserve=50)
    store.meta_set("odds_api_remaining", "60")
    http = ChargingHttp(remaining=60)
    out = pc.sweep(store, s, slate(3), OddsAPI(s.odds_api_key, http=http), now=NOW, fetch_only=True)
    assert http.calls == [] and out["actual"] == 0 and out["plan"]["allowed"] is False and "reserve" in out["plan"]["reason"]
    assert pc.plan(s, store, slate(3), now=NOW, automated=True, force=True)["allowed"] is False            # force is a person's choice; automation cannot use it
    manual = pc.plan(s, store, slate(1), now=NOW, automated=False)
    assert manual["allowed"] is False and manual["estimate"] == 20 and manual["after"] == 40                    # a click is refused too, with the estimate shown first ...
    assert pc.plan(s, store, slate(1), now=NOW, automated=False, force=True)["allowed"] is True                 # ... and only the person can go below the reserve


def test_automated_sweeps_are_off_by_default_and_a_manual_click_still_works(tmp_path):
    s, store = setup(tmp_path)
    assert s.prop_daily_credits == 0 and s.prop_regions == "us,us_ex"
    http = ChargingHttp()
    out = pc.sweep(store, s, slate(4), OddsAPI(s.odds_api_key, http=http), now=NOW, fetch_only=True)
    assert http.calls == [] and out["plan"]["allowed"] is False and "PROP_DAILY_CREDITS" in out["plan"]["reason"]
    manual = pc.plan(s, store, slate(1), now=NOW, automated=False)
    assert manual["allowed"] is True and manual["estimate"] == 20 and manual["calls"][0]["cost"] == 20


def test_keys_no_book_offers_for_the_event_are_not_paid_for(tmp_path):
    s, store = setup(tmp_path, prop_daily_credits=100)
    listing = json.loads((FIX / "recorded_nfl_event_markets.json").read_text(encoding="utf-8"))
    offered = pc.offered_keys(listing)
    assert "player_anytime_td" in offered and "player_pass_yds" in offered and len(offered) > 50
    ev = Event(listing["id"], "nfl", "americanfootball_nfl", listing["home_team"], listing["away_team"], NOW + timedelta(hours=3), "live")
    plan = pc.plan(s, store, [ev], markets={"nfl": ["player_anytime_td", "player_pass_yds", "player_made_up_market"]}, now=NOW, available={ev.id: offered})
    assert plan["calls"][0]["markets"] == ["player_anytime_td", "player_pass_yds"] and plan["estimate"] == 4
    assert plan["dropped"] == [{"event_id": ev.id, "market": "player_made_up_market", "reason": "no book offers it for this game"}]


def test_demo_mode_makes_zero_http_calls(tmp_path):
    s = Settings(db_path=tmp_path / "d.sqlite", odds_api_key="", prop_daily_credits=300)
    store = Store(s.db_path)
    demo = [Event(f"demo-{i}", "nfl", "americanfootball_nfl", f"H{i}", f"A{i}", NOW + timedelta(hours=2 + i), "demo") for i in range(3)]
    out = pc.sweep(store, s, demo, OddsAPI("", http=NoNetwork()), now=NOW, fetch_only=True)
    assert out["actual"] == 0 and out["plan"]["estimate"] == 0 and out["plan"]["calls"] == [] and pc.spent_today(store, NOW) == 0
    with pytest.raises(AssertionError):
        NoNetwork().get_json("x")


def test_a_click_on_one_game_is_planned_first_and_refused_below_the_reserve_unless_forced(tmp_path, monkeypatch):
    import urllib.request
    from iridium.dashboard.server import create_app
    from iridium.models import utcnow
    sent = []

    class Resp:
        status, headers = 200, {"Content-Type": "application/json", "x-requests-remaining": "51", "x-requests-used": "449", "x-requests-last": "4"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(PAYLOAD).encode()

    def fake_urlopen(req, timeout=0, context=None):
        sent.append(req.full_url)
        return Resp()
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    app = create_app(Settings(db_path=tmp_path / "click.sqlite", odds_api_key="test-key-not-real", credits_reserve=50))
    app.store.upsert_event(Event("e1", "nfl", "americanfootball_nfl", "Kansas City Chiefs", "Buffalo Bills", utcnow() + timedelta(hours=2), "live"))
    app.store.meta_set("odds_api_remaining", "55")
    c = app.client()
    assert c.get("/api/props/e1").json()["cost_estimate"] == 10                              # 5 default NFL markets x 2 regions, shown before any fetch
    refused = c.post("/api/props/e1")
    assert refused.status_code == 409 and refused.json()["estimate"] == 10 and "reserve" in refused.json()["detail"] and sent == []
    ok = c.post("/api/props/e1?force=1")
    odds = [u for u in sent if "api.the-odds-api.com" in u]
    assert ok.status_code == 200 and len(odds) == 1 and "regions=us%2Cus_ex" in odds[0]
    assert all("github.com/nflverse/" in u for u in sent if u not in odds)                    # the only other request: the licensed NFL player table, for player IDs
    assert ok.json()["credits"] == {"estimated": 10, "actual": 4} and ok.json()["credits_remaining"] == 51
    b = c.get("/api/prop-credits").json()
    assert b["spent_today"] == 4 and (b["last"]["estimated"], b["last"]["actual"], b["last"]["automated"]) == (10, 4, False) and b["automated"] is False
    assert c.get("/api/status").json()["props"]["click_cost"]["nfl"] == 10
