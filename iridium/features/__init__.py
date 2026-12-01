"""The improvement round (docs/CHANGES.md, Round 15).

One module per numbered item, wired in below under its own heading by its own commit, so any one of them can be reverted
by itself. These are the only places the rest of Iridium calls:

  status_extra(app)          the dashboard's /api/status: extra fields
  register_routes(app)       the dashboard's routes
  diagnostics_extra(store)   extra fields for the sanitized diagnostics a tester copies into feedback
"""
from typing import Any, Dict


def status_extra(app: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    # -- 3 why testers stop

    # -- L credits, notices and the licence mode
    from . import licence
    out.update(licence.status(app))

    # -- 2 the prop credit planner: what a click costs, today's spend against the budget
    from . import props
    out.update(props.status(app))

    return out


def register_routes(app: Any) -> None:
    # -- 1 the player crosswalk: the unmatched queue and the manual link
    from . import crosswalk
    crosswalk.register(app)

    # -- 2..8 player props: credits, history, grading, feed presence
    from . import props
    props.register(app)

    # -- 3 why testers stop
    from . import away
    away.register(app)

    # -- 5 depth view
    from . import depth
    depth.register(app)

    # -- L credits, notices and the licence mode
    from . import licence
    licence.register(app)

    return None


def diagnostics_extra(store: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    # -- 3 why testers stop
    from . import away
    out.update(away.diagnostics(store))
    # -- install funnel (IRI-70)
    from . import funnel
    out.update(funnel.diagnostics(store))

    return out


def note_scan(store: Any) -> None:
    """First successful scan closes the install funnel."""
    from . import funnel
    funnel.stamp("first_scan", store)
