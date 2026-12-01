"""Phase 4 judge: Yes/No props, scorer markets and ladders, and the canonical proposition that lets a sportsbook line
and a Kalshi rung be recognised as the same bet (or told apart, with the reason)."""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data import players as pl
from iridium.data.store import Store
from iridium.engine import proppipe as pp
from iridium.markets import propositions as pr
from iridium.markets.contracts import equivalent
from iridium.models import Event, parse_iso

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


SYN, SYN_META = load("synthetic_nfl_event_props.json"), load("synthetic_nfl_event_props.meta.json")
CAPTURED = parse_iso(SYN_META["captured_ts"])
COMMENCE = parse_iso(SYN["commence_time"])


@pytest.fixture
def world(tmp_path):
    s = Settings(db_path=tmp_path / "y.sqlite", odds_api_key="test-key-not-real", devig_method="multiplicative", license_mode="personal")
    store = Store(s.db_path)
    ev = Event(SYN["id"], "nfl", "americanfootball_nfl", SYN["home_team"], SYN["away_team"], COMMENCE, "live")
    store.upsert_event(ev)
    out = pp.ingest(store, s, ev, SYN, CAPTURED, "syn")
    return s, store, ev, out


def rows(store, where="1=1", args=()):
    return [dict(r) for r in store.query(f"SELECT * FROM prop_quotes WHERE {where} ORDER BY id", args)]   # noqa: S608  test-only constant


def test_every_yes_no_row_parses_and_nothing_is_dropped(world):
    _s, store, _ev, out = world
    n = sum(len(m["outcomes"]) for b in SYN["bookmakers"] for m in b["markets"])
    assert out["dropped"] == {} and out["rows"] == n == 70 and out["unbound"] == []
    yes_no = sum(1 for b in SYN["bookmakers"] for m in b["markets"] for o in m["outcomes"] if o["name"] in ("Yes", "No"))
    assert len(rows(store, "outcome IN ('yes','no')")) == yes_no == 40
    assert {r["stat"] for r in rows(store, "market_key='player_anytime_td'")} == {"TD"} and {r["stat"] for r in rows(store, "market_key='player_1st_td'")} == {"FIRST_TD"}


def test_a_yes_only_row_survives_and_says_the_no_side_is_not_offered(world):
    s, store, ev, _out = world
    dk = rows(store, "book='draftkings' AND market_key='player_anytime_td'")
    assert len(dk) == 5 and all(r["outcome"] == "yes" and "no_side_not_offered" in r["flags"] for r in dk)
    novig = rows(store, "book='novig' AND market_key='player_anytime_td'")
    assert len(novig) == 4 and not any("no_side_not_offered" in (r["flags"] or "") for r in novig)
    view = pp.yesno_markets(store, ev.id)
    pp.annotate_yesno(view, CAPTURED, s, 180.0)
    okafor = next(r for r in view["player_anytime_td"] if r["player"] == "Jamal Okafor")
    k = next(b for b in okafor["books"] if b["book"] == "kalshi")
    assert k["yes"] and k["no"] is None and k["no_note"] == f"No side not offered at Kalshi (as of {k['yes']['source_ts']})"
    ruiz_k = next(b for b in next(r for r in view["player_anytime_td"] if r["player"] == "Devon Ruiz")["books"] if b["book"] == "kalshi")
    assert ruiz_k["yes"] and ruiz_k["no"] and ruiz_k["no_note"] is None


def test_no_touchdown_is_not_a_player_and_a_duplicate_leg_is_flagged(world):
    _s, store, _ev, _out = world
    nt = rows(store, "participant='No Touchdown'")
    assert nt and all(r["entity"] == "no_scorer" and r["player_id"] is None for r in nt)
    assert store.query("SELECT COUNT(*) FROM players WHERE name_norm LIKE '%touchdown%'")[0][0] == 0
    dup = rows(store, "book='betrivers' AND participant='No Touchdown'")
    assert len(dup) == 2 and all("duplicate_leg" in r["flags"] for r in dup)                   # both legs kept, both flagged, neither merged
    assert not any("duplicate_leg" in (r["flags"] or "") for r in rows(store, "book='draftkings'"))


