"""Phase 5 judge: the market-type registry (what settles each market family at each venue, and how), cross-venue
comparison by rule, the Protected check, and the commercial-mode guarantee that no venue API is ever contacted."""
import json
import re
import urllib.request
from datetime import timedelta
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data.store import Store
from iridium.markets import propositions as pr
from iridium.markets import registry as reg
from iridium.models import Event, parse_iso, utcnow

FIX = Path(__file__).parent / "fixtures"
# every series section 3c of the build brief marks as seen in Kalshi's listing or named in a contract (not "inferred" / "verify live")
CONFIRMED_3C = ["KXNFLTD", "KXNFLTDPROT", "KXNFLFIRSTTDTEAM", "KXNFLTOTALTD", "KXNFLPASSATT", "KXNFLPASSCOMP", "KXNFLRSHYDS", "KXNFLRSHATT", "KXNFLRECYDSPRECISE", "KXNFLREC",
                "KXNFLESCALATORRSHYDS", "KXNFLRSHYDSH2H", "KXNFLSACK", "KXNFLTKL", "KXNFLINT", "KXNFLGAMESACK", "KXNFL1Q", "KXNFL1H", "KXNFLOT",
                "KXNBAESCALATORPTS", "KXNBAPRA", "KXNBAFTM", "KXNBABENCHPTS", "KXNBAFIRSTBASKET", "KXNBA3DPROT", "KXWNBAGAME", "KXWNBAPTS",
                "KXNHLGAME", "KXNHLSPREAD", "KXNHLTOTAL", "KXNHLTEAMTOTAL", "KXNHL1P", "KXNHL2P", "KXNHL3P", "KXNHL1PTOTAL", "KXNHLFIRSTGOAL", "KXNHLGOAL", "KXNHLAST", "KXNHLPTS", "KXNHLSAVE",
                "KXMLBHIT", "KXMLBTB", "KXMLBSPREAD", "KXMLBF7", "KXUCLGAME"]
INFERRED_3C = ["KXNFLFIRSTTD", "KXNFLPASSYDS", "KXNFLPASSTDS", "KXNFLPASSINT", "KXNFLRECYDS", "KXNFLGAME", "KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT", "KXNBASTL", "KXNBABLK",
               "KXNBAGAME", "KXNBASPREAD", "KXNBATOTAL", "KXMLBHR", "KXMLBKS", "KXMLBGAME", "KXMLBTOTAL"]


def test_every_entry_has_every_field_filled_or_the_literal_unknown():
    assert len(reg.ENTRIES) > 60
    for e in reg.ENTRIES:
        assert set(e) == set(reg.FIELDS), (e["family"], set(reg.FIELDS) ^ set(e))
        for f in reg.FIELDS:
            v = e[f]
            assert v is not None and v != "", (e["venue"], e["family"], f)
            if f in ("odds_api_keys", "kalshi_series"):
                assert isinstance(v, list)                                   # an empty list is a fact: no feed key / no series maps to this family
            elif f == "settlement_sources":
                assert isinstance(v, list) and v and all(isinstance(x, str) and x for x in v)
            elif f == "protected":
                assert isinstance(v, bool)
            else:
                assert isinstance(v, str) and v.strip()
        assert "legally" not in e["source_note"].lower() and ("read" in e["source_note"] or "not verified" in e["source_note"])


def test_every_confirmed_series_is_present_and_the_ones_that_do_not_exist_are_absent():
    for s in CONFIRMED_3C:
        assert reg.kalshi_series(s) and reg.kalshi_series(s)["status"] == reg.CONFIRMED, s
    for s in INFERRED_3C:
        assert reg.kalshi_series(s) and reg.kalshi_series(s)["status"] == reg.INFERRED, s
    assert reg.kalshi_series("KXNFLANYTD")["status"] == reg.ARCHIVED
    for s in ("KXNBAPR", "KXNBAPA", "KXNBARA", "KXNHLSOG", "KXNHLSHOTS", "KXNHLBLK"):
        assert reg.kalshi_series(s) is None and s in reg.DOES_NOT_EXIST
        assert all(s not in reg.series_for(sp, (reg.CONFIRMED, reg.INFERRED)) for sp in ("nba", "nhl"))
    assert "KXNFLTD" in reg.series_for("nfl", props_only=True) and "KXNFLGAME" not in reg.series_for("nfl") and "KXNFL1Q" not in reg.series_for("nfl", props_only=True)


