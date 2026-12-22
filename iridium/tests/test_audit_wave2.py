"""Audit of 21 December 2026, wave 2 (journal). Every expected number is worked by hand in the comment beside it."""
import pytest

from iridium.data.store import Store
from iridium.journal import Journal


@pytest.fixture()
def j(tmp_path):
    return Journal(Store(tmp_path / "j.sqlite"))


def bet(j, **kw):
    return j.add({"market": "h2h", "side": "Home", "odds_decimal": 2.0, "stake": 100, "venue": "draftkings", "environment": "live", **kw})["id"]


def log(j, rid):
    return [(c["field"], c["old_value"], c["new_value"]) for c in j.corrections(rid, 50)]


# ------------------------------------------------------------------ P0-3: a settled row changes only when something changed
def test_a_note_edit_leaves_a_hand_entered_amount_alone(j):
    rid = bet(j)
    j.settle(rid, "WIN", profit=95.0)              # the book paid 95 (a promotion, a partial cash-out): typed by hand
    j.update(rid, {"notes": "typo fixed"}, note="typo")
    assert j.get(rid)["profit"] == 95.0            # not rebuilt to 100 from the price
    assert [f for f, _o, _n in log(j, rid) if f == "profit"] == ["profit"]       # only the settle's own profit row; the edit added none


def test_settling_again_with_nothing_new_changes_nothing(j):
    rid = bet(j)
    first = j.settle(rid, "WIN")
    n = len(log(j, rid))
    again = j.settle(rid, "WIN", by="result_feed")
    assert (again["settled_at"], again["settled_by"], again["profit"]) == (first["settled_at"], "user", 100.0) and len(log(j, rid)) == n
    # a real correction is still written, and the row keeps the time it was first settled
    fixed = j.settle(rid, "LOSS", by="user")
    assert (fixed["result"], fixed["profit"], fixed["settled_at"]) == ("LOSS", -100.0, first["settled_at"])


def test_the_edit_dialogs_rounded_price_is_not_a_price_change(j):
    # 1.91 shows as -110 in the dialog, which sends back 1 + 100/110 = 1.9091. Stake 100 at 1.91 won 91.00; that must not become 90.91.
    rid = bet(j, odds_decimal=1.91)
    j.settle(rid, "WIN")
    j.update(rid, {"notes": "x", "stake": 100, "odds_decimal": 1 + 100 / 110}, note="note only")
    row = j.get(rid)
    assert (row["odds_decimal"], row["profit"]) == (1.91, 91.0)
    # a real price change still recomputes: -105 is 1 + 100/105 = 1.952381, and 100 x 0.952381 = 95.24
    j.update(rid, {"odds_decimal": 1 + 100 / 105}, note="wrong price")
    assert j.get(rid)["profit"] == 95.24


