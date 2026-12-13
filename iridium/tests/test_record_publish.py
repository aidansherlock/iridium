"""`iridium record-publish`: the live record as a CSV and a fingerprint, written to local files. It publishes nothing itself.
Demo data is refused, an altered row fails the check, an empty record says so, and --clv-only leaves the feed's prices out
(for an odds feed whose terms do not allow its prices to be reposted)."""
import hashlib
import json

import pytest

from iridium import cli
from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import audit_ledger


def call(store, key, created, decimal, fair, close, clv, result, env="live"):
    eid = "ev-" + key
    store.execute("INSERT OR IGNORE INTO events(id,sport,home,away,commence,environment) VALUES(?,'nba',?,?,'2026-12-01T18:00:00+00:00',?)", (eid, "Home " + key, "Away " + key, env))
    store.execute("INSERT INTO decisions(created,environment,run_id,sport,event_id,selection_key,market,side,eligibility,fair_prob,fair_source,venue,decimal) "
                  "VALUES(?,?,?,'nba',?,?,'h2h',?,'eligible',?,'pinnacle','kalshi',?)", (created, env, env, eid, key, "Home " + key, fair, decimal))
    rid = store.query("SELECT max(id) AS i FROM decisions")[0]["i"]
    store.execute("UPDATE decisions SET close_status='qualified', close_fair=?, clv_points=?, result=? WHERE id=?", (close, clv, result, rid))


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "iridium.sqlite")
    call(s, "a", "2026-12-01T10:00:00+00:00", 2.0, 0.52, 0.55, 0.05, "WIN")
    call(s, "b", "2026-12-01T10:00:00+00:00", 2.5, 0.42, 0.38, -0.02, "LOSS")
    call(s, "d", "2026-12-01T10:00:00+00:00", 2.0, 0.5, 0.6, 0.1, "WIN", env="demo")
    return s


def test_the_snapshot_is_the_record_and_its_fingerprint_is_the_files_sha256(store):
    snap = audit_ledger.snapshot(store, "live")
    assert snap["csv"] == audit_ledger.to_csv(audit_ledger.calls(store, "live")) and snap["rows"] == 2
    assert snap["sha256"] == hashlib.sha256(snap["csv"].encode("utf-8")).hexdigest()
    assert snap["summary"]["graded_close"] == 2 and snap["summary"]["beat_close"] == 1 and snap["summary"]["avg_clv_points"] == pytest.approx(0.015)   # (5 - 2) / 2 points
    assert audit_ledger.verify_snapshot(snap["csv"], snap["sha256"])
    assert not audit_ledger.verify_snapshot(snap["csv"].replace("LOSS", "WIN"), snap["sha256"])                # one changed result fails the check


def test_demo_data_is_refused():
    with pytest.raises(ValueError, match="Only the live record"):
        audit_ledger.snapshot(None, "demo")


def test_clv_only_leaves_the_feeds_prices_out_and_keeps_the_grade(store):
    snap = audit_ledger.snapshot(store, "live", clv_only=True)
    head, first = snap["csv"].splitlines()[:2]
    row = dict(zip(head.split(","), first.split(",")))
    assert (row["decimal"], row["entry_cost"], row["reference_fair"], row["close_fair"]) == ("", "", "", "") and row["clv_points"] == "0.05" and row["result"] == "WIN"
    assert snap["clv_only"] is True and snap["summary"]["avg_clv_points"] == pytest.approx(0.015)


def test_the_command_writes_two_files_and_says_nothing_was_published(store, tmp_path, capsys):
    s = Settings(db_path=store.path, demo=False, odds_api_key="test-key-not-real")
    args = cli.build_parser().parse_args(["record-publish", "--out", str(tmp_path / "pub")])
    assert args.fn(args, s) == 0
    said = capsys.readouterr().out
    assert "Nothing was published" in said and "2 calls" in said and "odds feed" in said
    meta = json.loads((tmp_path / "pub" / "iridium-record.json").read_text(encoding="utf-8"))
    text = (tmp_path / "pub" / "iridium-record.csv").read_bytes().decode("utf-8")
    assert meta["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest() and meta["rows"] == 2 and meta["environment"] == "live"
    demo = cli.build_parser().parse_args(["record-publish", "--out", str(tmp_path / "pub2")])
    assert demo.fn(demo, Settings(db_path=store.path, demo=True)) == 2 and not (tmp_path / "pub2").exists()


def test_an_empty_record_prints_a_sentence_and_no_statistic(tmp_path, capsys):
    s = Settings(db_path=tmp_path / "empty.sqlite", demo=False, odds_api_key="test-key-not-real")
    Store(s.db_path)
    args = cli.build_parser().parse_args(["record-publish", "--out", str(tmp_path / "pub")])
    assert args.fn(args, s) == 0
    said = capsys.readouterr().out
    assert "No call has been made yet" in said and "%" not in said