def test_rules_that_were_read_are_filled_and_rules_that_were_not_stay_unknown():
    td = reg.rule_for("kalshi", "nfl", "TD", "player_anytime_td")
    assert td["family"] == "nfl_td" and td["contract_file"] == "FOOTBALLENTITYSTAT" and reg.rule_known(td)
    assert td["settlement_sources"] == ["governing league", "ESPN", "Fox Sports", "NFL.com", "NCAA.com", "official broadcaster"]
    assert "last pre-game fair price" in td["dnp_rule"] and "never void" in td["dnp_rule"] and "corrections" in td["stat_version_rule"] and "10:00 AM ET" in td["expiration_rule"]
    prot = reg.rule_for("kalshi", "nfl", "TD", "player_anytime_td", protected=True)
    assert prot["protected"] is True and prot["contract_file"] == "NFLENTITYSTATCOVERED" and "first half" in prot["early_exit_rule"] and prot["settlement_sources"] == ["ESPN", "NFL"]
    for sport, stat, key in (("nba", "PTS", "player_points"), ("nhl", "G", "player_goal_scorer_anytime"), ("mlb", "H", "batter_hits")):
        e = reg.rule_for("kalshi", sport, stat, key)
        assert e["dnp_rule"] == e["stat_version_rule"] == e["ot_counts"] == reg.UNKNOWN and not reg.rule_known(e), (sport, e["family"])     # never defaulted to the football rule
    assert reg.rule_for("kalshi", "nba", "PTS", "player_points")["settlement_sources"] == ["NBA", "ESPN"] and reg.rule_for("kalshi", "mlb", "H")["settlement_sources"] == ["mlb.com"]
    book = reg.rule_for("draftkings", "nfl", "TD", "player_anytime_td")
    assert book["venue"] == "sportsbook" and book["dnp_rule"] == reg.UNKNOWN and book["settlement_sources"] == ["book rules vary; not verified"] and not reg.rule_known(book)
    poly = reg.rule_for("polymarket", "nfl", "TD", "player_anytime_td")
    assert poly["polymarket_type"] == "anytime_touchdowns" and poly["dnp_rule"] == reg.UNKNOWN and "UMA Optimistic Oracle" in poly["expiration_rule"]
    assert reg.rule_for("polymarket_us", "nfl", "TD")["source_note"].startswith("the Polymarket US rulebook was NOT read")
    assert reg.rule_for("kalshi", "nfl", "RUSH_YDS", "player_rush_yds")["comparator"] == "threshold"                    # never the scalar "escalator" contract
    lines = reg.plain(prot)
    assert any(line.startswith("Protected (Covered):") for line in lines) and any("Pricing identity (inferred, not modelled)" in line for line in lines)


def test_a_kalshi_touchdown_row_against_a_sportsbook_anytime_row_lists_the_dnp_difference():
    prop = pr.Proposition("e1", "nfl:00-1", "TD", "full_game", ">=", 1)
    same, diffs = reg.comparable(prop, reg.rule_for("kalshi", "nfl", "TD", "player_anytime_td"), prop, reg.rule_for("fanduel", "nfl", "TD", "player_anytime_td"))
    assert same is False
    dnp = next(d for d in diffs if d.startswith("player does not play:"))
    assert "kalshi: at least one play" in dnp and "last pre-game fair price" in dnp and dnp.endswith("sportsbook: unknown (unverified)")
    assert any(d.startswith("stat version:") for d in diffs) and any(d.startswith("overtime:") for d in diffs)
    # two contracts under the same read rule ARE comparable; a different line never is
    k = reg.rule_for("kalshi", "nfl", "TD")
    assert reg.comparable(prop, k, prop, k) == (True, [])
    other = pr.Proposition("e1", "nfl:00-1", "TD", "full_game", ">=", 2)
    assert reg.comparable(prop, k, other, k) == (False, ["different line (1 vs 2)"])
    # Protected against standard: the same proposition, a different contract
    _same, why = reg.comparable(prop, k, prop, reg.rule_for("kalshi", "nfl", "TD", protected=True))
    assert _same is False and any(d.startswith("early exit:") and "Covered" in d for d in why)