# ------------------------------------------------------------------ P1-2: totals and settling read every row, not the newest 5,000
def test_totals_and_the_pending_list_cover_more_than_5000_rows(j):
    rows = [("2026-06-01T00:00:00+00:00", "2026-06-01", "live", f"e{i}", "h2h", "Home", 2.0, 1.0, "WIN", 1.0, "draftkings") for i in range(5001)]
    with j.store.tx() as c:
        c.execute("INSERT INTO journal(placed_at,placed_on,environment,event_id,market,side,odds_decimal,stake,result,venue) VALUES('2025-01-01T00:00:00+00:00','2025-01-01','live','old','h2h','Home',2.0,50,'PENDING','draftkings')")
        c.executemany("INSERT INTO journal(placed_at,placed_on,environment,event_id,market,side,odds_decimal,stake,result,profit,venue) VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
    co = j.cohort(environment="live")
    # 5,001 wins of 1.00 each = 5,001.00; the bet from January 2025 is still pending and still counted
    assert (co["n"], co["summary"]["profit"], co["summary"]["pending"], co["summary"]["exposure"]) == (5002, 5001.0, 1, 50.0)
    assert len(co["entries"]) == 5000 and co["entries_shown"] == 5000              # the table is capped and says so; the totals are not
    assert [r["event_id"] for r in j.entries(limit=None, environment="live") if r["result"] == "PENDING"] == ["old"]     # what settle_from_results walks


# ------------------------------------------------------------------ T3: a stress scenario counts real stakes only
def test_a_paper_order_is_not_added_to_what_a_losing_game_costs(j):
    from iridium.engine import research
    bet(j, event_id="g1")                                                   # 100 really at risk on the game
    j.store.execute("INSERT INTO paper_orders(created,environment,run_id,policy_version,sport,event_id,selection_key,market,side,venue,decimal,stake,status) "
                    "VALUES('2026-12-01T00:00:00+00:00','live','live','decision-policy/5','nba','g1','g1|h2h|Home|','h2h','Home','draftkings',2.0,100.0,'open')")
    out = research.portfolio(j.store, "live", 1000.0, {"max_exposure_pct": 0.15})
    assert out["open_total"] == 100.0 and max(s["loss"] for s in out["scenarios"]) == 100.0       # not 200: the paper order is no money


# ------------------------------------------------------------------ N5: one Current Balance, counted from when the bankroll was stated
def test_the_balance_counts_only_bets_settled_since_the_bankroll_was_stated(j):
    from iridium.config import Settings
    from iridium.engine import ticket
    s = Settings(odds_api_key="")
    j.save_settings({"setup_done": True, "bankroll": 1000})
    j.settle(bet(j), "WIN")                                   # +100: the balance is 1,100
    assert ticket.balance(j.store, s, "live")["amount"] == 1100.0
    j.save_settings({"bankroll": 1100})                       # the user restates the bankroll to what the account now shows
    assert ticket.balance(j.store, s, "live")["amount"] == 1100.0      # not 1,200: the win is already inside the stated figure
    j.settle(bet(j, stake=50), "WIN")                         # +50 after the restatement
    assert ticket.balance(j.store, s, "live") == {"amount": 1150.0, "stated": 1100.0, "settled_since": 50.0, "restated": True}


def test_a_correction_made_after_the_bankroll_was_restated_still_moves_it(j):
    from iridium.config import Settings
    from iridium.engine import ticket
    s = Settings(odds_api_key="")
    j.save_settings({"setup_done": True, "bankroll": 1000})
    rid = bet(j, odds_decimal=1.91)
    j.settle(rid, "LOSS")                                     # -100
    j.save_settings({"bankroll": 900})                        # restated to what the account shows
    j.settle(rid, "WIN", by="result_feed")                    # the grade is corrected: +91 instead of -100, a swing of 191
    assert ticket.balance(j.store, s, "live")["amount"] == 1091.0          # 900 + 191; the row keeps its first settle time, the correction is dated now


def test_no_bankroll_stated_is_no_balance_not_the_default(j, monkeypatch):
    from iridium.config import Settings
    from iridium.engine import ticket
    monkeypatch.delenv("BANKROLL", raising=False)
    assert ticket.balance(j.store, Settings(odds_api_key=""), "live")["amount"] is None


def test_the_export_holds_every_row_and_a_bet_logged_without_a_date_gets_the_local_day(j):
    from datetime import date
    assert j.get(bet(j))["placed_on"] == date.today().isoformat()
    assert len(j.cohort(environment="live", all_rows=True)["entries"]) == 1 and "all_rows" not in j.cohort(environment="live")


# ------------------------------------------------------------------ P1-4: a calendar day is the reader's own day
def test_the_last_day_of_the_month_is_the_same_day_in_every_timezone():
    import re, shutil, subprocess
    from pathlib import Path
    js = Path(__file__).resolve().parents[1] / "dashboard" / "static" / "js"
    for f in ("pages/journal.js", "logform.js"):
        assert "toISOString().slice(0, 10)" not in (js / f).read_text(encoding="utf-8"), f       # a UTC day is the wrong day east or west of Greenwich
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    fn = re.search(r"export const localDay = (.+);", (js / "core.js").read_text(encoding="utf-8")).group(1)
    # 31 December 2026 and 29 February 2028 (a leap year), as the page builds them: new Date(year, month, 0)
    script = "process.env.TZ = process.argv[1]; const localDay = %s; console.log(localDay(new Date(2026, 12, 0)), localDay(new Date(2028, 2, 0)));" % fn
    for tz in ("Asia/Tokyo", "Pacific/Auckland", "UTC", "America/New_York", "Pacific/Honolulu"):
        assert subprocess.run(["node", "-e", script, tz], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout.split() == ["2026-12-31", "2028-02-29"], tz


# ------------------------------------------------------------------ P1-3, S-A: a read that failed never leaves another cohort on screen
def test_a_failed_reload_clears_the_old_data_and_a_failed_clv_read_says_so():
    from pathlib import Path
    pages = Path(__file__).resolve().parents[1] / "dashboard" / "static" / "js" / "pages"
    for f, v in (("journal.js", "J"), ("performance.js", "P"), ("record.js", "R"), ("home.js", "H")):
        src = (pages / f).read_text(encoding="utf-8")
        # another request than the one on screen failed: its old answer goes. The same request failing (a background refresh) keeps the page.
        assert f"catch (e) {{ if (!isStale(e)) {{ {v}.error = e.message; if ({v}.data?._url !== url) {v}.data = null; }} }}" in src, f
        assert f"{v}.data._url = url" in src, f
    src = (pages / "journal.js").read_text(encoding="utf-8")
    assert ".catch(() => {})" not in src.split("function bankrollLine()")[1].split("function curveCard")[0]       # a failed read is not "no close yet"
    assert "Could not be read" in src and "env !== statusEnv" in src                                             # and one environment per line of figures
