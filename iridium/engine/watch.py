"""
Exact-contract watches. A watch is pinned to one selection key (event | market | side | signed line) and fires ONCE
when the board shows the condition met:
    target_price   the best usable decimal price at or better than the stored threshold (optionally one venue)
    eligibility    the eligibility state differs from the one stored when the watch was set
Watches expire at kickoff (or an explicit `expires`), are deduplicated by (environment, selection, kind, venue), and
notify through the user's channels only when the `notify_watches` setting is on. A watch never places a bet.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..models import parse_iso, utcnow

KINDS = ("target_price", "eligibility")
COLS = "id, created, environment, selection_key, event_id, sport, market, side, point, venue, kind, threshold, expires, status, triggered_at, triggered_payload, last_checked, note, baseline"


def _row(r) -> Dict[str, Any]:
    d = dict(r)
    if d.get("triggered_payload"):
        try:
            d["triggered_payload"] = json.loads(d["triggered_payload"])
        except json.JSONDecodeError:
            pass
    return d


def _pick(last: Optional[Dict[str, Any]], key: str) -> Optional[Dict[str, Any]]:
    for p in ((last or {}).get("board") or {}).get("picks") or []:
        if p.get("selection_key") == key:
            return p
    return None


def create(store, environment: str, selection_key: str, kind: str, threshold: Optional[float] = None, venue: Optional[str] = None,
           expires: Optional[str] = None, note: str = "", pick: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if kind == "target_price" and (threshold is None or float(threshold) <= 1.0):
        raise ValueError("target_price needs a decimal price above 1.0")
    venue = (venue or "").lower() or None
    ev = (pick or {}).get("event") or {}
    if not expires and ev.get("commence"):
        expires = ev["commence"]                                   # a watch never outlives the kickoff
    existing = store.query("SELECT " + COLS + " FROM watches WHERE environment=? AND selection_key=? AND kind=? AND venue IS ? AND status='active'",
                           (environment, selection_key, kind, venue))
    if existing:
        d = _row(existing[0])
        if kind == "target_price" and threshold is not None and abs(float(d.get("threshold") or 0) - float(threshold)) > 1e-9:
            store.execute("UPDATE watches SET threshold=?, venue=?, created=? WHERE id=?", (float(threshold), venue, utcnow().isoformat(), d["id"]))   # one target per contract and venue: a new target replaces the stored one
            d = get(store, int(d["id"]))
            d["updated"] = True
            return d
        d["duplicate"] = True
        return d
    store.execute("DELETE FROM watches WHERE environment=? AND selection_key=? AND kind=? AND venue IS ? AND status<>'active'", (environment, selection_key, kind, venue))
    store.execute("INSERT INTO watches(created, environment, selection_key, event_id, sport, market, side, point, venue, kind, threshold, expires, status, note, baseline) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'active',?,?)",
                  (utcnow().isoformat(), environment, selection_key, ev.get("id"), ev.get("sport"), (pick or {}).get("market"), (pick or {}).get("side"), (pick or {}).get("point"),
                   venue, kind, (float(threshold) if threshold is not None else None), expires, note[:200], (pick or {}).get("eligibility")))
    rid = store.query("SELECT last_insert_rowid()")[0][0]
    return get(store, int(rid))


def get(store, wid: int) -> Dict[str, Any]:
    r = store.query("SELECT " + COLS + " FROM watches WHERE id=?", (wid,))
    return _row(r[0]) if r else {}


def list_(store, environment: Optional[str] = None, status: Optional[str] = None, selection_key: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT " + COLS + " FROM watches WHERE 1=1", []
    for col, v in (("environment", environment), ("status", status), ("selection_key", selection_key)):
        if v:
            sql += f" AND {col}=?"
            args.append(v)
    return [_row(r) for r in store.query(sql + " ORDER BY id DESC", tuple(args))]


def cancel(store, wid: int) -> Dict[str, Any]:
    store.execute("UPDATE watches SET status='cancelled' WHERE id=? AND status='active'", (wid,))
    return get(store, wid)


def _best_price(pick: Dict[str, Any], venue: Optional[str]) -> Optional[Dict[str, Any]]:
    rows = [v for v in (pick.get("all_venues") or []) if v and v.get("decimal") and (venue is None or v.get("venue") == venue)]
    current = lambda v: v.get("quote_status") in (None, "fresh", "verified", "ok")       # an expired, stale or suspended price is not a price to act on
    if not rows and pick.get("best_venue") and (venue is None or pick["best_venue"].get("venue") == venue):
        rows = [pick["best_venue"]]
    rows = [v for v in rows if v.get("decimal") and current(v)]
    return max(rows, key=lambda v: float(v["decimal"])) if rows else None


def check(store, last: Optional[Dict[str, Any]], settings=None, notify: bool = True, user: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Evaluate every active watch against the latest board. Each watch triggers at most once; expired ones are closed."""
    now = utcnow()
    env = (last or {}).get("environment") or (last or {}).get("mode")
    out = {"checked": 0, "triggered": [], "expired": [], "notified": {}}
    for w in list_(store, status="active"):
        if env and w["environment"] != env:
            continue
        out["checked"] += 1
        if w.get("expires"):
            try:
                if parse_iso(w["expires"]) <= now:
                    store.execute("UPDATE watches SET status='expired', last_checked=? WHERE id=?", (now.isoformat(), w["id"]))
                    out["expired"].append(w["id"])
                    continue
            except (TypeError, ValueError):
                pass
        pick = _pick(last, w["selection_key"])
        store.execute("UPDATE watches SET last_checked=? WHERE id=?", (now.isoformat(), w["id"]))
        if pick is None:
            continue
        hit, payload = False, {}
        if w["kind"] == "target_price":
            best = _best_price(pick, w.get("venue"))
            if best and float(best["decimal"]) + 1e-9 >= float(w["threshold"]):
                hit = True
                payload = {"decimal": best["decimal"], "venue": best.get("venue"), "source_ts": best.get("source_ts"), "eligibility": pick.get("eligibility")}
        else:
            if pick.get("eligibility") != w.get("baseline"):
                hit = True
                payload = {"from": w.get("baseline"), "to": pick.get("eligibility"), "reason_codes": pick.get("reason_codes")}
        if not hit:
            continue
        payload.update({"selection_key": w["selection_key"], "at": now.isoformat(), "scan_id": (last or {}).get("scan_id"), "stake_placed": False})
        store.execute("UPDATE watches SET status='triggered', triggered_at=?, triggered_payload=? WHERE id=? AND status='active'", (now.isoformat(), json.dumps(payload), w["id"]))
        out["triggered"].append({**w, "status": "triggered", "triggered_at": now.isoformat(), "triggered_payload": payload})
    if out["triggered"] and notify and settings is not None and (user or {}).get("notify_watches", True):
        from ..alerts.push import Notifier
        n = Notifier(settings, store)
        if n.channels():
            ev = out["triggered"][0]
            body = "\n".join(_line(t) for t in out["triggered"][:5])
            out["notified"] = n.send(f"Iridium watch: {len(out['triggered'])} triggered", body + "\nNothing was placed; open the Lens to decide.")
    return out


def _line(t: Dict[str, Any]) -> str:
    p = t.get("triggered_payload") or {}
    if t["kind"] == "target_price":
        return f"{t['selection_key']}: {p.get('venue')} now {float(p.get('decimal') or 0):.3f} (target {float(t.get('threshold') or 0):.3f})"
    return f"{t['selection_key']}: eligibility {p.get('from')} -> {p.get('to')}"