def test_the_protected_at_or_above_standard_check_fires_on_a_violation():
    assert reg.protected_check(0.54, 0.52) is None and reg.protected_check(0.515, 0.52) is None          # equal within one tick is fine
    w = reg.protected_check(0.47, 0.52)
    assert w and "Protected Yes 0.47 is below the standard Yes 0.52" in w and "data-quality warning" in w
    assert reg.protected_check(None, 0.52) is None


def test_kalshi_prop_rows_are_stored_as_their_own_contracts_and_the_protected_warning_reaches_the_view(tmp_path):
    from iridium.engine import proppipe as pp
    k = json.loads((FIX / "synthetic_kalshi_kxnfltd.json").read_text(encoding="utf-8"))
    syn = json.loads((FIX / "synthetic_nfl_event_props.json").read_text(encoding="utf-8"))
    s = Settings(db_path=tmp_path / "k.sqlite", odds_api_key="k", license_mode="personal")
    store = Store(s.db_path)
    ev = Event(syn["id"], "nfl", "americanfootball_nfl", syn["home_team"], syn["away_team"], parse_iso(syn["commence_time"]), "live")
    store.upsert_event(ev)
    at = parse_iso(syn["commence_time"]) - timedelta(hours=3)
    pp.ingest(store, s, ev, syn, at, "syn")
    for m in k["markets"]:
        if m["ticker"].startswith("KXNFLTDPROT"):
            m["yes_ask_dollars"] = "0.4700"                                   # crafted violation: protected below the standard 1+ rung (0.52)
    out = pp.ingest_kalshi_props(store, s, ev, k["markets"], at, "syn")
    assert out == {"rows": 6, "skipped_team_entities": 1, "unbound": [], "unknown_series": 0}
    rows = [dict(r) for r in store.query("SELECT * FROM prop_quotes WHERE market_key LIKE 'kalshi:%' ORDER BY id")]
    assert {r["contract_id"] for r in rows} == {m["ticker"] for m in k["markets"] if "DST" not in m["ticker"]} and all(r["verification"] == "indicative" and r["book"] == "kalshi" for r in rows)
    book_key = store.query("SELECT prop_key FROM prop_quotes WHERE market_key='player_tds_over' AND point=1.5 LIMIT 1")[0][0]
    assert {r["prop_key"] for r in rows if r["contract_id"].endswith("-2")} == {book_key, book_key.replace("|>=|2", "|<=|1")}      # "2+" Yes = Over 1.5; its No = Under 1.5
    assert all(("protected" in (r["flags"] or "")) == r["contract_id"].startswith("KXNFLTDPROT") for r in rows)
    view = pp.yesno_markets(store, ev.id)
    pp.annotate_yesno(view, at, s, 180.0)
    ruiz = next(r for r in view["player_anytime_td"] if r["player"] == "Devon Ruiz")
    venues = {(b["book"], b.get("protected", False)) for b in ruiz["books"] if b["book"] == "kalshi"}
    assert venues == {("kalshi", False), ("kalshi", True)}                    # the standard and the Protected contract are two entries, never merged
    prot = next(b for b in ruiz["books"] if b.get("protected"))
    assert prot["rule_id"] == "kalshi:nfl_td_protected" and "Protected Yes 0.47 is below the standard Yes" in prot["warning"]
    std = next(b for b in ruiz["books"] if b["book"] == "kalshi" and not b.get("protected") and b.get("contract_id"))
    assert std["rule_id"] == "kalshi:nfl_td" and std["rule_known"] is True and any(d.startswith("player does not play:") for d in std["vs_sportsbook"])
    dk = next(b for b in ruiz["books"] if b["book"] == "draftkings")
    assert dk["rule_id"] == "sportsbook:any" and dk["rule_known"] is False


