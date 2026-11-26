"""
The Ledger export: a beta tester's paper orders, with their consent, for the pre-registered CLV test.

Off by default. With consent, every order in the LIVE paper record (environment 'live', run 'live') is written to a
JSON Lines file in data/exports/, one row per order, with the raw prices the test recomputes from: the open price and
the venue fee's inputs, and Pinnacle's raw prices for every outcome of the market at the open and at the close. Nothing
leaves the PC by itself; the tester sends the file. The field list is fixed by the pre-registration
(docs/prereg/CLV_PREREGISTRATION_2026-11-21.md, section 9) and specified in docs/LEDGER_EXPORT.md.

The export never filters or qualifies anything: open, unsettled and close-less orders are all exported. Filtering
belongs to the merge and the analysis.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import __version__
from ..config import Settings
from ..data.store import Store
from ..markets import book_class
from ..models import parse_iso, utcnow

SCHEMA = "prereg-1"
WEEK = timedelta(days=7)
FIELDS = (
    "schema_version", "install_id", "app_version", "build", "policy_version", "entry_policy", "order_id", "decision_id",
    "sport", "league", "event_id", "home", "away", "commence_at_open", "commence_latest", "market", "side", "point",
    "selection_key", "open_ts", "quote_source_ts", "quote_captured_ts", "venue", "venue_kind", "open_price_raw",
    "contracts", "fee_rate", "fee_multiplier", "venue_fee", "open_decimal_effective", "stake", "fair_prob_at_open",
    "fair_source", "model_prob", "ev", "pin_open_prices", "pin_close_prices", "pin_close_fetch_ts", "pin_close_source_ts",
    "result", "result_version", "settled_at", "home_score", "away_score", "exported_at",
)
CONSENT_TEXT = """Iridium beta: sharing your paper orders for the public Ledger
With this on, Iridium writes a file of your LIVE paper orders to data/exports/ once a week (and whenever you run
`iridium ledger-export`). You send that file; nothing is uploaded by itself.
Each row has the game, the side, the price and venue fee at the open, Pinnacle's prices at the open and the close,
the stake and the result, plus a random install id. It has no name, email, API key, bankroll, profit, journal or settings.
Rows are merged with other testers' into one public Ledger as pseudonymous rows. Turn it off at any time with
`iridium ledger-export --consent off`: future exports stop, and rows already sent stay in the aggregate."""

_K_CONSENT, _K_CONSENT_AT, _K_INSTALL = "ledger_export_consent", "ledger_export_consent_at", "install_id"
_K_LAST_AT, _K_LAST_FILE = "ledger_export_last_at", "ledger_export_last_file"


# ------------------------------------------------------------------ consent
def consent_status(store: Store) -> Dict[str, Any]:
    return {"consent": store.meta_get(_K_CONSENT) == "on", "consent_at": store.meta_get(_K_CONSENT_AT), "install_id": store.meta_get(_K_INSTALL),
            "last_at": store.meta_get(_K_LAST_AT), "last_file": store.meta_get(_K_LAST_FILE)}


def set_consent(store: Store, on: bool, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Record the tester's choice and when it was made. The install id is created the first time consent is given, once."""
    store.meta_set(_K_CONSENT, "on" if on else "off")
    store.meta_set(_K_CONSENT_AT, (now or utcnow()).isoformat())
    if on and not store.meta_get(_K_INSTALL):
        store.meta_set(_K_INSTALL, str(uuid.uuid4()))
    return consent_status(store)


# ------------------------------------------------------------------ build identity
_BUILD: Optional[str] = None


