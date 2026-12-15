"""
The Store: a single SQLite file that quietly becomes your moat.

Every scan saves every price from every book. Over weeks that becomes a
private history of how lines moved before every game, the raw material for
backtesting signals, grading them by closing line value, and proving to an
investor that the signals work. Nobody can buy that history; you build it by
running the program.

Tables
------
events          one row per game (with its data ORIGIN: live / demo / replay)
quotes          every price captured: event, book, market, outcome, price, line and THREE clocks
                (source_ts = bookmaker's update time, captured_ts = fetch time, ingested_ts = write time)
results         final scores (with source)
signal_ledger   every signal fired, later graded (see signals/ledger.py); scoped by environment
decisions       every priced recommendation, immutable once written (the decision snapshot)
scans           one row per completed scan (published atomically at the end)
stats_cache     raw stat payloads by key, with the original observation time
players         one row per player with one ID across feeds; player_aliases = each spelling seen and how it was bound;
                player_unmatched = names that could not be bound (data/players.py). v6.
prop_quotes     every player-prop price captured, sweep after sweep, with the same three clocks as `quotes`, the player ID,
                the market key and the sweep it came from (engine/proppipe.py). Kept apart from `quotes`. v6.
prop_results    the official stat per player per game, versioned like results_history (a correction is a new version). v6.
prop_grades     one grade per proposition per venue, with the value graded, its version, the rule and a note. v6.
feed_presence   which books and prop markets each game's sweeps carried (first seen, last seen); feed_events = what
                disappeared and which markets opened (engine/feedpresence.py). v6.
journal         the user's actual bets (see journal.py)   journal_corrections   append-only audit trail
meta            small key/value settings

Schema changes are versioned (PRAGMA user_version) and applied in `migrate()`.
Legacy rows that cannot be reconstructed faithfully are tagged `legacy_unverified`,
never re-interpreted under a new rule.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import Event, Quote, Snapshot, parse_iso, utcnow

SCHEMA_VERSION = 9

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, sport TEXT, league TEXT, home TEXT, away TEXT, commence TEXT, created TEXT,
  environment TEXT NOT NULL DEFAULT 'live', provider_ids TEXT, game_number INTEGER
);
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT, ts TEXT, book TEXT, market TEXT, outcome TEXT, decimal REAL, point REAL,
  source_ts TEXT, captured_ts TEXT, ingested_ts TEXT, status TEXT NOT NULL DEFAULT 'open',
  verification TEXT NOT NULL DEFAULT 'feed', size REAL, contract_id TEXT, tie_rule TEXT, fee_rate REAL, depth TEXT
);
CREATE INDEX IF NOT EXISTS ix_quotes_event ON quotes(event_id, ts);
CREATE TABLE IF NOT EXISTS results (
  event_id TEXT PRIMARY KEY, home_score REAL, away_score REAL, completed INTEGER, updated TEXT, source TEXT, version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS results_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, version INTEGER, home_score REAL, away_score REAL, completed INTEGER, updated TEXT, source TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS signal_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fired_at TEXT, sport TEXT, event_id TEXT, commence TEXT, family TEXT, type TEXT, flags TEXT,
  market TEXT, side TEXT, point REAL, point_key REAL NOT NULL DEFAULT 0, score REAL, strength REAL,
  pin_fair_at_fire REAL, best_decimal_at_fire REAL,
  close_fair REAL, clv_points REAL, result TEXT, graded_at TEXT,
  environment TEXT NOT NULL DEFAULT 'live', selection_key TEXT, close_status TEXT, close_reason TEXT,
  close_ts TEXT, rules_version TEXT, score_version TEXT, run_id TEXT NOT NULL DEFAULT 'live', result_version INTEGER,
  UNIQUE(environment, run_id, event_id, family, type, market, side, point_key)
);
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created TEXT, scan_id INTEGER, environment TEXT NOT NULL DEFAULT 'live', sport TEXT, event_id TEXT, selection_key TEXT,
  market TEXT, side TEXT, point REAL, tier TEXT, eligibility TEXT, reason_codes TEXT,
  confluence REAL, psr REAL, fair_prob REAL, fair_source TEXT, model_prob REAL, ev REAL, venue TEXT, decimal REAL,
  quote_source_ts TEXT, quote_captured_ts TEXT, kelly_pct REAL, stake REAL, policy_version TEXT, payload TEXT,
  result TEXT, settled_at TEXT, close_fair REAL, clv_points REAL, close_status TEXT, run_id TEXT NOT NULL DEFAULT 'live', result_version INTEGER
);
CREATE TABLE IF NOT EXISTS paper_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created TEXT, environment TEXT NOT NULL, run_id TEXT NOT NULL DEFAULT 'live', policy_version TEXT, scan_id INTEGER, decision_id INTEGER,
  sport TEXT, event_id TEXT, selection_key TEXT, market TEXT, side TEXT, point REAL, venue TEXT, decimal REAL, stake REAL,
  quote_source_ts TEXT, quote_captured_ts TEXT, entry_policy TEXT, status TEXT NOT NULL DEFAULT 'open',
  result TEXT, profit REAL, settled_at TEXT, result_version INTEGER, tie_rule TEXT,
  open_price_raw REAL, contracts REAL, fee_rate REAL, fee_multiplier REAL, venue_fee REAL, commence_at_open TEXT,
  UNIQUE(environment, run_id, selection_key)
);
CREATE TABLE IF NOT EXISTS scans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started TEXT, finished TEXT, environment TEXT, sports TEXT, n_events INTEGER, n_signals INTEGER, n_decisions INTEGER,
  errors TEXT, status TEXT NOT NULL DEFAULT 'complete', credits_remaining INTEGER
);
CREATE TABLE IF NOT EXISTS stats_cache (
  key TEXT PRIMARY KEY, fetched TEXT, payload TEXT, observed TEXT, expiry_seconds REAL, source_version TEXT
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS settlements (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ran_at TEXT, environment TEXT, graded_close INTEGER, graded_results INTEGER,
  journal_settled INTEGER, decisions_settled INTEGER, note TEXT, props_graded INTEGER, props_pending INTEGER
);
CREATE TABLE IF NOT EXISTS watches (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, environment TEXT NOT NULL DEFAULT 'live',
  selection_key TEXT NOT NULL, event_id TEXT, sport TEXT, market TEXT, side TEXT, point REAL, venue TEXT,
  kind TEXT NOT NULL, threshold REAL, expires TEXT, status TEXT NOT NULL DEFAULT 'active',
  triggered_at TEXT, triggered_payload TEXT, last_checked TEXT, note TEXT, baseline TEXT,
  UNIQUE(environment, selection_key, kind, venue)
);
CREATE TABLE IF NOT EXISTS model_forecasts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, scan_id INTEGER, environment TEXT NOT NULL DEFAULT 'live',
  event_id TEXT, market TEXT, side TEXT, point REAL, prob REAL, p_win REAL, p_loss REAL, p_push REAL,
  basis TEXT, status TEXT, confidence REAL, version TEXT
);
CREATE INDEX IF NOT EXISTS ix_model_forecasts_sel ON model_forecasts(event_id, market, side);
CREATE TABLE IF NOT EXISTS players (
  id TEXT PRIMARY KEY, league TEXT NOT NULL, display_name TEXT, name_norm TEXT, suffix TEXT NOT NULL DEFAULT '', team TEXT, position TEXT, ids TEXT,
  first_seen TEXT, last_seen TEXT
);
CREATE INDEX IF NOT EXISTS ix_players_name ON players(league, name_norm, suffix);
CREATE TABLE IF NOT EXISTS player_aliases (
  alias_norm TEXT NOT NULL, league TEXT NOT NULL, source TEXT NOT NULL, player_id TEXT NOT NULL, team_at_time TEXT NOT NULL DEFAULT '', confidence TEXT, first_seen TEXT,
  UNIQUE(alias_norm, league, source, team_at_time)
);
CREATE TABLE IF NOT EXISTS prop_quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL, player_id TEXT, participant TEXT, market_key TEXT, stat TEXT, period TEXT NOT NULL DEFAULT 'full_game',
  outcome TEXT, point REAL, book TEXT, decimal REAL, source_ts TEXT, captured_ts TEXT, ingested_ts TEXT, ts TEXT,
  status TEXT NOT NULL DEFAULT 'open', verification TEXT NOT NULL DEFAULT 'feed', fee_rate REAL, contract_id TEXT, sweep_id TEXT,
  environment TEXT NOT NULL DEFAULT 'live', entity TEXT NOT NULL DEFAULT 'player', prop_key TEXT, flags TEXT
);
CREATE INDEX IF NOT EXISTS ix_prop_quotes_sel ON prop_quotes(event_id, player_id, market_key, ts);
CREATE INDEX IF NOT EXISTS ix_prop_quotes_sweep ON prop_quotes(event_id, sweep_id);
CREATE TABLE IF NOT EXISTS prop_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL, player_id TEXT NOT NULL, stat TEXT NOT NULL, period TEXT NOT NULL DEFAULT 'full_game',
  value REAL, participated TEXT NOT NULL DEFAULT 'unknown', source TEXT, source_version TEXT, observed_at TEXT, is_final INTEGER NOT NULL DEFAULT 0,
  version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_prop_results ON prop_results(event_id, player_id, stat, period, version);
CREATE TABLE IF NOT EXISTS prop_grades (
  id INTEGER PRIMARY KEY AUTOINCREMENT, prop_key TEXT NOT NULL, event_id TEXT, venue TEXT NOT NULL, rule_id TEXT, grade TEXT NOT NULL, graded_value REAL,
  value_version INTEGER, graded_at TEXT, note TEXT, contract_id TEXT NOT NULL DEFAULT '',
  UNIQUE(prop_key, venue, contract_id)
);
CREATE INDEX IF NOT EXISTS ix_prop_grades_event ON prop_grades(event_id);
CREATE TABLE IF NOT EXISTS feed_presence (
  id INTEGER PRIMARY KEY AUTOINCREMENT, league TEXT, event_id TEXT NOT NULL, book TEXT NOT NULL, market_key TEXT NOT NULL, n_outcomes INTEGER,
  first_seen TEXT, last_seen TEXT, sweep_id TEXT, UNIQUE(event_id, book, market_key)
);
CREATE INDEX IF NOT EXISTS ix_feed_presence_league ON feed_presence(league, market_key);
CREATE TABLE IF NOT EXISTS feed_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, league TEXT, event_id TEXT, book TEXT, market_key TEXT, last_seen TEXT, at TEXT, note TEXT,
  UNIQUE(kind, event_id, book, market_key, at)
);
CREATE TABLE IF NOT EXISTS player_unmatched (
  alias_norm TEXT NOT NULL, raw TEXT, league TEXT NOT NULL, source TEXT NOT NULL, event_id TEXT, teams TEXT, reason TEXT, first_seen TEXT, last_seen TEXT,
  UNIQUE(alias_norm, league, source)
);
CREATE TABLE IF NOT EXISTS import_batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT, imported_at TEXT NOT NULL, source_format TEXT NOT NULL, filename TEXT, row_count INTEGER NOT NULL,
  skipped_count INTEGER NOT NULL, warnings_json TEXT, is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS imported_fills (
  id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id INTEGER NOT NULL, fill_uid TEXT NOT NULL, fill_ts TEXT, ticker TEXT NOT NULL, series TEXT,
  market_kind TEXT NOT NULL, side TEXT, action TEXT, contracts REAL, price_dollars REAL, fee_dollars REAL, fee_role TEXT NOT NULL,
  settled_payout REAL, realized_pnl REAL, raw_json TEXT, UNIQUE(batch_id, fill_uid)
);
CREATE TABLE IF NOT EXISTS trade_fills (
  uid TEXT PRIMARY KEY, venue TEXT NOT NULL, market_id TEXT NOT NULL, event TEXT, market_type TEXT, sport TEXT, side TEXT, action TEXT, price REAL,
  contracts REAL, cost REAL, fee REAL, role TEXT, ts TEXT, filename TEXT, imported_at TEXT, is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trade_cash (
  uid TEXT PRIMARY KEY, venue TEXT NOT NULL, kind TEXT NOT NULL, amount REAL, fee REAL, ts TEXT, is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trade_markets (
  venue TEXT NOT NULL, market_id TEXT NOT NULL, title TEXT, payout_yes REAL, result_from TEXT, settled_ts TEXT, start_ts TEXT, start_from TEXT,
  venue_bid REAL, venue_ask REAL, venue_close_ts TEXT, legs INTEGER, fetched_at TEXT, PRIMARY KEY(venue, market_id)
);
CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, scan_id INTEGER, environment TEXT NOT NULL, run_id TEXT NOT NULL, selection_key TEXT NOT NULL,
  decision_id INTEGER, event_id TEXT, sport TEXT, commence TEXT, market TEXT, side TEXT, point REAL, venue TEXT, cost REAL NOT NULL, maker_price REAL,
  fair REAL, uncertainty REAL, score INTEGER, band TEXT, stake REAL, payload TEXT, UNIQUE(environment, run_id, selection_key)
);
CREATE TABLE IF NOT EXISTS guard_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, environment TEXT NOT NULL, action TEXT NOT NULL, rules TEXT NOT NULL DEFAULT '[]', reason TEXT,
  amount REAL, ticket_id INTEGER, journal_id INTEGER, detail TEXT
);
CREATE TABLE IF NOT EXISTS maker_guards (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', environment TEXT NOT NULL DEFAULT 'live',
  event_id TEXT NOT NULL, event_label TEXT, sport TEXT, commence TEXT, market TEXT NOT NULL, side TEXT NOT NULL, point REAL,
  limit_price_cents INTEGER NOT NULL, contracts REAL NOT NULL, maker_mult REAL NOT NULL DEFAULT 0.0, tie_rule TEXT, cancel_trigger_prob REAL NOT NULL,
  pre_tipoff_cancel_min REAL NOT NULL DEFAULT 10.0, last_pinnacle_prob REAL, last_checked_at TEXT, triggered_at TEXT, trigger_reason TEXT,
  alert_sent_at TEXT, notes TEXT
);
"""

