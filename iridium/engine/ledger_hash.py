"""
The daily ledger hash.

One SHA-256 over every record opened up to the end of a UTC day: each decision, signal and paper order of the main record
(replays have their own run id and are left out), by its opening fields only. Those fields are sealed by the database
(GRADED and Store._seal in iridium/data/store.py) and rows are never deleted, so the hash for a finished day never changes.
Publish the line, and anyone holding the database can recompute it later: an edited price, a removed row or a row slipped
in with an old date makes it differ.

record() keeps the lines in a plain file and re-checks every line already there on each run. It publishes nothing itself.

ponytail: the quotes table is not hashed (it is large, and every decision already carries the price and both of its
clocks). Add it under a new SCHEME if the raw price history ever has to be provable too.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ..data.store import Store

SCHEME = "ledger-hash/1"          # changing HASHED or the encoding below needs a new name: old lines are checked under the scheme that made them

# table -> (the column holding the opening time, the opening fields that are hashed, in this order)
OPENED = {"decisions": "created", "signal_ledger": "fired_at", "paper_orders": "created"}
HASHED: Dict[str, Tuple[str, ...]] = {
    "decisions": ("id", "created", "environment", "run_id", "scan_id", "sport", "event_id", "selection_key", "market", "side", "point", "tier",
                  "fair_prob", "fair_source", "venue", "decimal", "quote_source_ts", "quote_captured_ts", "kelly_pct", "stake", "policy_version"),
    "signal_ledger": ("id", "fired_at", "environment", "run_id", "sport", "event_id", "family", "type", "market", "side", "point", "score", "strength",
                      "pin_fair_at_fire", "best_decimal_at_fire", "selection_key", "score_version"),
    "paper_orders": ("id", "created", "environment", "run_id", "policy_version", "decision_id", "sport", "event_id", "selection_key", "market", "side",
                     "point", "venue", "decimal", "stake", "quote_source_ts", "quote_captured_ts", "entry_policy", "open_price_raw", "contracts",
                     "fee_rate", "fee_multiplier", "venue_fee", "commence_at_open"),
}
HEADER = ["date", "environment", "scheme", "rows", "sha256"]


def digest(store: Store, environment: str, through: date) -> Tuple[int, str]:
    """(rows, sha256) for every main-record row of `environment` opened on or before `through` (a UTC date)."""
    h = hashlib.sha256(f"{SCHEME}\n{environment}\n".encode())
    n = 0
    for table, cols in HASHED.items():
        when = OPENED[table]
        for row in store.execute(f"SELECT {', '.join(cols)} FROM {table} WHERE environment=? AND run_id=environment AND substr({when}, 1, 10)<=? ORDER BY id",
                                 (environment, through.isoformat())):
            h.update((table + json.dumps(list(row), separators=(",", ":"), ensure_ascii=True) + "\n").encode())
            n += 1
    return n, h.hexdigest()


def yesterday() -> date:
    """The last finished UTC day: today's hash would still change as records open."""
    return datetime.now(timezone.utc).date() - timedelta(days=1)


def record(store: Store, environment: str, path: Path | str, day: date | None = None) -> Dict[str, Any]:
    """Re-check every line already in the file for this environment, then add the line for `day` if it is not there.
    A line that no longer matches is reported and left as it is: it is the evidence."""
    path, day = Path(path), day or yesterday()
    lines: List[Dict[str, str]] = []
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            lines = [r for r in csv.DictReader(fh) if r.get("environment") == environment and r.get("scheme") == SCHEME]
    mismatches = [r["date"] for r in lines if digest(store, environment, date.fromisoformat(r["date"]))[1] != r["sha256"]]
    rows, sha = digest(store, environment, day)
    if any(r["date"] == day.isoformat() for r in lines):
        status = "MISMATCH" if mismatches else "matches"
    else:
        new = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            if new:
                w.writerow(HEADER)
            w.writerow([day.isoformat(), environment, SCHEME, rows, sha])
        status = "MISMATCH" if mismatches else "written"
    return {"status": status, "date": day.isoformat(), "environment": environment, "rows": rows, "sha256": sha, "mismatches": mismatches,
            "checked": len(lines), "path": str(path)}
