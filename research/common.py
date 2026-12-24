"""Shared plumbing for the research scripts: open a ledger database read-only, build the output envelope, write JSON.

The app never imports this folder. These scripts may import the app read-only (APP_ROOT is put on sys.path by the
scripts that need it); nothing here writes to a database.
"""
from __future__ import annotations

import json
import math
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

RESEARCH = Path(__file__).resolve().parent
APP_ROOT = RESEARCH.parent
OUT = RESEARCH / "out"
SYNTHETIC = "synthetic demo data"


def open_readonly(db_path: str) -> sqlite3.Connection:
    """Open the database for reading only. A checkout's own data/iridium.sqlite (the owner's data) is refused."""
    p = Path(db_path).resolve()
    if not p.is_file():
        raise SystemExit(f"no database at {p}")
    if p.name == "iridium.sqlite" and p.parent.name == "data" and (p.parent.parent / "iridium").is_dir():
        raise SystemExit(f"refused: {p} is an app checkout's own data file. Point this at a scratch copy.")
    con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def rows(con: sqlite3.Connection, sql: str, args: Iterable[Any] = ()) -> List[Dict[str, Any]]:
    return [dict(r) for r in con.execute(sql, tuple(args))]


def parse_ts(s: Optional[str]) -> Optional[datetime]:
    """A stored ISO time as an aware UTC datetime. None when it is missing or cannot be read (unknown stays unknown)."""
    if not s:
        return None
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def num(x: Any) -> Optional[float]:
    """A float for JSON, or None when it is missing or not finite. Unknown is written as null, never as 0."""
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def source_label(environment: Optional[str]) -> str:
    return SYNTHETIC if environment == "demo" else f"ledger database, environment '{environment}'"


def envelope(schema: str, version: int, inputs: Dict[str, Any], method: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    """The shape every result file shares. `inputs` must carry from, to, n, environment and source."""
    missing = {"from", "to", "n", "environment", "source"} - set(inputs)
    if missing:
        raise ValueError(f"inputs lacks {sorted(missing)}")
    return {"schema": schema, "version": int(version), "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "inputs": inputs, "method": method, "data": data}


def write(doc: Dict[str, Any], out_dir: Optional[str] = None, copy_to: Optional[str] = None) -> Path:
    """Write `<schema>.v<version>.json` into out_dir (default research/out) and, when asked, a copy elsewhere."""
    d = Path(out_dir) if out_dir else OUT
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{doc['schema']}.v{doc['version']}.json"
    path.write_text(json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    if copy_to:
        Path(copy_to).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, Path(copy_to) / path.name)
    print(f"wrote {path}")
    return path


def add_output_args(ap: Any) -> None:
    ap.add_argument("--out", default=None, help="folder for the result file (default research/out)")
    ap.add_argument("--copy-to", default=None, help="also copy the result file into this folder")