def test_exchange_depth_is_not_a_data_error_and_real_yes_no_rows_all_land(tmp_path):
    d = load("recorded_nfl_event_props.json")
    s = Settings(db_path=tmp_path / "r.sqlite", odds_api_key="k", license_mode="personal")
    store = Store(s.db_path)
    ev = Event(d["id"], "nfl", "americanfootball_nfl", d["home_team"], d["away_team"], parse_iso(d["commence_time"]), "live")
    store.upsert_event(ev)
    out = pp.ingest(store, s, ev, d, parse_iso(load("recorded_nfl_event_props.meta.json")["captured_ts"]), "rec")
    n = sum(len(m["outcomes"]) for b in d["bookmakers"] for m in b["markets"])
    assert out["rows"] + sum(out["dropped"].values()) == n and set(out["dropped"]) <= {"price_not_above_1"} and out["unbound"] == []
    px = rows(store, "book='prophetx' AND market_key='player_anytime_td' AND participant='Trey McBride' AND outcome='yes'")
    assert [r["decimal"] for r in px] == [4.3, 4.25, 4.2] and [(r["flags"] or "") for r in px][0].count("depth_level") == 0 and all("depth_level" in r["flags"] for r in px[1:])
    assert not any("duplicate_leg" in (r["flags"] or "") for r in rows(store, "book='prophetx'"))
    teams = {r["participant"] for r in rows(store, "entity='team'")}
    assert teams == {"Arizona Cardinals D/ST", "Kansas City Chiefs D/ST", "Arizona Cardinals Defense", "Kansas City Chiefs Defense"}
    bound = store.query("SELECT COUNT(DISTINCT participant) FROM prop_quotes WHERE entity='player' AND player_id IS NOT NULL")[0][0]
    total = store.query("SELECT COUNT(DISTINCT participant) FROM prop_quotes WHERE entity='player'")[0][0]
    assert bound == total == 30 and pl.Crosswalk(store).unmatched() == []                       # the Phase 1 judge again, on every market's names


def test_all_five_ladder_points_are_kept(world):
    s, store, ev, _out = world
    ladder = rows(store, "book='draftkings' AND market_key='player_pass_yds_alternate'")
    assert sorted(r["point"] for r in ladder) == [199.5, 224.5, 249.5, 274.5, 299.5] and {r["stat"] for r in ladder} == {"PASS_YDS"}
    hale = next(r for r in pp.research_markets(store, ev.id)["player_pass_yds"] if r["player"] == "Marcus Hale")
    lines = {q["line"] for h in [hale] + hale["alts"] for q in h["over"] if q["book"] == "draftkings"}
    assert lines == {199.5, 224.5, 249.5, 274.5, 299.5}


def test_over_1_5_touchdowns_and_the_kalshi_2_plus_rung_are_the_same_proposition(world):
    _s, store, ev, _out = world
    over = next(r for r in rows(store, "market_key='player_tds_over' AND point=1.5"))
    pid = over["player_id"]
    assert over["prop_key"] == f"prop|{ev.id}|{pid}|TD|full_game|>=|2"
    anytime = next(r for r in rows(store, "market_key='player_anytime_td' AND participant='Devon Ruiz' AND outcome='yes'"))
    assert anytime["prop_key"] == f"prop|{ev.id}|{pid}|TD|full_game|>=|1"                       # anytime TD Yes is "at least one touchdown"
    k = load("synthetic_kalshi_kxnfltd.json")
    parsed = [pr.kalshi_market(m) for m in k["markets"]]
    two_plus = next(p for p in parsed if p["ticker"].endswith("-2") and not p["protected"])
    prop = pr.Proposition(ev.id, pid, two_plus["stat"], "full_game", two_plus["op"], two_plus["k"])
    assert two_plus["participant"] == "Devon Ruiz" and prop.key == over["prop_key"]
    assert pr.from_quote(ev.id, pid, "TD", "full_game", "under", 1.5).key.endswith("|<=|1")     # Under 1.5 is "at most 1", not the complement rung
    assert pr.from_text("above", 1.5) == (">=", 2) and pr.from_text("at least", 2) == (">=", 2) and pr.from_text("above", 2) == (">=", 3)


def test_an_integer_line_has_a_push_state_and_is_not_equivalent_to_any_rung(world):
    _s, _store, ev, _out = world
    book = pr.from_quote(ev.id, "nfl:x", "TD", "full_game", "over", 2.0)
    rung = pr.Proposition(ev.id, "nfl:x", "TD", "full_game", ">=", 2)
    assert book.push_at == 2 and book.key != rung.key and book.key.endswith("|over_push|2")
    same, diffs = pr.compare(book, rung)
    assert same is False and diffs == ["push state differs (a result of exactly 2 is a push at the sportsbook and decides the other contract)"]
    a, b = pr.contract("sportsbook", book, ev), pr.contract("kalshi", rung, ev)
    ok, why = equivalent(a, b)
    assert ok is False and any("push state differs" in d for d in why)
    ok2, why2 = equivalent(pr.contract("sportsbook", pr.from_quote(ev.id, "nfl:x", "TD", "full_game", "over", 1.5), ev), b)
    assert ok2 is True and why2 == []
    assert pr.compare(pr.Proposition(ev.id, "nfl:x", "RUSH_YDS", "full_game", "scalar", 0), rung) == (False, ["a scalar contract pays in proportion to the result; it is never the same as an over/under"])


