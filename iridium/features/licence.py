"""Credits, notices and the licence mode (docs/DATA_LICENSES.md). The facts live in iridium/data/sources.py; this module
only serves them: `GET /api/licence` for the Credits screen, and one field on /api/status so every page knows the mode."""
from typing import Any, Dict


def summary(settings: Any) -> Dict[str, Any]:
    from ..data import sources
    rows = sources.table(settings)
    return {"mode": sources.license_mode(settings), "terms_read": sources.TERMS_READ, "credits": sources.credits(), "notices": list(sources.NOTICES),
            "sources": rows, "gated": [{"name": r["name"], "takes": r["takes"], "why": r["why"]} for r in rows if not r["active"]],
            "candidate_vendors": list(sources.CANDIDATE_VENDORS),
            "note": "This table records a terms review. It is not legal advice and not a statement that any source is licensed to Iridium."}


def status(app: Any) -> Dict[str, Any]:
    from ..data import sources
    return {"license": {"mode": sources.license_mode(app.settings), "gated": [r["name"] for r in sources.table(app.settings) if not r["active"]]}}


def register(app: Any) -> None:
    @app.route("GET", "/api/licence")
    def licence(params, q, body):
        return summary(app.settings)
