"""
Result files from the research folder, read for the Record and Performance screens.

The app never imports research code and never runs it. A person runs `research/run_all.py` against a database and copies
the versioned JSON it writes into `<data folder>/research/`. This module reads those files as they are, and refuses one
whose schema name or version it does not know, or whose environment is not the one asked for (a demo result is never
shown beside a live ledger). A missing or refused file is reported as missing with its reason: nothing is drawn from it,
and nothing here computes a number.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

WANTED: Dict[str, Tuple[str, str, int]] = {            # key -> (file name, schema, version)
    "clv": ("clv_bootstrap.v1.json", "clv_bootstrap", 1),
    "calibration": ("calibration.v1.json", "calibration", 1),
}
MAX_BYTES = 2_000_000                                    # a result file is a few kilobytes; a huge file is not one of ours


def read_one(folder: Path, key: str, environment: Optional[str]) -> Dict[str, Any]:
    """{"file": the parsed file or None, "why": why it is not there}."""
    name, schema, version = WANTED[key]
    path = folder / name
    if not path.is_file():
        return {"file": None, "why": "no result file"}
    if path.stat().st_size > MAX_BYTES:
        return {"file": None, "why": "file too large"}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"file": None, "why": "file is not readable JSON"}
    if not isinstance(d, dict) or d.get("schema") != schema or d.get("version") != version:
        return {"file": None, "why": "unknown schema or version"}
    inputs = d.get("inputs")
    if not isinstance(inputs, dict) or not isinstance(d.get("data"), dict) or not isinstance(d.get("method"), dict):
        return {"file": None, "why": "file is missing a required part"}
    if environment and inputs.get("environment") != environment:
        return {"file": None, "why": f"result is for the {inputs.get('environment') or 'unknown'} ledger"}
    return {"file": d, "why": None}


def read_all(data_dir: Path, environment: Optional[str]) -> Dict[str, Any]:
    folder = Path(data_dir) / "research"
    return {key: read_one(folder, key, environment) for key in WANTED}
