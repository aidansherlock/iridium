"""
Baseball Savant (Statcast): pitch-level data behind the strike-zone heat maps.

One public CSV per player per season, no key:
  https://baseballsavant.mlb.com/statcast_search/csv?all=true&type=details&player_type=batter&batters_lookup[]=<mlbam id>&season=2026
  https://baseballsavant.mlb.com/statcast_search/csv?all=true&type=details&player_type=pitcher&pitchers_lookup[]=<mlbam id>&season=2026

Columns used: zone, events, description, stand, p_throws, game_date.
It is unofficial and rate-limited, so Iridium only asks for a player when you
open their Key matchup, and caches the AGGREGATED map for a day (never the CSV).
"""
from __future__ import annotations

import csv
import io
import logging
from typing import Any, Dict, List, Optional

from ..stats import zones as zones_mod
from .http import Http
from .store import Store

log = logging.getLogger("iridium.savant")
BASE = "https://baseballsavant.mlb.com/statcast_search/csv"
UA = "Iridium/0.2 (+sports analytics; local user)"


class Savant:
    def __init__(self, store: Optional[Store] = None, timeout: float = 40.0, http: Optional[Http] = None):
        self.store = store
        self.timeout = timeout
        self.http = http or Http(store, timeout=timeout, retries=1)

    def rows(self, mlbam_id: int, season: int, player_type: str) -> List[Dict[str, Any]]:
        key = "batters_lookup[]" if player_type == "batter" else "pitchers_lookup[]"
        params = {"all": "true", "type": "details", "player_type": player_type, key: str(mlbam_id), "season": str(season), "min_pitches": "0", "min_results": "0"}
        text = self.http.get_text(BASE, params, timeout=self.timeout)
        if not text.strip() or text.lstrip().startswith("<"):
            return []
        return list(csv.DictReader(io.StringIO(text)))

    def zone_map(self, mlbam_id: int, season: int, player_type: str, seasons_back: int = 1) -> Optional[Dict[str, Any]]:
        """Aggregated map for this season (plus last season for depth), cached 24h."""
        ck = f"zones:{player_type}:{mlbam_id}:{season}:{seasons_back}"
        if self.store:
            cached = self.store.cache_get(ck, 24 * 3600)
            if cached is not None:
                return cached
        rows: List[Dict[str, Any]] = []
        for yr in range(season, season - 1 - seasons_back, -1):
            try:
                rows.extend(self.rows(mlbam_id, yr, player_type))
            except Exception as e:
                log.warning("savant %s %s/%s failed: %s", player_type, mlbam_id, yr, e)
        if not rows:
            return None
        m = zones_mod.aggregate_batter(rows) if player_type == "batter" else zones_mod.aggregate_pitcher(rows)
        m["source"] = "statcast"
        m["seasons"] = [season, season - seasons_back] if seasons_back else [season]
        m["rows"] = len(rows)
        if self.store:
            self.store.cache_put(ck, m, expiry_seconds=24 * 3600, source_version="statcast_search/csv")
        return m
