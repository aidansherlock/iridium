"""
Team and league marks: Iridium shows none.

Crests, league marks and sportsbook logos are trademarks of their owners, and the image host Iridium used to load them
from does not allow it (docs/DATA_LICENSES.md). The interface shows a neutral monogram and the plain-text name instead.
These functions keep their names and shapes so every caller keeps working; they simply never return an image URL.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

LEAGUES = ("mlb", "nfl", "nba", "nhl", "wnba", "ncaaf", "ncaamb", "soccer", "tennis")


def team_logo_candidates(sport: str, team: str, provider_url: Optional[str] = None, provider_dark_url: Optional[str] = None) -> List[str]:
    return []


def team_logo(sport: str, team: str, provider_url: Optional[str] = None, provider_dark_url: Optional[str] = None) -> Optional[str]:
    return None


def league_logo(sport: str) -> Optional[str]:
    return None


def league_candidates(sport: str) -> List[str]:
    return []


def league_logos(store: Any = None, http: Any = None) -> Dict[str, List[str]]:
    return {k: [] for k in LEAGUES}


def monogram(team: str) -> str:
    parts = [w for w in team.replace("-", " ").split() if w]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:3].upper()
    return "".join(w[0] for w in parts[:3]).upper()
