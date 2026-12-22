"""IRI-69: merging testers' exports into distinct selections, the table the Ledger page reads.

Written before the code, from docs/LEDGER_EXPORT.md and sections 2-4 and 6 of the pre-registration. Do not loosen a
test to make a change pass; the dedupe and the close rules are what make the number survive a hostile reader."""
import csv
import json
import math
from datetime import datetime, timedelta, timezone

import pytest

from iridium import cli
from iridium.core.devig import power
from iridium.core.ev import kalshi_fee
from iridium.engine import ledger_merge as lm
from iridium.signals.ledger import point_value

START = datetime(2026, 12, 6, 18, 0, tzinfo=timezone.utc)
HOME, AWAY = "Kansas City Chiefs", "Buffalo Bills"


def iso(dt):
    return dt.isoformat() if dt else None


def snap(ts, prices, market="h2h"):
    """prices: {outcome: (decimal, point)}"""
    return [{"outcome": o, "decimal": d, "point": p, "captured_ts": iso(ts), "source_ts": iso(ts)} for o, (d, p) in prices.items()]


def row(install, order_id, side=HOME, market="h2h", point=None, open_at=START - timedelta(hours=5), venue="draftkings", raw=1.95,
        close_at=START - timedelta(minutes=5), close=None, event="ev1", sport="nfl", exported=START + timedelta(days=1), stake=10.0,
        contracts=None, fee_rate=0.0, fee=0.0, commence_at_open=START, commence_latest=START, eff=None, **kw):
    if close is None:
        close = {HOME: (1.80, None), AWAY: (2.10, None)} if market == "h2h" else ({HOME: (1.95, -3.0), AWAY: (1.95, 3.0)} if market == "spreads" else {"Over": (1.95, 45.5), "Under": (1.95, 45.5)})
    kind = "prediction" if venue in ("kalshi", "polymarket") else "sportsbook"
    r = {"schema_version": "prereg-1", "install_id": install, "app_version": "0.11.0", "build": "src-000000000000", "policy_version": "decision-policy/3",
         "entry_policy": "first_eligible/1", "order_id": order_id, "decision_id": order_id, "sport": sport, "league": "x", "event_id": event,
         "home": HOME, "away": AWAY, "commence_at_open": iso(commence_at_open), "commence_latest": iso(commence_latest), "market": market,
         "side": side, "point": point, "selection_key": f"{event}|{market}|{side}|{point}", "open_ts": iso(open_at), "quote_source_ts": iso(open_at),
         "quote_captured_ts": iso(open_at), "venue": venue, "venue_kind": kind, "open_price_raw": raw, "contracts": contracts, "fee_rate": fee_rate,
         "fee_multiplier": (1.0 if kind == "prediction" else None), "venue_fee": fee, "open_decimal_effective": eff if eff is not None else (raw if kind == "sportsbook" else None),
         "stake": stake, "fair_prob_at_open": 0.52, "fair_source": "pinnacle", "model_prob": 0.55, "ev": 0.02,
         "pin_open_prices": [], "pin_close_prices": (snap(close_at, close, market) if close_at else []), "pin_close_fetch_ts": iso(close_at),
         "pin_close_source_ts": iso(close_at), "result": None, "result_version": None, "settled_at": None, "home_score": None, "away_score": None,
         "exported_at": iso(exported)}
    r.update(kw)
    return r


def by_key(sel):
    return {s["key"]: s for s in sel}


def q_home(close=(1.80, 2.10)):
    return power([1 / close[0], 1 / close[1]])[0]


# ------------------------------------------------------------------ dedupe
def test_ten_testers_on_one_side_are_one_selection_and_the_earliest_order_represents_it():
    rows = [row(f"install-{i:02d}", 1, open_at=START - timedelta(hours=5 - i * 0.1), raw=1.95 - i * 0.01) for i in range(10)]
    sel, summary = lm.merge(rows)
    assert len(sel) == 1
    s = sel[0]
    assert s["key"] == f"ev1|h2h|{HOME}"
    assert s["rep_install_id"] == "install-00" and s["rep_order_id"] == 1 and s["open_price_raw"] == 1.95
    assert s["n_orders"] == 10 and s["n_installs"] == 10
    assert summary["distinct_selections"] == 1 and summary["orders"] == 10


def test_the_line_is_not_in_the_key_and_ties_break_on_install_then_order():
    t = START - timedelta(hours=3)
    rows = [row("b", 7, market="spreads", point=-3.5, open_at=t), row("a", 9, market="spreads", point=-3.0, open_at=t), row("a", 4, market="spreads", point=-3.0, open_at=t, event="ev1")]
    rows[2]["side"] = HOME
    sel, _ = lm.merge(rows)
    assert len(sel) == 1
    assert sel[0]["rep_install_id"] == "a" and sel[0]["rep_order_id"] == 4 and sel[0]["point"] == -3.0


