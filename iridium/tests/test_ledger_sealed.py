"""The ledger is sealed by the database itself: a row's opening fields can never be changed and no row can be deleted.
Only its grade (the close and the result) is written afterwards. Audit finding 2 (docs/audit/PHASE0-2026-11-30.md)."""
import sqlite3

import pytest

from iridium.config import Settings
from iridium.data.store import GRADED, SCHEMA_VERSION, Store
from iridium.engine import scan

SEALED = sqlite3.IntegrityError


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "d.sqlite", demo=True, odds_api_key="")
    store = Store(s.db_path)
    scan.run_scan(s, store, ["nba"], "demo")
    store.execute("INSERT INTO paper_orders(created,environment,run_id,policy_version,sport,event_id,selection_key,market,side,venue,decimal,stake,status) "
                  "VALUES('2026-11-30T00:00:00+00:00','demo','demo','decision-policy/3','nba','e1','e1|h2h|Home|','h2h','Home','kalshi',2.0,10.0,'open')")
    store.execute("INSERT INTO tickets(created,environment,run_id,selection_key,cost,stake) VALUES('2026-11-30T00:00:00+00:00','demo','demo','e1|h2h|Home|',0.5,10.0)")
    store.execute("INSERT INTO guard_log(at,environment,action,reason) VALUES('2026-11-30T00:00:00+00:00','demo','skipped','typed then')")
    for t in GRADED:
        assert store.execute(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] > 0, t
    return s, store


def one(store, table):
    return store.execute(f"SELECT * FROM {table} ORDER BY id LIMIT 1")[0]


@pytest.mark.parametrize("table, field, value", [
    ("decisions", "decimal", 9.99), ("decisions", "fair_prob", 0.99), ("decisions", "created", "2020-01-01T00:00:00+00:00"),
    ("decisions", "stake", 999.0), ("decisions", "policy_version", "later"), ("decisions", "payload", "{}"),
    ("signal_ledger", "pin_fair_at_fire", 0.99), ("signal_ledger", "fired_at", "2020-01-01T00:00:00+00:00"), ("signal_ledger", "score", 100.0),
    ("paper_orders", "decimal", 9.99), ("paper_orders", "stake", 999.0), ("paper_orders", "created", "2020-01-01T00:00:00+00:00"),
    ("quotes", "decimal", 9.99), ("quotes", "ts", "2020-01-01T00:00:00+00:00"), ("quotes", "status", "edited"),
    ("tickets", "cost", 0.01), ("tickets", "stake", 999.0), ("guard_log", "reason", "another"),
])
def test_an_opening_field_cannot_be_changed(desk, table, field, value):
    _s, store = desk
    row = one(store, table)
    with pytest.raises(SEALED, match="sealed"):
        store.execute(f"UPDATE {table} SET {field}=? WHERE id=?", (value, row["id"]))
    assert one(store, table)[field] == row[field]


@pytest.mark.parametrize("table", ["decisions", "signal_ledger", "paper_orders", "quotes", "tickets", "guard_log"])
def test_a_row_cannot_be_deleted(desk, table):
    _s, store = desk
    n = store.execute(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
    with pytest.raises(SEALED, match="sealed"):
        store.execute(f"DELETE FROM {table} WHERE id=?", (one(store, table)["id"],))
    with pytest.raises(SEALED, match="sealed"):
        store.execute(f"DELETE FROM {table}")
    assert store.execute(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] == n


def test_the_grade_is_still_written(desk):
    _s, store = desk
    d, g, p = one(store, "decisions"), one(store, "signal_ledger"), one(store, "paper_orders")
    store.execute("UPDATE decisions SET close_status='qualified', close_fair=0.5, clv_points=0.01, result='WIN', settled_at='2026-12-01T00:00:00+00:00', result_version=1 WHERE id=?", (d["id"],))
    store.execute("UPDATE signal_ledger SET close_fair=0.5, clv_points=0.01, close_status='qualified', graded_at='2026-12-01T00:00:00+00:00', result='WIN' WHERE id=?", (g["id"],))
    store.execute("UPDATE paper_orders SET status='settled', result='WIN', profit=10.0, settled_at='2026-12-01T00:00:00+00:00', result_version=1 WHERE id=?", (p["id"],))
    assert one(store, "decisions")["result"] == "WIN" and one(store, "signal_ledger")["clv_points"] == 0.01 and one(store, "paper_orders")["profit"] == 10.0


def test_the_seal_is_there_after_reopening_and_covers_a_column_added_later(desk):
    s, store = desk
    store.execute("ALTER TABLE decisions ADD COLUMN added_later TEXT")
    store.close()
    again = Store(s.db_path)
    with pytest.raises(SEALED, match="sealed"):
        again.execute("UPDATE decisions SET added_later='x'")
    with pytest.raises(SEALED, match="sealed"):
        again.execute("UPDATE decisions SET decimal=1.01")


def test_an_older_database_still_upgrades_and_ends_up_sealed(tmp_path):
    path = tmp_path / "old.sqlite"
    s = Settings(db_path=path, demo=True, odds_api_key="")
    store = Store(path)
    scan.run_scan(s, store, ["nba"], "demo")
    raw = sqlite3.connect(str(path))                       # make it look like a version 3 file: no seal, rows the upgrade must retag
    for name, in raw.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
        raw.execute(f"DROP TRIGGER {name}")
    raw.execute("UPDATE signal_ledger SET run_id='live' WHERE id=(SELECT MIN(id) FROM signal_ledger)")
    raw.execute("UPDATE decisions SET run_id='live' WHERE id=(SELECT MIN(id) FROM decisions)")
    raw.execute("PRAGMA user_version=3")
    raw.commit()
    raw.close()
    upgraded = Store(path)                                  # the upgrade rewrites those rows' run, then seals
    assert upgraded.schema_version() == SCHEMA_VERSION
    for table in ("signal_ledger", "decisions"):
        assert upgraded.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE run_id='live' AND environment<>'live'")[0]["n"] == 0
    with pytest.raises(SEALED, match="sealed"):
        upgraded.execute("UPDATE signal_ledger SET environment='live'")


def test_a_whole_scan_settle_and_regrade_cycle_runs_inside_the_seal(desk):
    s, store = desk
    from iridium.engine import settle
    scan.run_scan(s, store, ["nba"], "demo")                # a second scan over the same games writes new rows, edits none
    n = store.execute("SELECT COUNT(*) AS n FROM decisions")[0]["n"]
    settle.settle_all(store, s, "demo")
    settle.settle_decisions(store, "demo")
    assert store.execute("SELECT COUNT(*) AS n FROM decisions")[0]["n"] == n
