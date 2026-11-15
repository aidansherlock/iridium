"""The new-user round (docs/CHANGES.md, Round 14): ten fixes for someone who has never used a betting tool.

One module per fix. Each is wired in below under its own heading by its own commit, so any one of them can be reverted
by itself. These three functions are the only places the rest of Iridium calls:

  apply_user_settings(s, u)   engine.scan.apply_user_settings: overlay the user's choices on the settings a scan prices with
  status_extra(app)           the dashboard's /api/status: extra fields, and corrections to fields it already reports
  register_routes(app)        the dashboard's routes
"""
from typing import Any, Dict

# -- 2 limited books
from . import limits

# -- 3 cost
from . import cost

# -- 4 api key
from . import apikey

# -- 7 doctor
from . import doctor

# -- 9 starter sizing
from . import sizing

# -- 10 support
from . import support


def apply_user_settings(s: Any, u: Dict[str, Any]) -> None:
    """`s` is the scan's own copy of Settings, `u` the user's saved settings. A fix changes `s` in place."""
    # -- 2 limited books
    limits.apply(s, u)

    # -- 9 starter sizing
    sizing.apply(s, u)

    return None


def status_extra(app: Any) -> Dict[str, Any]:
    """Fields merged over /api/status."""
    out: Dict[str, Any] = {}
    # -- 3 cost

    # -- 4 api key

    # -- 9 starter sizing
    out.update(sizing.status(app))

    # -- 10 support
    out.update(support.status(app))

    return out


def register_routes(app: Any) -> None:
    # -- 3 cost
    cost.register(app)

    # -- 4 api key
    apikey.register(app)

    # -- 7 doctor
    doctor.register(app)

    return None