def test_two_sides_and_two_markets_are_separate_keys():
    rows = [row("a", 1, side="Over", market="totals", point=45.5), row("b", 1, side="Under", market="totals", point=45.5),
            row("a", 2, side=HOME), row("a", 3, side=HOME, market="spreads", point=-3.0)]
    sel, _ = lm.merge(rows)
    assert set(by_key(sel)) == {"ev1|totals|Over", "ev1|totals|Under", f"ev1|h2h|{HOME}", f"ev1|spreads|{HOME}"}


def test_weekly_files_are_full_copies_so_the_latest_copy_of_each_order_wins():
    old = row("a", 1, exported=START + timedelta(days=1))
    new = row("a", 1, exported=START + timedelta(days=8), result="WIN", home_score=24, away_score=20)
    sel, summary = lm.merge([new, old])
    assert len(sel) == 1 and sel[0]["n_orders"] == 1 and sel[0]["result"] == "WIN"
    assert summary["orders"] == 1


# ------------------------------------------------------------------ the close
def test_close_is_pooled_across_installs_latest_fetch_before_start():
    a = row("a", 1, close_at=START - timedelta(minutes=90), close={HOME: (1.90, None), AWAY: (2.00, None)})   # A stopped scanning early
    b = row("b", 1, side=AWAY, close_at=START - timedelta(minutes=4), close={HOME: (1.70, None), AWAY: (2.25, None)})
    sel = by_key(lm.merge([a, b])[0])
    s = sel[f"ev1|h2h|{HOME}"]
    assert s["close_fetch_ts"] == iso(START - timedelta(minutes=4))         # B's later fetch grades A's selection too
    assert s["status"] == "graded"
    assert s["q_close"] == pytest.approx(q_home((1.70, 2.25)), abs=1e-9)


def test_a_close_fetched_after_the_start_is_never_used():
    r = row("a", 1, close_at=START + timedelta(minutes=1))
    s = lm.merge([r])[0][0]
    assert s["status"] == "ungraded" and s["reason"] == "no qualified close" and s["clv_points"] is None


def test_a_close_older_than_60_minutes_is_ungraded_but_counted_in_the_180_minute_sensitivity():
    s = lm.merge([row("a", 1, close_at=START - timedelta(minutes=61))])[0][0]
    assert s["status"] == "ungraded" and s["reason"] == "no qualified close"
    assert s["clv_points_180"] == pytest.approx(q_home() - 1 / 1.95, abs=1e-9)


def test_a_close_fetched_before_the_open_is_not_a_close_for_that_bet():
    s = lm.merge([row("a", 1, open_at=START - timedelta(minutes=20), close_at=START - timedelta(minutes=30))])[0][0]
    assert s["status"] == "ungraded" and s["reason"] == "close fetched before the open"


def test_a_market_missing_an_outcome_at_the_close_is_ungraded():
    s = lm.merge([row("a", 1, close={HOME: (1.80, None)})])[0][0]
    assert s["status"] == "ungraded" and s["reason"] == "market missing at the close"
    soccer = lm.merge([row("a", 1, sport="soccer", close={HOME: (2.2, None), AWAY: (3.1, None)})])[0][0]
    assert soccer["reason"] == "market missing at the close"                 # soccer moneylines need the Draw too


def test_a_game_moved_more_than_a_day_is_void_postponed():
    s = lm.merge([row("a", 1, commence_latest=START + timedelta(hours=25), close_at=START + timedelta(hours=24, minutes=50))])[0][0]
    assert s["status"] == "void" and s["reason"] == "postponed"


# ------------------------------------------------------------------ CLV arithmetic (pre-registration section 2)
def test_sportsbook_clv_is_power_devigged_close_minus_implied_price():
    s = lm.merge([row("a", 1, raw=1.95)])[0][0]
    assert s["d_eff"] == 1.95 and s["d_eff_source"] == "recomputed"
    assert s["line_adj"] == 0
    assert s["clv_points"] == pytest.approx(q_home() - 1 / 1.95, abs=1e-12)


def test_kalshi_fee_is_recomputed_from_raw_price_and_the_contract_count_from_stake():
    p, stake = 0.48, 9.9
    c = max(1, math.floor(stake / p))
    fee = kalshi_fee(p, c, 0.07, 1.0)
    r = row("a", 1, venue="kalshi", raw=p, stake=stake, contracts=19.0, fee_rate=0.07, fee=999.0, eff=1.5)   # wrong app fee and decimal: ignored
    s = lm.merge([r])[0][0]
    assert s["d_eff"] == pytest.approx(c / (c * p + fee), abs=1e-12)
    assert s["venue_fee_recomputed"] == fee
    assert s["clv_points"] == pytest.approx(q_home() - (c * p + fee) / c, abs=1e-12)


