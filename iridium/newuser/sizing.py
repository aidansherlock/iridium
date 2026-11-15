"""9. A safer starting size.

Iridium's standard sizing is quarter-Kelly with no bet above 3% of bankroll (config.Settings). That is sound for someone with
a record. For someone on day one it is more variance than they have reason to carry, so a NEW desk starts at half of both:
one-eighth Kelly and a 1.5% cap. Setup says so and lets the user change it, and from then on the choice is theirs.

Which numbers a desk prices with, first match wins, per number:

  1. the user's own, saved in the dashboard (Settings, or the first-run dialog)          source "yours"
  2. the .env file, when KELLY_FRACTION / MAX_STAKE_PCT is actually set there            source "env"
  3. the starter size, only while the desk has never finished setup (a new user)        source "starter"
  4. the standard size                                                                  source "standard"

So nothing changes for anyone who already uses Iridium: a desk that finished setup before this version has no saved number
and is not new, so it stays on rule 2 or 4, exactly what it priced with before. Only the Kelly fraction and the cap change
here; how a stake is worked out from them (core/kelly.py, markets/bridge.py) is untouched.
"""
import os
from typing import Any, Callable, Dict, Optional, Tuple

from ..journal import register_setting

STARTER = {"kelly_fraction": 0.125, "max_stake_pct": 0.015}
STANDARD = {"kelly_fraction": 0.25, "max_stake_pct": 0.03}
LIMITS = {"kelly_fraction": (0.01, 1.0), "max_stake_pct": (0.001, 0.25)}     # a tenth of full Kelly's hundredth up to full Kelly; 0.1% to 25% of bankroll
ENV = {"kelly_fraction": "KELLY_FRACTION", "max_stake_pct": "MAX_STAKE_PCT"}


def _clean(name: str) -> Callable[[Any], Optional[float]]:
    lo, hi = LIMITS[name]

    def f(v: Any) -> Optional[float]:
        if v in (None, ""):
            return None                                  # cleared: back to whatever rule 2 to 4 gives
        x = float(v)
        if not (lo <= x <= hi):
            raise ValueError(name)                       # out of range: the save ignores it, the old value stays
        return round(x, 4)
    return f


for _name in STARTER:
    register_setting(_name, None, _clean(_name))


def effective(settings: Any, u: Dict[str, Any]) -> Dict[str, Tuple[float, str]]:
    """{name: (value, source)} for the two numbers, by the rules above. `settings` is the .env-backed Settings."""
    out: Dict[str, Tuple[float, str]] = {}
    for name in STARTER:
        own = u.get(name)
        try:
            own = _clean(name)(own)
        except (TypeError, ValueError):
            own = None
        if own is not None:
            out[name] = (own, "yours")
        elif os.getenv(ENV[name]) not in (None, ""):
            out[name] = (float(getattr(settings, name)), "env")
        elif not u.get("setup_done"):
            out[name] = (STARTER[name], "starter")
        else:
            out[name] = (float(getattr(settings, name)), "standard")
    return out


def apply(s: Any, u: Dict[str, Any]) -> None:
    for name, (value, _src) in effective(s, u).items():
        setattr(s, name, value)


def status(app: Any) -> Dict[str, Any]:
    eff = effective(app.settings, app.journal.settings())
    return {"kelly_fraction": eff["kelly_fraction"][0], "max_stake_pct": eff["max_stake_pct"][0],
            "sizing": {"kelly_source": eff["kelly_fraction"][1], "max_source": eff["max_stake_pct"][1], "starter": STARTER, "standard": STANDARD}}
