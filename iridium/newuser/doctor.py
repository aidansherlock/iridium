"""7. The doctor check, in plain words.

`python -m iridium doctor` has always checked the install, but only a person who opens a console sees it. This is the same
idea for the dashboard: a short list of checks, each with a name, whether it passed, what it means in plain words and what
to do about it. The dashboard runs it on first launch and shows only what is wrong (js/newuser/health.js).

Local checks (always): the Python version, the app's own files, the data folder, the database.
Connection checks (only when asked with net=1, or when a key is saved): the odds feed's answer to the saved key, and the
free stats source. A connection check costs no credits; the key check is the same free request as fix 4.

A check that fails never stops Iridium from starting: this reports, it does not gate.
"""
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, cast

STATS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
LICENSED_STATS_URL = "https://raw.githubusercontent.com/nflverse/nflverse-data/main/README.md"      # small public file; commercial mode


def _item(cid: str, name: str, ok: bool, plain: str, fix: str = "", level: str = "problem") -> Dict[str, Any]:
    return {"id": cid, "name": name, "ok": bool(ok), "level": ("ok" if ok else level), "plain": plain, "fix": ("" if ok else fix)}


def _writable(folder: Path) -> Optional[str]:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".iridium-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return None
    except OSError as e:
        return e.__class__.__name__


def _provider_check() -> Optional[Callable[[str], Dict[str, Any]]]:
    """The free request that asks The Odds API whether a key works. It belongs to fix 4 (newuser/apikey.py); this fix works without it."""
    try:
        from . import apikey
        return apikey.ASK
    except ImportError:
        return None


def run(settings: Any, store: Any, net: bool = False, ask_key: Optional[Callable[[str], Dict[str, Any]]] = None,
        reach: Optional[Callable[[str], int]] = None) -> Dict[str, Any]:
    from ..data.store import SCHEMA_VERSION
    checks: List[Dict[str, Any]] = []
    v = sys.version_info
    checks.append(_item("python", "Python", v >= (3, 10), f"Python {v.major}.{v.minor} is running Iridium." if v >= (3, 10) else f"Iridium needs Python 3.10 or newer; this is {v.major}.{v.minor}.",
                        "Install Python 3.10 or newer from python.org, then start Iridium again."))
    static = Path(__file__).resolve().parent.parent / "dashboard" / "static"
    missing = [n for n in ("index.html", "css/app.css", "js/app.js") if not (static / n).is_file()]
    checks.append(_item("files", "App Files", not missing, "Iridium's own files are all here." if not missing else "Some of Iridium's files are missing: " + ", ".join(missing) + ".",
                        "Unzip Iridium again into a new folder; a file was lost or blocked while it was being copied."))
    folder = Path(settings.db_path).parent
    err = _writable(folder)
    checks.append(_item("data_folder", "Data Folder", err is None, "Iridium can save to its data folder." if err is None else "Iridium cannot write to its data folder, so scans and bets would not be saved.",
                        f"Move the Iridium folder somewhere you own (for example Documents), or allow writing to {folder}."))
    try:
        ver = store.schema_version()
        store.stats()
        db_ok, db_plain = ver >= SCHEMA_VERSION, ("The database opens and is up to date." if ver >= SCHEMA_VERSION else f"The database is from an older version (schema {ver}, this version uses {SCHEMA_VERSION}).")
    except Exception as e:
        db_ok, db_plain = False, f"The database could not be opened ({e.__class__.__name__})."
    checks.append(_item("database", "Database", db_ok, db_plain, "Close other copies of Iridium. If it stays like this, restore the newest file from data/backups, or send the diagnostics with Feedback."))
    try:
        from ..features import funnel
        root = Path(__file__).resolve().parents[2]
        motw = funnel.mark_of_the_web(root / "install.py") or funnel.mark_of_the_web(root / "README.md")
        checks.append(_item(
            "download_mark", "Download Mark", not motw,
            "Windows is not blocking these files as an untrusted download." if not motw else "Windows still marks Iridium as an untrusted download, which can stop scripts and shortcuts from running.",
            "Right-click the original iridium-<version>.zip you downloaded > Properties > tick Unblock > OK, then unzip into a new folder.",
            level="warning",
        ))
    except Exception:
        pass
    key = str(getattr(settings, "odds_api_key", "") or "")
    if not key:
        checks.append(_item("odds_key", "Odds Feed", True, "No API key: Iridium is in demo mode, on made-up data. Paste a key in Settings to go live.", level="info"))
        checks[-1]["level"] = "info"
    elif net and ask_key is None and _provider_check() is None:
        checks.append(_item("odds_key", "Odds Feed", True, "An API key is saved."))        # the key check (fix 4) is not installed: nothing to ask with
    elif net:
        res = cast(Callable[[str], Dict[str, Any]], ask_key or _provider_check())(key)      # one of the two exists: the branch above took the case where neither does
        if res.get("ok"):
            left = res.get("remaining")
            checks.append(_item("odds_key", "Odds Feed", True, "The Odds API accepts your key" + (f"; {left} credits are left this month." if left is not None else ".")))
        elif res.get("why") == "rejected":
            checks.append(_item("odds_key", "Odds Feed", False, "The Odds API no longer accepts the saved key, so live scans will fail.", "Paste your key again in Settings > Data Connections. A new free key is at the-odds-api.com."))
        else:
            checks.append(_item("odds_key", "Odds Feed", False, "The Odds API could not be reached to check your key.", "Check your internet connection. Iridium keeps working on what it already has.", level="warning"))
    else:
        checks.append(_item("odds_key", "Odds Feed", True, "An API key is saved. Run the check from Settings to test it with The Odds API."))
    if net:
        from ..data import sources as _sources
        # the stats source this build may use: ESPN on the owner's machine (personal mode), else nflverse's public files
        src, stats_url = ("ESPN", STATS_URL) if _sources.allowed("espn", settings) else ("nflverse", LICENSED_STATS_URL)
        if reach is None:
            def over_http(url: str) -> int:
                from ..data.http import Http
                return int(Http(timeout=8, retries=0).request(url)[0])
            reach = over_http
        try:
            st = reach(stats_url)
            ok = st < 400
        except Exception:
            ok = False
        checks.append(_item("stats", "Game Stats Source", ok, f"The free stats source ({src}) answers." if ok else f"The free stats source ({src}) did not answer, so records and game logs may be missing.",
                            "Check your internet connection or try again later. Prices and your journal are not affected.", level="warning"))
    problems = [c for c in checks if not c["ok"]]
    return {"ok": not any(c["level"] == "problem" for c in problems), "problems": len(problems), "checks": checks, "net": bool(net)}


def register(app: Any) -> None:
    @app.route("GET", "/api/doctor")
    def doctor(params, q, body):
        """The install check in plain words. Local checks always; ?net=1 also tests the saved key and the stats source (no credits)."""
        return run(app.settings, app.store, net=str(q.get("net") or "") in ("1", "true", "yes"))
