"""The research tests: run with the research venv, from the research folder.

    .venv/Scripts/python -m pytest tests -q

Nothing here opens a real ledger. Each test builds its own tiny database in a temporary folder.
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

RESEARCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RESEARCH))
# the app reads its settings when imported: an empty scratch folder and no key, never the owner's
os.environ.update(IRIDIUM_DATA_DIR=tempfile.mkdtemp(prefix="iridium-research-test-"), IRIDIUM_DEMO="1", ODDS_API_KEY="")

import pytest  # noqa: E402

DDL = """
CREATE TABLE events (id TEXT PRIMARY KEY, sport TEXT, commence TEXT, environment TEXT);
CREATE TABLE quotes (id INTEGER PRIMARY KEY, event_id TEXT, ts TEXT, book TEXT, market TEXT, outcome TEXT, decimal REAL, point REAL,
                     source_ts TEXT, captured_ts TEXT);
CREATE TABLE decisions (id INTEGER PRIMARY KEY, created TEXT, environment TEXT, run_id TEXT, event_id TEXT, selection_key TEXT, market TEXT, side TEXT,
                        point REAL, fair_prob REAL, model_prob REAL, result TEXT, clv_points REAL, close_status TEXT, close_ts TEXT);
CREATE TABLE paper_orders (id INTEGER PRIMARY KEY, created TEXT, environment TEXT, run_id TEXT, decision_id INTEGER, sport TEXT, event_id TEXT,
                           market TEXT, side TEXT, venue TEXT, commence_at_open TEXT);
CREATE TABLE signal_ledger (id INTEGER PRIMARY KEY, fired_at TEXT, environment TEXT, run_id TEXT, event_id TEXT, pin_fair_at_fire REAL,
                            clv_points REAL, close_status TEXT, result TEXT);
"""


@pytest.fixture
def db(tmp_path):
    """An empty ledger with only the columns the research scripts read. Yields (path, connection)."""
    path = tmp_path / "ledger.sqlite"
    con = sqlite3.connect(path)
    con.executescript(DDL)
    yield path, con
    con.close()