# columns added after the first release: (table, column, ddl)
# The seal. The only fields that may change after a ledger row is written are its grade (the close and the result). Every
# other field, and the row itself, is refused by a database trigger (Store._seal), so an opening price, time or stake cannot
# be edited or removed even by code that tries to. A column added later is sealed unless it is named here.
# ponytail: a trigger stops the app and a slip, not a person with a database tool; the daily ledger hash is what shows that.
GRADED: Dict[str, Tuple[str, ...]] = {
    "decisions": ("close_status", "close_reason", "close_ts", "close_fair", "clv_points", "close_commence", "result", "settled_at", "result_version"),
    "signal_ledger": ("close_status", "close_reason", "close_ts", "close_fair", "clv_points", "graded_at", "result", "rules_version", "result_version"),
    "paper_orders": ("status", "result", "profit", "settled_at", "result_version"),
    "quotes": (),
    "tickets": (),              # graded by its decision, never in its own row
    "guard_log": (),            # what the user did about a ticket or a rule, and the reason typed at the time
    "prop_quotes": (),          # a prop price is a price: nothing in it is graded afterwards
}

MIGRATIONS: List[Tuple[str, str, str]] = [
    ("events", "environment", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
    ("events", "provider_ids", "TEXT"),
    ("events", "game_number", "INTEGER"),
    ("quotes", "source_ts", "TEXT"),
    ("quotes", "captured_ts", "TEXT"),
    ("quotes", "ingested_ts", "TEXT"),
    ("quotes", "status", "TEXT NOT NULL DEFAULT 'open'"),
    ("results", "source", "TEXT"),
    ("signal_ledger", "environment", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
    ("signal_ledger", "selection_key", "TEXT"),
    ("signal_ledger", "close_status", "TEXT"),
    ("signal_ledger", "close_reason", "TEXT"),
    ("signal_ledger", "close_ts", "TEXT"),
    ("signal_ledger", "rules_version", "TEXT"),
    ("signal_ledger", "score_version", "TEXT"),
    ("stats_cache", "observed", "TEXT"),
    ("stats_cache", "expiry_seconds", "REAL"),
    ("stats_cache", "source_version", "TEXT"),
    ("quotes", "verification", "TEXT NOT NULL DEFAULT 'feed'"),
    ("quotes", "size", "REAL"),
    ("quotes", "contract_id", "TEXT"),
    ("quotes", "tie_rule", "TEXT"),
    ("quotes", "fee_rate", "REAL"),
    ("quotes", "depth", "TEXT"),
    ("results", "version", "INTEGER NOT NULL DEFAULT 1"),
    ("signal_ledger", "run_id", "TEXT NOT NULL DEFAULT 'live'"),
    ("signal_ledger", "result_version", "INTEGER"),
    ("decisions", "run_id", "TEXT NOT NULL DEFAULT 'live'"),
    ("decisions", "result_version", "INTEGER"),
    ("paper_orders", "tie_rule", "TEXT"),
    ("decisions", "close_ts", "TEXT"),          # close capture (engine/close_capture.py): fetch time of the close used
    ("decisions", "close_reason", "TEXT"),
    ("decisions", "close_commence", "TEXT"),    # the start time a close grade was finalized for (re-graded if the start moves)
    # the raw inputs of the order's price, kept for the pre-registered CLV test (docs/LEDGER_EXPORT.md); null on older orders
    ("paper_orders", "open_price_raw", "REAL"),
    ("paper_orders", "contracts", "REAL"),
    ("paper_orders", "fee_rate", "REAL"),
    ("paper_orders", "fee_multiplier", "REAL"),
    ("paper_orders", "venue_fee", "REAL"),
    ("paper_orders", "commence_at_open", "TEXT"),
    ("settlements", "props_graded", "INTEGER"),
    ("settlements", "props_pending", "INTEGER"),
]


def file_schema_version(path: Path | str) -> int:
    """PRAGMA user_version of a database file, read without creating tables or migrating anything."""
    conn = sqlite3.connect(str(path))
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


def backup_file(src: Path | str, dest: Path | str) -> Path:
    """Consistent copy of a database file through the SQLite online-backup API, with no schema writes to the source."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(src))
    target = sqlite3.connect(str(dest))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return dest


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.pre_migration_backup: Optional[Path] = None
        if self.path.exists() and self.path.stat().st_size > 0 and file_schema_version(self.path) < SCHEMA_VERSION:
            # an older database is about to be upgraded: copy it, consistently and untouched, before any schema write
            self.pre_migration_backup = backup_file(self.path, self.path.parent / "backups" / f"pre-migrate-v{file_schema_version(self.path)}-{utcnow().strftime('%Y%m%d-%H%M%S')}.sqlite")
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()
            self.migrate()

    # ---------------- schema versioning ----------------
    def schema_version(self) -> int:
        with self._lock:
            return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def migrate(self) -> List[str]:
        """Add missing columns; tag legacy rows; bump user_version. Idempotent, and all-or-nothing: the steps run in one
        transaction, so an interruption leaves the file at its previous version with every row intact."""
        applied: List[str] = []
        with self._lock:
            cur = self.schema_version()
            if cur >= SCHEMA_VERSION and not self._missing_columns():
                self._seal()
                return applied
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                for name in self._seals():                           # an upgrade retags old rows: lift the seal for it, inside the transaction
                    self._conn.execute(f"DROP TRIGGER {name}")
                applied = self._migrate_steps(cur)
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._seal()
        return applied

    def _seals(self) -> Dict[str, str]:
        return {r["name"]: r["sql"] for r in self._conn.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'seal!_%' ESCAPE '!'").fetchall()}

    def _seal(self) -> None:
        """Put the seal on (see GRADED). Written only when it is missing or a column has been added, so opening a sealed
        database writes nothing."""
        want: Dict[str, str] = {}
        for table, graded in GRADED.items():
            cols = [r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})").fetchall() if r["name"] not in graded]
            want[f"seal_{table}_update"] = (f"CREATE TRIGGER seal_{table}_update BEFORE UPDATE OF {', '.join(cols)} ON {table} "
                                            f"BEGIN SELECT RAISE(ABORT, 'sealed: an opening field of {table} cannot be changed'); END")
            want[f"seal_{table}_delete"] = (f"CREATE TRIGGER seal_{table}_delete BEFORE DELETE ON {table} "
                                            f"BEGIN SELECT RAISE(ABORT, 'sealed: a {table} row cannot be deleted'); END")
        have = self._seals()
        if have == want:
            return
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            for name in have:
                self._conn.execute(f"DROP TRIGGER {name}")
            for sql in want.values():
                self._conn.execute(sql)
            self._conn.execute("COMMIT")
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise

    def _missing_columns(self) -> List[str]:
        out = []
        for table, col, _ddl in MIGRATIONS:
            cols = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if col not in cols:
                out.append(f"{table}.{col}")
        return out

    def _migrate_steps(self, cur: int) -> List[str]:
        applied: List[str] = []
        if True:
            for table, col, ddl in MIGRATIONS:
                cols = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if col not in cols:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
                    applied.append(f"{table}.{col}")
            if cur < 2:
                # rows written before the three clocks existed: keep the old capture time, mark source unknown
                self._conn.execute("UPDATE quotes SET captured_ts=COALESCE(captured_ts, ts), ingested_ts=COALESCE(ingested_ts, ts) WHERE captured_ts IS NULL OR ingested_ts IS NULL")
                self._conn.execute("UPDATE signal_ledger SET environment='legacy_unverified' WHERE environment IS NULL")
                self._conn.execute("UPDATE events SET environment=CASE WHEN id LIKE 'demo-%' THEN 'demo' ELSE environment END WHERE environment='legacy_unverified'")
                self._conn.execute("UPDATE signal_ledger SET environment=CASE WHEN event_id LIKE 'demo-%' THEN 'demo' ELSE environment END WHERE environment='legacy_unverified'")
                self._conn.execute("UPDATE signal_ledger SET close_status=CASE WHEN close_fair IS NOT NULL THEN 'legacy_unverified' ELSE NULL END WHERE close_status IS NULL")
            if cur < 4:
                # v4: the ledger's uniqueness is per environment AND replay run, so a replay can never collide with
                # (or overwrite) live evidence. SQLite cannot alter a UNIQUE constraint: rebuild the table, keep every row.
                row = self._conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='signal_ledger'").fetchone()
                if row and "UNIQUE(environment, run_id" not in (row[0] or ""):
                    self._conn.execute("ALTER TABLE signal_ledger RENAME TO signal_ledger_v3")
                    for stmt in SCHEMA.split(";"):                       # executescript would commit the transaction
                        if stmt.strip():
                            self._conn.execute(stmt)
                    old = [r["name"] for r in self._conn.execute("PRAGMA table_info(signal_ledger_v3)").fetchall()]
                    new = {r["name"] for r in self._conn.execute("PRAGMA table_info(signal_ledger)").fetchall()}
                    cols = ",".join(c for c in old if c in new)
                    self._conn.execute(f"INSERT OR IGNORE INTO signal_ledger({cols}) SELECT {cols} FROM signal_ledger_v3")
                    self._conn.execute("DROP TABLE signal_ledger_v3")
                    applied.append("signal_ledger.unique(environment,run_id,...)")
                self._conn.execute("UPDATE signal_ledger SET run_id=environment WHERE run_id='live' AND environment<>'live'")
                self._conn.execute("UPDATE decisions SET run_id=environment WHERE run_id='live' AND environment<>'live'")
            if cur < SCHEMA_VERSION:
                self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                self._conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_migrated_at',?)", (utcnow().isoformat(),))
                self._conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_migrated_from',?)", (str(cur),))
        return applied

    @contextmanager
    def tx(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    # ---------------- events & quotes ----------------
    def upsert_event(self, e: Event) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO events(id,sport,league,home,away,commence,created,environment,provider_ids,game_number) VALUES(?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET sport=excluded.sport, league=excluded.league, home=excluded.home, away=excluded.away, commence=excluded.commence, "
                "environment=excluded.environment, provider_ids=COALESCE(excluded.provider_ids, events.provider_ids), game_number=COALESCE(excluded.game_number, events.game_number)",
                (e.id, e.sport, e.league, e.home, e.away, e.commence.isoformat(), utcnow().isoformat(), e.environment,
                 json.dumps(e.provider_ids) if e.provider_ids else None, e.game_number),
            )

    def save_snapshot(self, snap: Snapshot) -> int:
        """Write every quote with its three clocks. `ts` (legacy column) keeps the capture time so old readers still group by it."""
        self.upsert_event(snap.event)
        now = utcnow().isoformat()
        cap = snap.ts.isoformat()
        rows = [(snap.event.id, cap, q.book, q.market, q.outcome, q.decimal, q.point,
                 q.source_ts.isoformat() if q.source_ts else None, (q.captured_ts or snap.ts).isoformat(), now, q.status,
                 q.verification or "feed", q.size, q.contract_id, q.tie_rule, q.fee_rate, (json.dumps(q.depth) if q.depth else None)) for q in snap.quotes]
        with self.tx() as c:
            c.executemany("INSERT INTO quotes(event_id,ts,book,market,outcome,decimal,point,source_ts,captured_ts,ingested_ts,status,verification,size,contract_id,tie_rule,fee_rate,depth) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        snap.ingested_ts = parse_iso(now)
        return len(rows)

    def get_event(self, event_id: str) -> Optional[Event]:
        with self._lock:
            r = self._conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        return self._row_event(r) if r else None

    def events(self, sport: Optional[str] = None, since: Optional[datetime] = None, until: Optional[datetime] = None,
               environment: Optional[str] = None) -> List[Event]:
        q = "SELECT * FROM events WHERE 1=1"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        if since:
            q += " AND commence>=?"
            args.append(since.isoformat())
        if until:
            q += " AND commence<=?"
            args.append(until.isoformat())
        if environment:
            q += " AND environment=?"
            args.append(environment)
        q += " ORDER BY commence"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [self._row_event(r) for r in rows]

    def snapshots(self, event_id: str) -> List[Snapshot]:
        """All snapshots for an event, oldest first (grouped by capture time). Quotes keep their own source clock."""
        ev = self.get_event(event_id)
        if not ev:
            return []
        with self._lock:
            rows = self._conn.execute("SELECT * FROM quotes WHERE event_id=? ORDER BY ts, id", (event_id,)).fetchall()
        out: List[Snapshot] = []
        cur: Optional[Snapshot] = None
        for r in rows:
            ts = parse_iso(r["ts"])
            if cur is None or cur.ts != ts:
                cur = Snapshot(ev, ts, [], parse_iso(r["ingested_ts"]) if r["ingested_ts"] else None)
                out.append(cur)
            src = parse_iso(r["source_ts"]) if r["source_ts"] else None
            cap = parse_iso(r["captured_ts"]) if r["captured_ts"] else ts
            depth = None
            if r["depth"]:
                try:
                    depth = [tuple(x) for x in json.loads(r["depth"])]
                except (json.JSONDecodeError, TypeError):
                    depth = None
            cur.quotes.append(Quote(r["book"], r["market"], r["outcome"], r["decimal"], r["point"], src, cap, r["status"] or "open",
                                    r["verification"] or "feed", r["size"], r["contract_id"], r["tie_rule"], r["fee_rate"], depth))
        return out

    def latest_snapshot(self, event_id: str) -> Optional[Snapshot]:
        s = self.snapshots(event_id)
        return s[-1] if s else None

    def snapshot_count(self, event_id: str) -> int:
        with self._lock:
            r = self._conn.execute("SELECT COUNT(DISTINCT ts) FROM quotes WHERE event_id=?", (event_id,)).fetchone()
        return int(r[0]) if r else 0

    # ---------------- results ----------------
    def save_result(self, event_id: str, home_score: float, away_score: float, completed: bool = True, source: str = "provider", note: str = "") -> int:
        """Write a final score. A changed score becomes a NEW version (the old one stays in results_history);
        an identical score is a no-op. Returns the version now in force (0 when nothing changed)."""
        now = utcnow().isoformat()
        with self.tx() as c:
            cur = c.execute("SELECT home_score, away_score, completed, version FROM results WHERE event_id=?", (event_id,)).fetchone()
            if cur and float(cur["home_score"]) == float(home_score) and float(cur["away_score"]) == float(away_score) and int(cur["completed"]) == int(completed):
                return 0
            version = (int(cur["version"]) + 1) if cur else 1
            c.execute("INSERT OR REPLACE INTO results(event_id,home_score,away_score,completed,updated,source,version) VALUES(?,?,?,?,?,?,?)",
                      (event_id, home_score, away_score, 1 if completed else 0, now, source, version))
            c.execute("INSERT INTO results_history(event_id,version,home_score,away_score,completed,updated,source,note) VALUES(?,?,?,?,?,?,?,?)",
                      (event_id, version, home_score, away_score, 1 if completed else 0, now, source, note or ("corrected score" if cur else "")))
            return version

    def get_result(self, event_id: str) -> Optional[Tuple[float, float]]:
        with self._lock:
            r = self._conn.execute("SELECT home_score, away_score FROM results WHERE event_id=? AND completed=1", (event_id,)).fetchone()
        return (r[0], r[1]) if r else None

    def result_version(self, event_id: str) -> Optional[int]:
        with self._lock:
            r = self._conn.execute("SELECT version FROM results WHERE event_id=? AND completed=1", (event_id,)).fetchone()
        return int(r[0]) if r else None

    def result_history(self, event_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM results_history WHERE event_id=? ORDER BY version", (event_id,)).fetchall()]

    # ---------------- scans & decisions ----------------
    def open_scan(self, environment: str, sports: Sequence[str], started: datetime) -> int:
        with self.tx() as c:
            c.execute("INSERT INTO scans(started,environment,sports,status) VALUES(?,?,?,'running')", (started.isoformat(), environment, ",".join(sports)))
            return int(c.execute("SELECT last_insert_rowid()").fetchone()[0])

    def close_scan(self, scan_id: int, finished: datetime, n_events: int, n_signals: int, n_decisions: int, errors: Sequence[str], credits: Optional[int]) -> None:
        with self.tx() as c:
            c.execute("UPDATE scans SET finished=?, n_events=?, n_signals=?, n_decisions=?, errors=?, status='complete', credits_remaining=? WHERE id=?",
                      (finished.isoformat(), n_events, n_signals, n_decisions, json.dumps(list(errors)), credits, scan_id))

    def save_decision(self, scan_id: Optional[int], environment: str, sport: str, event_id: str, selection_key: str, market: str, side: str,
                      point: Optional[float], tier: str, eligibility: str, reason_codes: Sequence[str], confluence: float, psr: float,
                      fair_prob: float, fair_source: str, model_prob: Optional[float], ev: float, venue: Optional[str], decimal: Optional[float],
                      quote_source_ts: Optional[str], quote_captured_ts: Optional[str], kelly_pct: float, stake: float, policy_version: str,
                      payload: Dict[str, Any], run_id: Optional[str] = None) -> int:
        with self.tx() as c:
            c.execute("INSERT INTO decisions(created,scan_id,environment,sport,event_id,selection_key,market,side,point,tier,eligibility,reason_codes,confluence,psr,fair_prob,fair_source,model_prob,ev,venue,decimal,quote_source_ts,quote_captured_ts,kelly_pct,stake,policy_version,payload,run_id) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (utcnow().isoformat(), scan_id, environment, sport, event_id, selection_key, market, side, point, tier, eligibility, json.dumps(list(reason_codes)),
                       confluence, psr, fair_prob, fair_source, model_prob, ev, venue, decimal, quote_source_ts, quote_captured_ts, kelly_pct, stake, policy_version,
                       json.dumps(payload, default=str), run_id or environment))
            return int(c.execute("SELECT last_insert_rowid()").fetchone()[0])

    def save_forecasts(self, scan_id: Optional[int], environment: str, event_id: str, rows: Sequence[Dict[str, Any]], version: str) -> int:
        """One row per side the model priced in this scan. `created` is when the forecast became available to Iridium."""
        now = utcnow().isoformat()
        with self.tx() as c:
            c.executemany("INSERT INTO model_forecasts(created,scan_id,environment,event_id,market,side,point,prob,p_win,p_loss,p_push,basis,status,confidence,version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          [(now, scan_id, environment, event_id, r["market"], r["side"], r.get("point"), r["prob"], r.get("p_win"), r.get("p_loss"), r.get("p_push"),
                            r.get("basis"), r.get("status"), r.get("confidence"), version) for r in rows])
        return len(rows)

    def forecasts(self, event_id: str, market: str, side: str) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.query("SELECT * FROM model_forecasts WHERE event_id=? AND market=? AND side=? ORDER BY created, id", (event_id, market, side))]

    def decisions(self, environment: Optional[str] = None, sport: Optional[str] = None, limit: int = 500, eligibility: Optional[str] = None,
                  run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        q, args = "SELECT * FROM decisions WHERE 1=1", []
        if environment:
            q += " AND environment=?"
            args.append(environment)
        if run_id or environment in ("live", "demo"):
            q += " AND run_id=?"                          # replay runs never leak into the live or demo record
            args.append(run_id or environment)
        if sport:
            q += " AND sport=?"
            args.append(sport)
        if eligibility:
            q += " AND eligibility=?"
            args.append(eligibility)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["reason_codes"] = json.loads(d.get("reason_codes") or "[]")
            except json.JSONDecodeError:
                d["reason_codes"] = []
            d.pop("payload", None)
            out.append(d)
        return out

    def recent_picks(self, limit: int = 200) -> List[Dict[str, Any]]:   # kept for older callers
        return self.decisions(limit=limit)

    # ---------------- cache & meta ----------------
    def cache_get(self, key: str, max_age_seconds: Optional[float] = None) -> Optional[Any]:
        with self._lock:
            r = self._conn.execute("SELECT fetched, payload FROM stats_cache WHERE key=?", (key,)).fetchone()
        if not r:
            return None
        if max_age_seconds is not None:
            age = (utcnow() - parse_iso(r["fetched"])).total_seconds()
            if age > max_age_seconds:
                return None
        return json.loads(r["payload"])

    def cache_meta(self, key: str) -> Optional[Dict[str, Any]]:
        """When the cached item was fetched and (if known) observed, so a re-read never resets its freshness."""
        with self._lock:
            r = self._conn.execute("SELECT fetched, observed, expiry_seconds, source_version FROM stats_cache WHERE key=?", (key,)).fetchone()
        return dict(r) if r else None

    def cache_put(self, key: str, payload: Any, observed: Optional[str] = None, expiry_seconds: Optional[float] = None, source_version: Optional[str] = None) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO stats_cache(key,fetched,payload,observed,expiry_seconds,source_version) VALUES(?,?,?,?,?,?)",
                      (key, utcnow().isoformat(), json.dumps(payload, default=str), observed, expiry_seconds, source_version))

    def meta_get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._lock:
            r = self._conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def meta_set(self, key: str, value: str) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", (key, value))

    # ---------------- raw access for the ledger ----------------
    def execute(self, sql: str, args: Sequence[Any] = ()) -> List[sqlite3.Row]:
        with self.tx() as c:
            return c.execute(sql, args).fetchall()

    def query(self, sql: str, args: Sequence[Any] = ()) -> List[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, args).fetchall()

    def stats(self) -> Dict[str, int]:
        with self._lock:
            out = {}
            for t in ("events", "quotes", "results", "signal_ledger", "decisions", "scans"):
                out[t] = int(self._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
            out["picks"] = out["decisions"]
        return out

    def backup(self, dest: Path | str) -> Path:
        """Consistent copy of the database (SQLite online backup)."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            target = sqlite3.connect(str(dest))
            try:
                self._conn.backup(target)
            finally:
                target.close()
        return dest

    @staticmethod
    def _row_event(r: sqlite3.Row) -> Event:
        pids = {}
        try:
            pids = json.loads(r["provider_ids"]) if r["provider_ids"] else {}
        except (json.JSONDecodeError, IndexError, KeyError):
            pids = {}
        return Event(r["id"], r["sport"], r["league"], r["home"], r["away"], parse_iso(r["commence"]), r["environment"] or "live", pids, r["game_number"])

    def close(self) -> None:
        with self._lock:
            self._conn.close()
