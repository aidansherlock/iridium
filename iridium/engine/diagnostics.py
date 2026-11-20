"""
Diagnostics for a feedback report: what a tester can paste into a message without leaking anything.

`redact()` removes credentials (any key that looks like a key, token, secret or password; any `apiKey=` query value) and the
user's financial details (bankroll, unit size, stakes, profit). `bundle()` assembles version, platform, schema, data health,
recent scan errors and settings, all passed through redact(). Nothing here sends anything anywhere.
"""
from __future__ import annotations

import platform
import re
import sys
from typing import Any, Dict, Optional

from .. import __version__

SECRET_KEYS = re.compile(r"(key|token|secret|password|passwd|authorization|cookie)", re.I)
FINANCIAL_KEYS = re.compile(r"^(bankroll|unit_size|stake|stakes|profit|balance|approved_stake|unconstrained_stake|total|by_event|by_team|by_venue|open|planned)$", re.I)
QUERY_SECRET = re.compile(r"((?:apiKey|api_key|token|key)=)[^&\s\"']+", re.I)
REDACTED, OMITTED = "[redacted]", "[omitted]"


def redact(obj: Any, financial: bool = True) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            ks = str(k)
            if SECRET_KEYS.search(ks):
                out[k] = REDACTED if v not in (None, "", [], {}) else v
            elif financial and FINANCIAL_KEYS.match(ks):
                out[k] = OMITTED if v not in (None, "", [], {}, 0, 0.0) else v
            else:
                out[k] = redact(v, financial)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact(x, financial) for x in obj]
    if isinstance(obj, str):
        return QUERY_SECRET.sub(lambda m: m.group(1) + REDACTED, obj)
    return obj


def bundle(store, settings, last: Optional[Dict[str, Any]] = None, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from ..engine.settle import last_settlement
    from ..models import utcnow
    last = last or {}
    cfg = {k: getattr(settings, k) for k in ("sports", "venues", "odds_regions", "odds_markets", "devig_method", "kelly_fraction", "max_stake_pct", "quote_stale_min", "quote_expire_min",
                                             "close_window_min", "scan_hours_ahead", "auto_rescan_min", "auto_horizon_hours", "credits_reserve", "host", "allow_remote", "port") if hasattr(settings, k)}
    cfg["odds_api_configured"] = bool(getattr(settings, "odds_api_key", ""))
    cfg["analyst_configured"] = bool(getattr(settings, "anthropic_api_key", ""))
    scans = [dict(r) for r in store.query("SELECT id, started, finished, environment, sports, n_events, n_signals, n_decisions, status, errors FROM scans ORDER BY id DESC LIMIT 5")]
    out = {
        "generated": utcnow().isoformat(), "version": __version__, "python": sys.version.split()[0], "platform": platform.platform(),
        "schema_version": store.schema_version(), "db": store.stats(), "mode": settings.mode(), "live_possible": settings.live_possible,
        "settings": cfg, "last_scan": {"finished": last.get("finished"), "mode": last.get("mode"), "sports": last.get("sports"), "errors": last.get("errors", []), "data_health": last.get("data_health")},
        "recent_scans": scans, "last_settlement": last_settlement(store), "unresolved": store.meta_get(f"settlement:{settings.mode()}:unresolved"),
        "running": bool((state or {}).get("running")),
        "note": "Credentials are redacted and your bankroll, stakes and profit are omitted. Team and league names, error text and version numbers are included.",
    }
    from .. import features
    out.update(features.diagnostics_extra(store))                   # the improvement round's fields (iridium/features)
    return redact(out)
