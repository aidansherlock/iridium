"""3. Why testers stop.

A desk that has scanned before, and then not for a week, is asked once on its next launch why: too hard to set up,
missing a feature, didn't find value, or other (free text). The answer is kept on this computer only, and rides along in
the sanitized diagnostics a tester copies when they send feedback. Nothing is sent automatically.

Rules, all decided here so the dashboard only draws the question:
  * never before a first scan (that is a new desk, not one that stopped);
  * only after AWAY_DAYS without a scan of any kind;
  * once shown, not again for QUIET_DAYS, answered or not.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

AWAY_DAYS = 7
QUIET_DAYS = 30
REASONS = {"setup": "Too hard to set up", "feature": "Missing a feature", "value": "Didn't find value", "other": "Other"}
KEEP = 50            # answers kept; the oldest go first
TEXT_MAX = 500


def _when(iso: Optional[str]) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def last_scan(store: Any) -> Optional[datetime]:
    rows = store.query("SELECT MAX(COALESCE(finished, started)) FROM scans")
    return _when(rows[0][0]) if rows and rows[0][0] else None


def answers(store: Any) -> List[Dict[str, Any]]:
    try:
        v = json.loads(store.meta_get("away_answers") or "[]")
        return v if isinstance(v, list) else []
    except ValueError:
        return []


def state(store: Any, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = _now(now)
    last = last_scan(store)
    days = None if last is None else max(0, (now - last).days)
    asked = _when(store.meta_get("away_asked_at"))
    quiet = asked is not None and (now - asked) < timedelta(days=QUIET_DAYS)
    return {"ask": bool(days is not None and days >= AWAY_DAYS and not quiet), "days": days,
            "reasons": [{"key": k, "label": v} for k, v in REASONS.items()]}


def shown(store: Any, now: Optional[datetime] = None) -> None:
    """The question is on screen: whatever happens next, it is not asked again for QUIET_DAYS."""
    store.meta_set("away_asked_at", _now(now).isoformat())


def answer(store: Any, reason: str, text: str = "", now: Optional[datetime] = None) -> Dict[str, Any]:
    if reason not in REASONS:
        raise ValueError("unknown reason")
    now = _now(now)
    st = state(store, now)
    row = {"at": now.isoformat(timespec="seconds"), "days_away": st["days"], "reason": reason, "label": REASONS[reason],
           "text": " ".join(str(text or "").split())[:TEXT_MAX] if reason == "other" else ""}
    store.meta_set("away_answers", json.dumps((answers(store) + [row])[-KEEP:]))
    shown(store, now)
    return row


def diagnostics(store: Any) -> Dict[str, Any]:
    a = answers(store)
    return {"away_answers": a} if a else {}


def register(app: Any) -> None:
    from ..dashboard.server import HTTPError

    @app.route("GET", "/api/away")
    def away(params, q, body):
        """Whether to ask why this desk stopped scanning. Reading it changes nothing."""
        return state(app.store)

    @app.route("POST", "/api/away")
    def away_post(params, q, body):
        """{"shown": true} once the question is on screen; {"reason": key, "text": "..."} for an answer."""
        body = body if isinstance(body, dict) else {}
        if body.get("reason") is not None:
            try:
                return {"ok": True, "saved": answer(app.store, str(body.get("reason")), str(body.get("text") or ""))}
            except ValueError:
                raise HTTPError(400, "Pick one of the listed reasons.")
        if body.get("shown"):
            shown(app.store)
            return {"ok": True}
        raise HTTPError(400, "Nothing to record.")