def test_commercial_mode_scan_and_prop_sweep_open_no_connection_to_kalshi_or_polymarket(tmp_path, monkeypatch):
    from iridium.engine import proppipe as pp
    from iridium.engine.scan import run_scan
    from iridium.tests.test_licence import FakeResponse, odds_payload
    syn = json.loads((FIX / "synthetic_nfl_event_props.json").read_text(encoding="utf-8"))
    hosts = []

    def fake_urlopen(req, timeout=0, context=None):
        parts = urllib.request.urlparse(req.full_url)
        hosts.append(parts.hostname)
        if parts.hostname == "api.the-odds-api.com":
            if "/events/" in parts.path:
                return FakeResponse(json.dumps(dict(syn, id=parts.path.split("/events/")[1].split("/")[0])).encode())
            m = re.search(r"/sports/([^/]+)/odds", parts.path)
            return FakeResponse(json.dumps(odds_payload(m.group(1)) if m else []).encode())
        return FakeResponse(b"[]")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    for mode in ("commercial", None):                                          # None = the setting is absent altogether
        s = Settings(db_path=tmp_path / f"{mode}.sqlite", odds_api_key="test-key-not-real", sports=["nfl", "nba"], prop_daily_credits=500)
        if mode is None:
            del s.license_mode
        else:
            s.license_mode = mode
        store = Store(s.db_path)
        hosts.clear()
        res = run_scan(s, store, mode="live", settle=False, enforce_reserve=False)
        out = pp.auto_sweep(store, s, now=utcnow())
        assert len(res.events) == 2 and out["ran"] is True and store.query("SELECT COUNT(*) FROM prop_quotes")[0][0] > 0
        assert "api.the-odds-api.com" in hosts and not [h for h in hosts if "kalshi" in h or "polymarket" in h], (mode, sorted(set(hosts)))
    personal = Settings(db_path=tmp_path / "personal.sqlite", odds_api_key="test-key-not-real", sports=["nfl"], license_mode="personal")
    hosts.clear()
    run_scan(personal, Store(personal.db_path), mode="live", settle=False, enforce_reserve=False)
    assert any("kalshi" in h for h in hosts) and any("polymarket" in h for h in hosts)      # the same code does reach them when the owner's mode allows it


def test_kalshi_props_are_located_through_the_bound_game_event_and_never_fetched_in_commercial_mode(tmp_path):
    from iridium.data.kalshi import Kalshi
    from iridium.engine import proppipe as pp
    k = json.loads((FIX / "synthetic_kalshi_kxnfltd.json").read_text(encoding="utf-8"))
    home, away, commence = k["_event"]["home"], k["_event"]["away"], parse_iso(k["_event"]["commence"])
    close = (commence + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    games = [{"ticker": f"KXNFLGAME-26NOV22BUFKC-{code}", "event_ticker": "KXNFLGAME-26NOV22BUFKC", "title": "Buffalo at Kansas City", "yes_sub_title": team, "close_time": close}
             for code, team in (("KC", home), ("BUF", away))]
    other_game = [dict(m, ticker=m["ticker"].replace("BUFKC", "DALPHI"), event_ticker=m["event_ticker"].replace("BUFKC", "DALPHI")) for m in k["markets"]]
    asked = []

    class Stub(Kalshi):
        def markets(self, series_ticker=None, status="open", limit=200, cursor=None):
            asked.append(series_ticker)
            return {"markets": games if series_ticker == "KXNFLGAME" else []}

        def prop_markets(self, sport, max_pages=3):
            return k["markets"] + other_game
    s = Settings(db_path=tmp_path / "f.sqlite", odds_api_key="k", license_mode="personal")
    store = Store(s.db_path)
    ev = Event("e-kc", "nfl", "americanfootball_nfl", home, away, commence, "live")
    store.upsert_event(ev)
    assert Kalshi.game_code("KXNFLTD-26NOV22BUFKC") == "26NOV22BUFKC"
    out = pp.fetch_kalshi_props(store, s, ev, commence - timedelta(hours=2), "k1", adapter=Stub(http=object()))
    assert out["ran"] is True and out["event_ticker"] == "KXNFLGAME-26NOV22BUFKC" and out["rows"] == 6 and out["skipped_team_entities"] == 1      # the other game's contracts are not taken
    assert "KXNFLGAME" in asked
    asked.clear()
    commercial = Settings(db_path=tmp_path / "f.sqlite", odds_api_key="k", license_mode="commercial")
    assert pp.fetch_kalshi_props(store, commercial, ev, commence, "k2", adapter=Stub(http=object())) == {"ran": False, "reason": "direct venue APIs are off in this licence mode"} and asked == []
