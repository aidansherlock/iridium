"""
Lahman Baseball Database: MLB season totals by team, from a folder YOU downloaded (LAHMAN_DIR, holding Teams.csv).

The database is published as a download behind a share page, not at a stable file address, so Iridium does not fetch
it: it reads the CSV files if you point LAHMAN_DIR at them, and says so when you have not. It adds last season's
record and runs per game as a note and as `prev_*` figures; it never writes a current-season number.
Credit: Lahman Baseball Database, CC BY-SA 3.0 (the licence named in the database's own readme).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, Optional

from ..models import Event
from ..stats.profile import TeamProfile

SAME = {"Oakland Athletics": "Athletics"}


class Lahman:
    def __init__(self, folder: str = ""):
        self.folder = Path(folder) if folder else None

    def teams(self) -> Dict[str, Dict[str, str]]:
        """Team name -> its most recent season row in Teams.csv."""
        if not self.folder:
            return {}
        path = next((p for p in (self.folder / "Teams.csv", self.folder / "core" / "Teams.csv") if p.exists()), None)
        if path is None:
            return {}
        latest: Dict[str, Dict[str, str]] = {}
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                name = r.get("name") or ""
                if name and (name not in latest or int(r.get("yearID") or 0) > int(latest[name].get("yearID") or 0)):
                    latest[name] = r
        return latest

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        rows = self.teams()
        for prof in (home, away):
            r: Optional[Dict[str, str]] = rows.get(prof.team) or rows.get(SAME.get(prof.team, ""))
            if not r:
                continue
            try:
                g, w, l, runs, ra, year = float(r["G"]), int(r["W"]), int(r["L"]), float(r["R"]), float(r["RA"]), int(r["yearID"])
            except (KeyError, ValueError):
                continue
            if g <= 0 or year >= event.commence.year:
                continue
            prof.stats.update({"prev_win_pct": w / (w + l) if (w + l) else 0.0, "prev_runs_per_game": runs / g, "prev_runs_allowed_per_game": ra / g})
            prof.notes.append(f"{year} season: {w}-{l}, {runs / g:.2f} runs scored and {ra / g:.2f} allowed per game (Lahman Baseball Database, CC BY-SA 3.0).")
