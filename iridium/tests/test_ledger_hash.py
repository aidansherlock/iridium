"""The daily ledger hash: one fingerprint of every record opened up to the end of a day. It never changes once the day is
over, so a published line can be checked against the database for ever. Audit finding 3 (docs/audit/PHASE0-2026-11-30.md)."""
import sqlite3
from datetime import date, timedelta

import pytest

from iridium.config import Settings
from iridium.data.store import GRADED, Store
from iridium.engine import ledger_hash as lh
from iridium.engine import scan

TODAY = date.today() + timedelta(days=1)          # the scan stamps rows in UTC, which may already be tomorrow here


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "d.sqlite", demo=True, odds_api_key="")
    store = Store(s.db_path)
    scan.run_scan(s, store, ["nba"], "demo")
    return s, store, tmp_path / "ledger-hashes.csv"


def test_only_sealed_fields_that_exist_are_hashed(desk):
    _s, store, _f = desk
    for table, cols in lh.HASHED.items():
        have = {r["name"] for r in store.execute(f"PRAGMA table_info({table})")}
        assert set(cols) <= have, (table, set(cols) - have)
        assert not set(cols) & set(GRADED[table]), table      # a grade is written later, so it can never be part of the fingerprint


def test_the_hash_is_the_same_after_reopening_and_after_grading(desk):
    s, store, _f = desk
    rows, h = lh.digest(store, "demo", TODAY)
    assert rows > 0 and len(h) == 64
    store.execute("UPDATE decisions SET result='WIN', close_status='qualified', clv_points=0.01")
    store.execute("UPDATE signal_ledger SET result='WIN', graded_at='2026-12-01T00:00:00+00:00'")
    assert lh.digest(store, "demo", TODAY) == (rows, h)
    store.close()
    assert lh.digest(Store(s.db_path), "demo", TODAY) == (rows, h)


def test_a_past_day_is_not_changed_by_records_opened_later(desk):
    s, store, _f = desk
    long_ago = date(2020, 1, 1)
    assert lh.digest(store, "demo", long_ago) == lh.digest(Store(s.db_path.parent / "empty.sqlite"), "demo", long_ago)   # nothing was open then
    before = lh.digest(store, "demo", TODAY)
    scan.run_scan(s, store, ["nhl"], "demo")                  # new records, stamped now
    assert lh.digest(store, "demo", long_ago)[0] == 0
    assert lh.digest(store, "demo", TODAY)[0] > before[0]     # they count from the day they were opened, not before


def test_one_edited_opening_price_changes_the_hash(desk):
    _s, store, _f = desk
    before = lh.digest(store, "demo", TODAY)
    store.execute("DROP TRIGGER seal_decisions_update")       # what a person with a database tool would have to do first
    store.execute("UPDATE decisions SET decimal=decimal+0.01 WHERE id=(SELECT MIN(id) FROM decisions)")
    rows, h = lh.digest(store, "demo", TODAY)
    assert rows == before[0] and h != before[1]


def test_record_writes_a_line_once_then_checks_it(desk):
    _s, store, f = desk
    first = lh.record(store, "demo", f, TODAY)
    assert first["status"] == "written" and first["mismatches"] == []
    line = f.read_text(encoding="utf-8").strip().splitlines()
    assert line[0] == "date,environment,scheme,rows,sha256" and len(line) == 2
    assert line[1] == f"{TODAY.isoformat()},demo,{lh.SCHEME},{first['rows']},{first['sha256']}"
    again = lh.record(store, "demo", f, TODAY)
    assert again["status"] == "matches" and len(f.read_text(encoding="utf-8").strip().splitlines()) == 2      # no second line


def test_record_reports_a_mismatch_and_does_not_overwrite_the_old_line(desk):
    _s, store, f = desk
    old = lh.record(store, "demo", f, TODAY)
    store.execute("DROP TRIGGER seal_decisions_update")
    store.execute("UPDATE decisions SET stake=stake+1 WHERE id=(SELECT MIN(id) FROM decisions)")
    after = lh.record(store, "demo", f, TODAY)
    assert after["status"] == "MISMATCH" and after["mismatches"] == [TODAY.isoformat()]
    assert old["sha256"] in f.read_text(encoding="utf-8")      # the published line is evidence: it stays


def test_the_command_exits_nonzero_on_a_mismatch(desk, monkeypatch, capsys):
    s, store, f = desk
    from iridium import cli
    raw = sqlite3.connect(str(s.db_path))                    # imitate a record opened on an earlier, finished day
    raw.execute("DROP TRIGGER seal_decisions_update")
    raw.execute("UPDATE decisions SET created='2026-01-01T12:00:00+00:00'")
    raw.commit()
    args = type("A", (), {"date": None, "file": str(f)})()      # no date: the last finished day
    assert cli.cmd_ledger_hash(args, s) == 0
    out = capsys.readouterr().out
    assert "written" in out and ",demo,ledger-hash/1," in out and ",0," not in out.splitlines()[0]
    assert cli.cmd_ledger_hash(args, s) == 0 and "matches" in capsys.readouterr().out
    raw.execute("DROP TRIGGER seal_decisions_update")       # opening the database put the seal back; a tamperer has to lift it again
    raw.execute("UPDATE decisions SET fair_prob=0.99")
    raw.commit(); raw.close()
    assert cli.cmd_ledger_hash(args, s) == 1
    assert "DOES NOT MATCH" in capsys.readouterr().out


def test_the_command_refuses_a_day_that_is_not_over(desk, capsys):
    s, _store, f = desk
    from iridium import cli
    args = type("A", (), {"date": TODAY.isoformat(), "file": str(f)})()
    assert cli.cmd_ledger_hash(args, s) == 2
    assert "not over yet" in capsys.readouterr().out and not f.exists()
