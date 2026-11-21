"""
National Weather Service (api.weather.gov, public domain): the hourly forecast at an outdoor venue for the start time.

  GET /points/{lat},{lon}                -> properties.forecastHourly (grid values can change: cached 7 days, not forever)
  GET that forecastHourly address        -> properties.periods [{startTime, endTime, temperature, windSpeed, probabilityOfPrecipitation}]

Only open-air home venues in the table below get a forecast; a dome, a retractable roof (state unknown) or a neutral
site gets none, and nothing is guessed. The request carries Iridium's User-Agent (with CONTACT_EMAIL when set), which
the service asks for. No endorsement by the National Weather Service is implied.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional, Tuple

from ..models import Event, parse_iso
from ..stats.profile import TeamProfile
from .http import Http
from .store import Store

log = logging.getLogger("iridium.nws")
BASE = "https://api.weather.gov"
# home team -> (latitude, longitude) of its OPEN-AIR venue. Teams that play under a fixed or retractable roof are absent.
OUTDOOR: Dict[str, Tuple[float, float]] = {
    # NFL
    "Baltimore Ravens": (39.2780, -76.6227), "Buffalo Bills": (42.7738, -78.7870), "Carolina Panthers": (35.2258, -80.8528), "Chicago Bears": (41.8623, -87.6167),
    "Cincinnati Bengals": (39.0955, -84.5161), "Cleveland Browns": (41.5061, -81.6995), "Denver Broncos": (39.7439, -105.0201), "Green Bay Packers": (44.5013, -88.0622),
    "Jacksonville Jaguars": (30.3239, -81.6373), "Kansas City Chiefs": (39.0489, -94.4839), "Miami Dolphins": (25.9580, -80.2389), "New England Patriots": (42.0909, -71.2643),
    "New York Giants": (40.8135, -74.0745), "New York Jets": (40.8135, -74.0745), "Philadelphia Eagles": (39.9008, -75.1675), "Pittsburgh Steelers": (40.4468, -80.0158),
    "San Francisco 49ers": (37.4033, -121.9694), "Seattle Seahawks": (47.5952, -122.3316), "Tampa Bay Buccaneers": (27.9759, -82.5033), "Tennessee Titans": (36.1665, -86.7713),
    "Washington Commanders": (38.9076, -76.8645),
    # MLB
    "Baltimore Orioles": (39.2839, -76.6217), "Boston Red Sox": (42.3467, -71.0972), "New York Yankees": (40.8296, -73.9262), "Chicago White Sox": (41.8299, -87.6338),
    "Cleveland Guardians": (41.4962, -81.6852), "Detroit Tigers": (42.3390, -83.0485), "Kansas City Royals": (39.0517, -94.4803), "Minnesota Twins": (44.9817, -93.2776),
    "Los Angeles Angels": (33.8003, -117.8827), "Atlanta Braves": (33.8908, -84.4678), "New York Mets": (40.7571, -73.8458), "Philadelphia Phillies": (39.9061, -75.1665),
    "Washington Nationals": (38.8730, -77.0074), "Chicago Cubs": (41.9484, -87.6553), "Cincinnati Reds": (39.0974, -84.5066), "Pittsburgh Pirates": (40.4469, -80.0057),
    "St. Louis Cardinals": (38.6226, -90.1928), "Colorado Rockies": (39.7559, -104.9942), "Los Angeles Dodgers": (34.0739, -118.2400), "San Diego Padres": (32.7073, -117.1566),
    "San Francisco Giants": (37.7786, -122.3893),
}


class NWS:
    def __init__(self, store: Optional[Store] = None, http: Optional[Http] = None):
        self.http = http or Http(store)

    def forecast(self, lat: float, lon: float, when) -> Optional[Dict[str, Any]]:
        """The hourly period that contains `when`, as {temp_f, wind_mph, precip_pct, summary, period_start}; None when out of range."""
        pt = self.http.get_json(f"{BASE}/points/{lat:.4f},{lon:.4f}", cache_key=f"nws:points:{lat:.4f},{lon:.4f}", max_age=7 * 86400, headers={"Accept": "application/geo+json"})
        url = ((pt or {}).get("properties") or {}).get("forecastHourly")
        if not url or not str(url).startswith(BASE + "/"):
            return None
        data = self.http.get_json(str(url), cache_key=f"nws:hourly:{lat:.4f},{lon:.4f}", max_age=3 * 3600, headers={"Accept": "application/geo+json"})
        for p in ((data or {}).get("properties") or {}).get("periods") or []:
            try:
                start, end = parse_iso(p["startTime"]), parse_iso(p["endTime"])
            except (KeyError, ValueError):
                continue
            if start <= when < end:
                temp = p.get("temperature")
                if temp is not None and str(p.get("temperatureUnit", "F")).upper() == "C":
                    temp = float(temp) * 9.0 / 5.0 + 32.0
                wind = re.findall(r"\d+(?:\.\d+)?", str(p.get("windSpeed") or ""))
                pop = (p.get("probabilityOfPrecipitation") or {}).get("value")
                return {"temp_f": float(temp) if temp is not None else None, "wind_mph": max(float(x) for x in wind) if wind else None,
                        "precip_pct": float(pop) if pop is not None else None, "summary": str(p.get("shortForecast") or ""), "period_start": p["startTime"]}
        return None

    def enrich(self, event: Event, home: TeamProfile, away: TeamProfile) -> None:
        spot = OUTDOOR.get(event.home)
        if spot is None:
            return
        try:
            fc = self.forecast(spot[0], spot[1], event.commence)
        except Exception as e:                                  # noqa: BLE001  weather is an extra: a failed call leaves the game as it was
            log.info("NWS forecast failed for %s: %s", event.label(), e)
            return
        if not fc:
            return
        bits = [f"{fc['temp_f']:.0f}°F" if fc["temp_f"] is not None else "", f"wind {fc['wind_mph']:.0f} mph" if fc["wind_mph"] is not None else "",
                f"{fc['precip_pct']:.0f}% chance of precipitation" if fc["precip_pct"] is not None else "", fc["summary"]]
        note = "Forecast at the start (National Weather Service, assuming the home team's usual open-air venue): " + ", ".join(b for b in bits if b) + "."
        for prof in (home, away):
            if fc["temp_f"] is not None:
                prof.context["weather_temp"] = fc["temp_f"]
            if fc["wind_mph"] is not None and event.sport in ("nfl", "ncaaf"):
                prof.context["weather_wind_mph"] = fc["wind_mph"]
            prof.notes.append(note)