def test_first_touchdown_fair_prices_are_devigged_across_the_field_and_sum_to_one(world):
    s, store, ev, _out = world
    view = pp.yesno_markets(store, ev.id)
    pp.annotate_yesno(view, CAPTURED, s, 180.0)
    field = pp.field_fair(rows(store, "book='draftkings' AND market_key='player_1st_td'"), s.devig_method)
    assert len(field) == 8 and sum(field.values()) == pytest.approx(1.0, abs=1e-9) and "No Touchdown" in field
    raw = {o["description"]: 1 / o["price"] for b in SYN["bookmakers"] if b["key"] == "draftkings" for m in b["markets"] if m["key"] == "player_1st_td" for o in m["outcomes"]}
    assert field["Devon Ruiz"] == pytest.approx(raw["Devon Ruiz"] / sum(raw.values()), abs=1e-9)
    ruiz = next(r for r in view["player_1st_td"] if r["player"] == "Devon Ruiz")
    assert ruiz["fair"]["yes"] == pytest.approx(field["Devon Ruiz"], abs=1e-9) and "across the field" in ruiz["fair"]["source"] and "DraftKings" in ruiz["fair"]["source"]
    assert pp.field_fair(rows(store, "book='betrivers' AND market_key='player_1st_td'"), s.devig_method) == {}      # the book with the duplicated leg is not used
    # anytime touchdown is NOT mutually exclusive: a Yes-only price gets no fair price; a two-sided exchange pair does
    any_td = {r["player"]: r for r in view["player_anytime_td"]}
    assert any_td["Marcus Hale"].get("fair") is None and any_td["Marcus Hale"]["fair_note"] == "One-sided market: no fair price"
    want = (1 / 1.92) / (1 / 1.92 + 1 / 2.04)
    assert any_td["Devon Ruiz"]["fair"]["yes"] == pytest.approx(want, abs=1e-9) and any_td["Devon Ruiz"]["fair"]["source"] == "exchange (Novig), vig removed"


def test_venue_rows_show_both_sides_with_the_fee_and_never_set_the_best_price(world):
    s, store, ev, _out = world
    view = pp.yesno_markets(store, ev.id)
    pp.annotate_yesno(view, CAPTURED, s, 180.0)
    ruiz = next(r for r in view["player_anytime_td"] if r["player"] == "Devon Ruiz")
    k = next(b for b in ruiz["books"] if b["book"] == "kalshi")
    p = 1 / 1.89
    assert k["yes"]["price"] == pytest.approx(p, abs=1e-9) and k["yes"]["fee"] == pytest.approx(0.0175, abs=1e-9)          # 7% x P x (1-P) x 100 contracts, rounded up to the cent, per contract
    assert k["yes"]["price_after_fee"] == pytest.approx(p + 0.0175, abs=1e-9) and k["yes"]["fee_known"] is True and k["yes"]["verification"] == "indicative"
    assert k["yes"]["freshness"]["status"] == "unverified" and ruiz["best_yes"]["book"] != "kalshi" and ruiz["prop_key"].endswith("|TD|full_game|>=|1")
    poly = Settings(db_path=s.db_path, odds_api_key="k", license_mode="personal")
    assert pp.venue_fee("polymarket", 0.5, poly) == (None, False) and pp.venue_fee("kalshi", 0.5, poly) == (0.0175, True) and pp.venue_fee("draftkings", 0.5, poly) == (0.0, True)


def test_the_d_st_entity_in_the_kalshi_touchdown_series_is_excluded_and_protected_is_its_own_contract():
    k = load("synthetic_kalshi_kxnfltd.json")
    parsed = [pr.kalshi_market(m) for m in k["markets"]]
    assert [(p["participant"], p["entity"], p["k"], p["protected"]) for p in parsed] == [("Devon Ruiz", "player", 1, False), ("Devon Ruiz", "player", 2, False),
                                                                                         ("Kansas City D/ST", "team", 1, False), ("Devon Ruiz", "player", 1, True)]
    players = [p for p in parsed if p["entity"] == "player"]
    assert len(players) == 3 and all(p["stat"] == "TD" and p["op"] == ">=" for p in players)
    std, prot = players[0], players[2]
    assert std["k"] == prot["k"] and std["series"] == "KXNFLTD" and prot["series"] == "KXNFLTDPROT" and std["ticker"] != prot["ticker"]
