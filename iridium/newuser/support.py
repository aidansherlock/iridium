"""10. Support in sight.

Where a beta tester can reach a person: the beta's Discord, and Feedback (which copies the sanitized diagnostics). The
dashboard shows both on Home and in every error state, with an honest note about how fast a reply comes. No time is promised.

  DISCORD_URL    the invite to show. Unset = the beta's own invite below. "off" hides the link.
  SUPPORT_NOTE   the sentence shown next to it. Unset = the one below.

Only an https link is ever shown: this is a value from a settings file being put on a page.
"""
import os
from typing import Any, Dict, Optional

DISCORD = "https://discord.gg/vU9kkAEnsh"            # the beta testers' invite: it does not expire and lands in #rules
NOTE = "A real person reads every message. Replies are not instant."


def discord_url() -> Optional[str]:
    v = (os.getenv("DISCORD_URL") or "").strip()
    if not v:
        return DISCORD
    if v.lower() in ("off", "none", "no", "0", "false"):
        return None
    return v if v.lower().startswith("https://") and " " not in v and '"' not in v and "<" not in v else None


def info(settings: Any) -> Dict[str, Any]:
    return {"discord": discord_url(), "note": (os.getenv("SUPPORT_NOTE") or "").strip() or NOTE, "email": bool((getattr(settings, "contact_email", "") or "").strip())}


def status(app: Any) -> Dict[str, Any]:
    return {"support": info(app.settings)}
