"""4. Go live without editing a file.

A new user used to have to open `.env` in Notepad to paste their Odds API key. Now the dashboard has a field for it.
POST /api/key {"key": "..."} does four things, in this order, and stops at the first that fails:

  1. looks at the key's shape (letters and digits only), so a stray paste is refused before it goes anywhere;
  2. asks The Odds API whether the key works, with the one request that costs no credits (GET /v4/sports);
  3. writes it to the `.env` file on this computer (ODDS_API_KEY=...), leaving every other line as it was;
  4. switches this running app to it, so no restart is needed: the next scan can be live.

What it never does:
  * it never logs the key, never puts it in an error message, and never returns it to the page;
  * it never sends it anywhere except api.the-odds-api.com (the check goes straight to urllib here, not through the shared
    Http client, whose cache and log lines keep URLs);
  * it never changes the mode behind the user's back: a desk forced to demo (IRIDIUM_DEMO=1) stays demo, and the top bar keeps
    saying DEMO until a live scan has actually replaced the demo data on screen.

Like every route that changes something, it needs this session's token (dashboard/server.py); a test pins that.
The file written is `.env` next to the app, or IRIDIUM_ENV_FILE when that is set (tests and private instances set it, so
they can never touch a real key).
"""
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from .. import config

PROVIDER = "https://api.the-odds-api.com/v4/sports"      # the provider's free endpoint: listing sports spends no credits
KEY_SHAPE = re.compile(r"^[A-Za-z0-9]{16,64}$")          # The Odds API issues 32 hex characters; a little slack, but never a space or a symbol
LINE = re.compile(r"^\s*(?:export\s+)?ODDS_API_KEY\s*=")


def env_path() -> Path:
    return Path(os.environ.get("IRIDIUM_ENV_FILE") or (config.ROOT / ".env"))


def ask_provider(key: str, timeout: float = 10.0) -> Dict[str, Any]:
    """Does The Odds API accept this key? {ok, why, remaining, used}. The key leaves this machine only in this one request."""
    from ..data import sources
    from ..data.http import _ssl_context, user_agent
    sources.check(PROVIDER)
    req = urllib.request.Request(PROVIDER + "?" + urllib.parse.urlencode({"apiKey": key}), headers={"User-Agent": user_agent(), "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
            status, headers = r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        status, headers = e.code, {}
    except Exception as e:                               # no network, DNS, TLS, timeout. Only the kind of error is kept: its text can hold the URL
        return {"ok": False, "why": "unreachable", "kind": e.__class__.__name__}

    def num(name: str) -> Optional[int]:
        try:
            return int(float(headers[name]))
        except (KeyError, ValueError):
            return None
    if status == 200:
        return {"ok": True, "why": "", "remaining": num("x-requests-remaining"), "used": num("x-requests-used")}
    return {"ok": False, "why": {401: "rejected", 403: "rejected", 429: "busy"}.get(status, "error"), "status": status}


ASK = ask_provider                                       # tests replace this, so no test ever contacts the provider

WHY = {
    "rejected": "The Odds API does not recognise that key. Copy it again from the email they sent you; it is 32 letters and digits.",
    "busy": "The Odds API is turning requests away for a moment. The key was not saved; try again in a minute.",
    "unreachable": "Could not reach The Odds API to check the key. Check your internet connection; the key was not saved.",
    "error": "The Odds API could not check the key right now. It was not saved; try again shortly.",
}


def write_env(path: Path, key: str) -> None:
    """Set ODDS_API_KEY in the env file, leaving every other line untouched. Written whole, then swapped in, so a crash mid-write
    cannot leave half a file."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    out, done = [], False
    for ln in lines:
        if LINE.match(ln):
            if not done:
                out.append("ODDS_API_KEY=" + key)
                done = True
            continue                                     # a second ODDS_API_KEY line would shadow the first: only one is kept
        out.append(ln)
    if not done:
        out.append("ODDS_API_KEY=" + key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def register(app: Any) -> None:
    from ..dashboard.server import HTTPError

    @app.route("POST", "/api/key")
    def save_key(params, q, body):
        """Check an Odds API key with the provider, save it to .env on this computer, and switch this app to it."""
        key = str((body or {}).get("key") or "").strip()
        if not KEY_SHAPE.match(key):
            raise HTTPError(400, "That does not look like an Odds API key. It is 32 letters and digits, with no spaces.")
        res = ASK(key)
        if not res.get("ok"):
            raise HTTPError(502 if res.get("why") in ("unreachable", "busy", "error") else 400, WHY.get(res.get("why") or "error", WHY["error"]))
        try:
            write_env(env_path(), key)
        except OSError as e:
            raise HTTPError(500, f"The key works, but the settings file could not be written ({e.__class__.__name__}). Nothing was changed.")
        os.environ["ODDS_API_KEY"] = key
        app.settings.odds_api_key = key
        for name, val in (("odds_api_remaining", res.get("remaining")), ("odds_api_used", res.get("used"))):
            if val is not None:
                app.store.meta_set(name, str(val))
        return {"ok": True, "live_possible": True, "mode": app.settings.mode(), "credits_remaining": res.get("remaining"), "saved_to": env_path().name,
                "note": "Checked with The Odds API and saved on this computer. The next scan can be live."}

    @app.route("POST", "/api/key/clear")
    def clear_key(params, q, body):
        """Remove the saved Odds API key from .env on this computer and from this running app. The desk goes back to demo
        data. Nothing recorded is touched, and the provider is not contacted."""
        try:
            write_env(env_path(), "")
        except OSError as e:
            raise HTTPError(500, f"The settings file could not be written ({e.__class__.__name__}). The key is still saved.")
        os.environ["ODDS_API_KEY"] = ""
        app.settings.odds_api_key = ""
        return {"ok": True, "live_possible": app.settings.live_possible, "mode": app.settings.mode(),
                "note": "The key was removed from this computer. Scans use demo data until a key is saved again."}