def test_a_row_without_raw_price_falls_back_to_the_apps_decimal_and_says_so():
    r = row("a", 1, venue="kalshi", raw=None, fee=None, fee_rate=None, eff=1.9)
    s = lm.merge([r])[0][0]
    assert s["d_eff"] == 1.9 and s["d_eff_source"] == "app_decimal"


def test_spreads_line_adjustment_when_the_close_moved():
    r = row("a", 1, market="spreads", point=-3.0, raw=1.91, close={HOME: (1.95, -4.0), AWAY: (1.95, 4.0)})
    s = lm.merge([r])[0][0]
    adj = point_value("nfl", "spreads", HOME, -3.0, -4.0)
    assert adj > 0                                                           # took -3, closed -4: we hold the better number
    assert s["line_adj"] == pytest.approx(adj)
    assert s["clv_points"] == pytest.approx(0.5 + adj - 1 / 1.91, abs=1e-9)


# ------------------------------------------------------------------ entry rules (section 4)
def test_entry_rules_mark_rows_excluded_with_a_reason_and_never_drop_them():
    rows = [row("a", 1, market="player_points", side="Over", point=24.5),
            row("a", 2, side=AWAY, open_at=START + timedelta(minutes=5)),
            row("me", 3, event="ev2"),
            row("a", 4, event="ev3", open_at=datetime(2026, 11, 20, tzinfo=timezone.utc), close_at=datetime(2026, 11, 20, 1, tzinfo=timezone.utc))]
    sel, summary = lm.merge(rows, since=datetime(2026, 11, 21, 12, tzinfo=timezone.utc), exclude_installs=["me"])
    reasons = {s["key"]: (s["status"], s["reason"]) for s in sel}
    assert reasons["ev1|player_points|Over"] == ("excluded", "market not in test")
    assert reasons[f"ev1|h2h|{AWAY}"] == ("excluded", "opened after the start")
    assert reasons[f"ev2|h2h|{HOME}"] == ("excluded", "excluded install")
    assert reasons[f"ev3|h2h|{HOME}"] == ("excluded", "opened before the pre-registration")
    assert summary["by_status"]["excluded"] == 4


def test_an_excluded_install_never_represents_a_key_a_tester_also_took():
    rows = [row("me", 1, open_at=START - timedelta(hours=6), raw=2.40), row("tester", 5, open_at=START - timedelta(hours=2), raw=1.90)]
    s = lm.merge(rows, exclude_installs=["me"])[0][0]
    assert s["status"] == "graded" and s["rep_install_id"] == "tester" and s["open_price_raw"] == 1.90
    assert s["n_orders"] == 2


def test_summary_counts_installs_and_last_export_per_install():
    rows = [row("a", 1, exported=START + timedelta(days=1)), row("a", 1, exported=START + timedelta(days=8)), row("b", 1, side=AWAY, exported=START + timedelta(days=2))]
    _sel, summary = lm.merge(rows)
    assert summary["installs"] == 2
    assert summary["last_export"] == {"a": iso(START + timedelta(days=8)), "b": iso(START + timedelta(days=2))}
    assert summary["close_coverage"] == 1.0


