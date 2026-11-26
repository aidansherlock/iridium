"""Install funnel: time from first setup to first successful scan.

Stamps live in two places so a desk that never finishes setup still leaves a trail:
  * install_funnel.json under config.DATA_DIR (same folder as the DB; falls back to ~/Iridium/data when the app folder is not writable)
  * store meta keys (once the dashboard is up), which ride along in redacted diagnostics

Nothing is sent anywhere. Seconds between stamps answer: how long did unzip-to-scan take, and where did it stop.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

KEYS = ("install_started", "first_launch", "first_scan")
FILE_NAME = "install_funnel.json"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _data_dir() -> Path:
    # Same resolved folder as the DB and the rest of the app (IRIDIUM_DATA_DIR, or
    # <app>/data, or ~/Iridium/data when the app folder is not writable).
    from ..config import DATA_DIR
    return Path(DATA_DIR)


def file_path() -> Path:
    return _data_dir() / FILE_NAME


def _read_file() -> Dict[str, Any]:
    p = file_path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_file(data: Dict[str, Any]) -> None:
    p = file_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass


def _parse(iso: Optional[str]) -> Optional[datetime]:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _secs(a: Optional[str], b: Optional[str]) -> Optional[int]:
    da, db = _parse(a), _parse(b)
    if not da or not db:
        return None
    return max(0, int((db - da).total_seconds()))


def stamp(event: str, store: Any = None, when: Optional[str] = None) -> Dict[str, Any]:
    """Record an event once. Later calls leave the first stamp alone."""
    if event not in KEYS:
        raise ValueError(f"unknown funnel event: {event}")
    when = when or _now()
    data = _read_file()
    if not data.get(event):
        data[event] = when
        _write_file(data)
    if store is not None:
        key = f"funnel:{event}"
        if not store.meta_get(key):
            store.meta_set(key, data[event])
    return summary(store)


def summary(store: Any = None) -> Dict[str, Any]:
    """Merged view for diagnostics: file stamps plus any store meta (store wins when both exist)."""
    data = _read_file()
    if store is not None:
        for k in KEYS:
            v = store.meta_get(f"funnel:{k}")
            if v:
                data[k] = v
    out: Dict[str, Any] = {k: data.get(k) for k in KEYS}
    out["seconds_install_to_launch"] = _secs(out.get("install_started"), out.get("first_launch"))
    out["seconds_launch_to_scan"] = _secs(out.get("first_launch"), out.get("first_scan"))
    out["seconds_install_to_scan"] = _secs(out.get("install_started"), out.get("first_scan"))
    if out.get("first_scan"):
        out["stage"] = "scanned"
    elif out.get("first_launch"):
        out["stage"] = "launched"
    elif out.get("install_started"):
        out["stage"] = "installed"
    else:
        out["stage"] = "unknown"
    return out


def diagnostics(store: Any) -> Dict[str, Any]:
    return {"install_funnel": summary(store)}


def mark_of_the_web(path: Path) -> bool:
    """True when Windows still has the download mark on this file (Zone.Identifier stream)."""
    if os.name != "nt":
        return False
    try:
        with open(str(path) + ":Zone.Identifier", "r", encoding="utf-8", errors="ignore") as f:
            return "ZoneId=" in f.read()
    except OSError:
        return False


def write_start_failed(app_dir: Path, reason: str, detail: str = "") -> Path:
    """Plain-English file next to the app when launch fails before the UI can say anything."""
    p = app_dir / "START_FAILED.txt"
    try:
        from .. import __version__ as ver
        zip_name = f"iridium-{ver}.zip"
    except Exception:
        zip_name = "iridium-<version>.zip"
    body = (
        "Iridium could not start.\n\n"
        f"{reason}\n\n"
        "What usually fixes it:\n"
        "1. Install Python 3.10 or newer from https://www.python.org/downloads/\n"
        "   In the installer, tick \"Add python.exe to PATH\".\n"
        f"2. Right-click the {zip_name} you downloaded > Properties > tick Unblock > OK,\n"
        "   then unzip again into a new folder.\n"
        "3. Open this folder in Terminal (Shift+right-click the folder) and run:\n"
        "      py -3 install.py\n"
        "   or:  python install.py\n"
        "4. Then double-click Iridium.exe (or Iridium.pyw / Start Iridium.py).\n\n"
        "Still stuck? Open data/launcher.log in this folder and paste it into Feedback / Discord.\n"
    )
    if detail:
        body += "\n--- technical detail ---\n" + detail.strip() + "\n"
    try:
        p.write_text(body, encoding="utf-8")
    except OSError:
        pass
    return p


def clear_start_failed(app_dir: Path) -> bool:
    """Remove a stale START_FAILED.txt after a later successful launch. True if a file was removed."""
    p = Path(app_dir) / "START_FAILED.txt"
    try:
        if p.is_file():
            p.unlink()
            return True
    except OSError:
        pass
    return False