def build_id() -> str:
    """`src-` + 12 hex of a SHA-256 over the installed source (tests excluded): the same zip gives the same build."""
    global _BUILD
    if _BUILD is None:
        root = Path(__file__).resolve().parents[1]
        h = hashlib.sha256()
        for p in sorted(root.rglob("*.py")):
            rel = p.relative_to(root).as_posix()
            if rel.startswith("tests/"):
                continue
            h.update(rel.encode("utf-8") + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
        _BUILD = "src-" + h.hexdigest()[:12]
    return _BUILD


# ------------------------------------------------------------------ rows
def _iso(s: Optional[str]) -> Optional[str]:
    """Normalise a stored timestamp to UTC ISO-8601 (+00:00)."""
    return parse_iso(s).astimezone(timezone.utc).isoformat() if s else None


def _pinnacle(quotes: List[Dict[str, Any]], cutoff: Optional[datetime]) -> List[Dict[str, Any]]:
    """Every Pinnacle outcome from the latest Pinnacle fetch at or before `cutoff` (raw decimals, never devigged)."""
    if cutoff is None:
        return []
    before = [q for q in quotes if q["_cap"] is not None and q["_cap"] <= cutoff]
    if not before:
        return []
    last = max(q["_cap"] for q in before)
    out: Dict[str, Dict[str, Any]] = {}
    for q in sorted((q for q in before if q["_cap"] == last), key=lambda q: q["id"]):
        out[q["outcome"]] = {"outcome": q["outcome"], "decimal": q["decimal"], "point": q["point"], "captured_ts": _iso(q["captured_ts"]),
                             "source_ts": _iso(q["source_ts"])}
    return list(out.values())


def export_rows(store: Store, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    now = now or utcnow()
    install = store.meta_get(_K_INSTALL)
    exported_at = now.isoformat()
    orders = [dict(r) for r in store.query("SELECT * FROM paper_orders WHERE environment='live' AND run_id='live' ORDER BY id")]
    pin_cache: Dict[tuple, List[Dict[str, Any]]] = {}
    out = []
    for o in orders:
        ev = store.query("SELECT * FROM events WHERE id=?", (o["event_id"],))
        ev = dict(ev[0]) if ev else {}
        d = store.query("SELECT fair_prob, fair_source, model_prob, ev FROM decisions WHERE id=?", (o["decision_id"],)) if o["decision_id"] is not None else []
        d = dict(d[0]) if d else {}
        res = store.query("SELECT home_score, away_score FROM results WHERE event_id=? AND completed=1", (o["event_id"],))
        res = dict(res[0]) if res else {}
        key = (o["event_id"], o["market"])
        if key not in pin_cache:
            qs = [dict(q) for q in store.query("SELECT id, outcome, decimal, point, captured_ts, source_ts FROM quotes WHERE event_id=? AND market=? AND book='pinnacle'", key)]
            for q in qs:
                q["_cap"] = parse_iso(q["captured_ts"]) if q["captured_ts"] else None
            pin_cache[key] = qs
        opened = parse_iso(o["created"]) if o["created"] else None
        commence = parse_iso(ev["commence"]) if ev.get("commence") else None
        close = _pinnacle(pin_cache[key], commence)
        srcs = [p["source_ts"] for p in close if p["source_ts"]]
        row = {
            "schema_version": SCHEMA, "install_id": install, "app_version": __version__, "build": build_id(),
            "policy_version": o["policy_version"], "entry_policy": o["entry_policy"], "order_id": o["id"], "decision_id": o["decision_id"],
            "sport": o["sport"], "league": ev.get("league"), "event_id": o["event_id"], "home": ev.get("home"), "away": ev.get("away"),
            "commence_at_open": _iso(o.get("commence_at_open")), "commence_latest": _iso(ev.get("commence")),
            "market": o["market"], "side": o["side"], "point": o["point"], "selection_key": o["selection_key"],
            "open_ts": _iso(o["created"]), "quote_source_ts": _iso(o["quote_source_ts"]), "quote_captured_ts": _iso(o["quote_captured_ts"]),
            "venue": o["venue"], "venue_kind": "prediction" if book_class(o["venue"] or "") == "prediction" else "sportsbook",
            "open_price_raw": o.get("open_price_raw"), "contracts": o.get("contracts"), "fee_rate": o.get("fee_rate"),
            "fee_multiplier": o.get("fee_multiplier"), "venue_fee": o.get("venue_fee"), "open_decimal_effective": o["decimal"], "stake": o["stake"],
            "fair_prob_at_open": d.get("fair_prob"), "fair_source": d.get("fair_source"), "model_prob": d.get("model_prob"), "ev": d.get("ev"),
            "pin_open_prices": _pinnacle(pin_cache[key], opened), "pin_close_prices": close,
            "pin_close_fetch_ts": close[0]["captured_ts"] if close else None, "pin_close_source_ts": max(srcs, key=parse_iso) if srcs else None,
            "result": o["result"], "result_version": o["result_version"], "settled_at": _iso(o["settled_at"]),
            "home_score": res.get("home_score"), "away_score": res.get("away_score"), "exported_at": exported_at,
        }
        out.append({k: row[k] for k in FIELDS})
    return out


# ------------------------------------------------------------------ files
def export_dir(settings: Settings) -> Path:
    return Path(settings.db_path).parent / "exports"


def export(store: Store, settings: Settings, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Write the export now. Refuses (and writes nothing) while consent is off."""
    st = consent_status(store)
    if not st["consent"]:
        return {"status": "consent_off", "path": None, "rows": 0}
    now = now or utcnow()
    rows = export_rows(store, now)
    d = export_dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"iridium-ledger-{st['install_id'][:8]}-{now.strftime('%Y%m%dT%H%M%SZ')}.jsonl"
    tmp = path.with_suffix(".jsonl.part")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)                                     # a half-written file never looks like an export
    store.meta_set(_K_LAST_AT, now.isoformat())
    store.meta_set(_K_LAST_FILE, str(path))
    return {"status": "written", "path": str(path), "rows": len(rows)}


def due(store: Store, now: Optional[datetime] = None) -> bool:
    if not consent_status(store)["consent"]:
        return False
    last = store.meta_get(_K_LAST_AT)
    return last is None or (now or utcnow()) - parse_iso(last) >= WEEK


def maybe_export_weekly(store: Store, settings: Settings, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Export when consent is on and the last export is a week old (or there is none). None when nothing was due."""
    now = now or utcnow()
    return export(store, settings, now) if due(store, now) else None
