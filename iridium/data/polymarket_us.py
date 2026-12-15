"""Polymarket US public market data (gateway.polymarket.us, no account): when a game starts, how a market settled, and the price just before
the start. Read-only, and gated like every venue API (data/sources.py): personal mode only until Polymarket gives permission."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

BASE = "https://gateway.polymarket.us/v1"


class PolymarketUS:
    def __init__(self, http: Any):
        self.http = http

    def market(self, slug: str) -> Dict[str, Any]:
        return (self.http.get_json(f"{BASE}/market/slug/{quote(slug)}") or {}).get("market") or {}

    def settlement(self, slug: str) -> Optional[float]:
        """What one Yes contract paid, or None."""
        v = (self.http.get_json(f"{BASE}/markets/{quote(slug)}/settlement") or {}).get("settlement")
        return float(v) if v is not None and 0.0 <= float(v) <= 1.0 else None

    def last_quote(self, slug: str, start_ts: int, end_ts: int) -> Optional[Tuple[float, float, int]]:
        """(Yes bid, Yes ask, time) at the last observation in the window. The API gives the Yes ask and one minus the Yes bid."""
        rows = (self.http.get_json(f"{BASE}/price-history", {"symbol": slug, "timestamp.startTimestamp": start_ts, "timestamp.endTimestamp": end_ts, "fidelity": 1}) or {}).get("history") or []
        rows = [r for r in rows if start_ts <= int(r["timestamp"]) <= end_ts and r.get("longPrice") is not None and r.get("shortPrice") is not None]
        if not rows:
            return None
        r = max(rows, key=lambda r: int(r["timestamp"]))
        return round(1.0 - float(r["shortPrice"]), 6), float(r["longPrice"]), int(r["timestamp"])