# ------------------------------------------------------------------ files and the command line
def test_cli_merges_files_into_the_ledger_table(tmp_path, monkeypatch):
    src = tmp_path / "in"
    src.mkdir()
    for name, rs in (("a.jsonl", [row("a", 1), row("a", 2, side=AWAY)]), ("b.jsonl", [row("b", 1)])):
        (src / name).write_text("\n".join(json.dumps(r) for r in rs) + "\n", encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main(["ledger-merge", str(src), "--out", str(out)]) == 0
    data = json.loads((out / "ledger_selections.json").read_text(encoding="utf-8"))
    assert len(data) == 2
    with open(out / "ledger_selections.csv", newline="", encoding="utf-8") as f:
        rd = list(csv.DictReader(f))
    assert list(rd[0].keys()) == list(lm.COLUMNS)
    assert len(rd) == 2
    summary = json.loads((out / "ledger_merge_summary.json").read_text(encoding="utf-8"))
    assert summary["distinct_selections"] == 2 and summary["orders"] == 3


def test_merge_rejects_rows_of_an_unknown_schema(tmp_path):
    bad = row("a", 1, schema_version="something-else")
    with pytest.raises(ValueError):
        lm.merge([bad])


# ------------------------------------------------------------------ a damaged export stops the merge, by name
@pytest.mark.parametrize("field, value", [("open_ts", None), ("open_ts", ""), ("open_ts", "yesterday"), ("exported_at", None), ("exported_at", "not a time")])
def test_a_row_without_a_readable_open_or_export_time_stops_the_merge_and_is_named(field, value):
    good, bad = row("install-a", 1), row("install-b", 7, **{field: value})
    with pytest.raises(ValueError) as e:
        lm.merge([good, bad])
    msg = str(e.value)
    assert "install-b" in msg and "order 7" in msg and field in msg and "install-a" not in msg


def test_a_damaged_older_copy_is_not_hidden_behind_a_newer_good_one():
    old, new = row("install-a", 1, exported=START, open_ts=None), row("install-a", 1, exported=START + timedelta(days=7))
    with pytest.raises(ValueError, match="install-a"):
        lm.merge([old, new])
    undated = row("install-a", 1, exported_at=None)                 # which copy is newer cannot be known
    with pytest.raises(ValueError, match="exported_at"):
        lm.merge([undated, new])


def test_the_command_names_the_bad_row_and_writes_nothing(tmp_path, capsys):
    src, out = tmp_path / "exports", tmp_path / "out"
    src.mkdir()
    (src / "a.jsonl").write_text("\n".join(json.dumps(r) for r in (row("install-a", 1), row("install-b", 7, open_ts=None))), encoding="utf-8")
    assert cli.main(["ledger-merge", str(src), "--out", str(out)]) == 2
    printed = capsys.readouterr().out
    assert "install-b" in printed and "order 7" in printed and "open_ts" in printed and "Traceback" not in printed
    assert not out.exists() or not list(out.iterdir())


# ------------------------------------------------------------------ both rules (addendum 2, drafted 19 December 2026)
def _nhl_over(install, order_id, venue, raw, event):
    close = {"Over": (1.87, 6.5), "Under": (2.02, 6.5)}
    return row(install, order_id, side="Over", market="totals", point=6.5, venue=venue, raw=raw, close=close, event=event, sport="nhl")


def test_a_regulation_time_order_is_graded_under_the_original_rule_and_not_comparable_under_the_corrected_one(tmp_path):
    rows = [_nhl_over("a", 1, "onexbet", 2.16, "g1"), _nhl_over("a", 2, "draftkings", 1.95, "g2"), _nhl_over("a", 3, "tipico_de", 2.10, "g3"),
            row("a", 4, event="g4")]                                                    # an NFL moneyline: no rule difference is known there
    sel, summary = lm.merge(rows, both_rules=True)
    by = {s["venue"]: s for s in sel if s["sport"] == "nhl"}
    # original rule: all three are graded against the Pinnacle close, and the regulation price reads as a large beat
    assert {v: s["status"] for v, s in by.items()} == {"onexbet": "graded", "draftkings": "graded", "tipico_de": "graded"}
    assert by["onexbet"]["clv_points"] == pytest.approx(power([1 / 1.87, 1 / 2.02])[0] - 1 / 2.16) and by["onexbet"]["clv_points"] > 0.05
    # corrected rule: a venue that settles on another period than the close, or whose rule was not read, is not comparable
    assert (by["onexbet"]["settlement_basis"], by["onexbet"]["status_corrected"], by["onexbet"]["reason_corrected"]) == ("regulation", "excluded", "settles on another rule than the close")
    assert (by["tipico_de"]["settlement_basis"], by["tipico_de"]["status_corrected"], by["tipico_de"]["reason_corrected"]) == ("unknown", "excluded", "settlement rule not read")
    assert (by["draftkings"]["settlement_basis"], by["draftkings"]["status_corrected"], by["draftkings"]["reason_corrected"]) == ("incl_ot", "graded", "")
    nfl = next(s for s in sel if s["sport"] == "nfl")
    assert nfl["status_corrected"] == nfl["status"] == "graded"
    both = summary["both_rules"]
    assert both["original"]["graded"] == 4 and both["corrected"]["graded"] == 2 and both["not_comparable"] == 2
    assert both["original"]["mean_clv_points"] > both["corrected"]["mean_clv_points"]
    assert both["corrected"]["close_coverage"] == 1.0                                   # not comparable rows leave the test; they are not misses
    paths = lm.write(sel, summary, tmp_path)
    with open(paths["csv"], newline="", encoding="utf-8") as f:
        assert list(csv.DictReader(f).fieldnames) == list(lm.COLUMNS) + list(lm.CORRECTED_COLUMNS)


def test_without_the_flag_the_merge_output_is_unchanged():
    sel, summary = lm.merge([_nhl_over("a", 1, "onexbet", 2.16, "g1")])
    assert "status_corrected" not in sel[0] and "both_rules" not in summary and set(sel[0]) == set(lm.COLUMNS)
