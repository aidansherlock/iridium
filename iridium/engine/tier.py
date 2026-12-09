"""The free tier's delay: a signal is shown DELAY_MIN minutes after the desk first made it.

A signal is a board selection that is eligible. On the Trace tier (IRIDIUM_TIER=trace) it is left out of the board until
DELAY_MIN minutes after the first sealed decision that called it eligible. Prices that are not signals are never held, and
the demo's synthetic board is never delayed. A selection with no sealed call on record is held: unknown is not "old enough".

This build runs on the reader's own machine with no accounts, so the setting is a switch and enforces nothing. It can be
enforced only with hosted accounts, which are on the roadmap."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..models import parse_iso

DELAY_MIN = 15.0


def first_calls(store: Any, environment: str) -> Dict[str, datetime]:
    out: Dict[str, datetime] = {}
    for r in store.query("SELECT selection_key, MIN(created) AS at FROM decisions WHERE environment=? AND run_id=? AND eligibility='eligible' GROUP BY selection_key", (environment, environment)):
        try:
            out[r["selection_key"]] = parse_iso(r["at"])
        except (ValueError, TypeError):
            pass
    return out


def split(picks: List[Dict[str, Any]], first: Dict[str, datetime], now: datetime, tier: str, environment: str) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(the picks this tier sees now, a note about what is held). The note is None when the tier is not delayed."""
    if tier != "trace" or environment == "demo":
        return picks, None
    wait = timedelta(minutes=DELAY_MIN)
    shown: List[Dict[str, Any]] = []
    releases: List[datetime] = []
    for p in picks:
        at = first.get(p.get("selection_key") or "")
        if (p.get("current") or p).get("eligibility") == "eligible" and (at is None or now - at < wait):
            releases.append((at + wait) if at else (now + wait))
        else:
            shown.append(p)
    return shown, {"minutes": DELAY_MIN, "held": len(releases), "next_release": (min(releases).isoformat() if releases else None)}
