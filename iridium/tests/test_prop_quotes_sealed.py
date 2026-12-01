"""A prop price, once recorded, cannot be changed or removed: prop_quotes is under the same seal as quotes (Store._seal,
GRADED in iridium/data/store.py). Aidan's decision of 1 December 2026. A sweep sent a second time under the same id is
left as first recorded; it used to delete and rewrite its rows."""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from iridium.data.store import Store
from iridium.engine import proppipe
from iridium.models import Event

AT = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)


def prices(over, under, line=20.5):
    return {"player_points": [{"player": "Marcus Hale", "stat": "PTS", "over": [{"book": "draftkings", "decimal": over, "line": line}],
                               "under": [{"book": "draftkings", "decimal": under, "line": line}]}]}


@pytest.fixture
def desk(tmp_path):
    store = Store(tmp_path / "d.sqlite")
    ev = Event("g1", "nba", "basketball_nba", "Boston Celtics", "New York Knicks", AT + timedelta(hours=3), "demo")
    store.upsert_event(ev)
    assert proppipe.store_shape(store, ev, prices(1.91, 1.91), AT, "sweep-1") == 2
    return store, ev


def rows(store):
    return [dict(r) for r in store.query("SELECT sweep_id, outcome, point, decimal, captured_ts FROM prop_quotes ORDER BY id")]


@pytest.mark.parametrize("change", ["decimal = 2.5", "point = 19.5", "book = 'fanduel'", "captured_ts = '2026-12-02T00:00:00+00:00'", "source_ts = '2026-12-01T00:00:00+00:00'",
                                    "player_id = 'someone-else'", "sweep_id = 'sweep-9'", "outcome = 'under'"])
def test_no_field_of_a_recorded_prop_price_can_be_changed(desk, change):
    store, _ev = desk
    before = rows(store)
    with pytest.raises(sqlite3.IntegrityError, match="sealed"):
        store.execute(f"UPDATE prop_quotes SET {change}")
    assert rows(store) == before


def test_a_recorded_prop_price_cannot_be_deleted(desk):
    store, _ev = desk
    with pytest.raises(sqlite3.IntegrityError, match="sealed"):
        store.execute("DELETE FROM prop_quotes")
    assert len(rows(store)) == 2


def test_a_sweep_sent_again_under_the_same_id_is_left_as_first_recorded(desk):
    store, ev = desk
    before = rows(store)
    proppipe.store_shape(store, ev, prices(1.50, 2.60, line=22.5), AT + timedelta(minutes=5), "sweep-1")       # other prices, the same sweep id
    assert rows(store) == before


def test_a_new_sweep_is_added_beside_the_old_one(desk):
    store, ev = desk
    proppipe.store_shape(store, ev, prices(1.80, 2.02), AT + timedelta(minutes=30), "sweep-2")
    got = rows(store)
    assert [r["sweep_id"] for r in got] == ["sweep-1", "sweep-1", "sweep-2", "sweep-2"]
    assert [r["decimal"] for r in got] == [1.91, 1.91, 1.80, 2.02]


def test_a_database_made_before_the_seal_gets_it_on_the_next_open(tmp_path):
    path = tmp_path / "d.sqlite"
    Store(path).close()
    raw = sqlite3.connect(path)
    raw.execute("DROP TRIGGER IF EXISTS seal_prop_quotes_update")
    raw.execute("DROP TRIGGER IF EXISTS seal_prop_quotes_delete")
    raw.commit()
    raw.close()
    names = {r[0] for r in Store(path).query("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert {"seal_prop_quotes_update", "seal_prop_quotes_delete"} <= names
