"""
The local dashboard server. Runs on your machine only (127.0.0.1), on the
Python standard library (no web framework, no compiled dependencies).

Endpoints (all JSON unless noted):
  GET  / and /desk             the local desk    GET /static/...   assets
  GET  /landing                the landing page: synthetic demo, planned prices, no checkout
  GET  /sign-in                no account provider: the page does not start a session
  GET  /privacy /terms /risk /security    notices for the local desk
  GET  /api/status            mode, last scan, credits, ledger summary, user settings
  GET  /api/health            provider coverage, data ages, last settlement, request stats
  POST /api/scan              run a scan now (?sports=mlb,nfl&mode=demo|live&alert=1). Live without a key is a 400, never a silent demo.
  POST /api/settle            explicit settlement job (ledger close/result grading, decisions, journal)
  GET  /api/board             latest Opportunities board (decision snapshots)
  GET  /api/pinnacle          ranked Pinnacle movement signals
  GET  /api/events            every game from the latest scan (compact)
  GET  /api/event/{id}        one game, everything
  GET  /api/pricepath/{id}    one selection's recorded quotes, no-vig benchmark and forecasts (the Research chart)
  GET  /api/panel             one selection's contract panel: verdict, devig range, venue ladder, price steps, movement, book walk (?selection_key=&venue=)
  GET  /api/research-results  the research folder's result files in the data folder (CLV over time with its interval, the reliability table)
  GET  /api/arbs              arbitrage opportunities
  GET  /api/ledger            reliability report (?sport&environment)
  GET  /api/decisions         immutable decision snapshots (?environment&sport&limit)
  GET  /api/performance       cohort report: recommendations / paper (ledger) / actual (journal) in separate scopes
  GET  /api/stats/{sport}     stat catalog
  POST /api/backtest          replay + grade (?hours&sport)
  POST /api/alert-test
  GET/POST /api/settings      bankroll, unit size, monthly goal, my sportsbooks, beginner mode, exposure limits
  GET  /api/books             bookmaker directory (for the "my sportsbooks" picker)
  GET  /api/journal           cohort: entries + summary + curve + calendar + breakdown (?sport&environment&since&until&market&year&month)
  POST /api/journal           log a bet (validated; odds required)   POST /api/journal/{id}/settle   WIN/LOSS/PUSH/VOID
  PATCH/DELETE /api/journal/{id}   (every change is appended to the corrections log)
  GET  /api/journal/{id}/corrections     GET /api/journal/export.csv (same cohort filters)
  GET  /api/team/{sport}/{team}?event=   team windows (L10/L20/L50/H2H), players, pitcher patterns
  GET  /api/player/{sport}/{team}/{player}?stat&line&window&event=   one player's stat windows + per-game bars
  GET  /api/zones/{sport}/{team}/{player}   strike-zone heat maps (MLB)
  GET/POST /api/props/{event_id}
  GET  /api/logos?sport=      crest URLs (provider CDN) with monogram fallbacks
  POST /api/shutdown          stop the server (used by the desktop launcher's Quit button)
"""
from __future__ import annotations

import json
import logging
import math
import mimetypes
import re
import secrets
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import __product__, __version__
from ..config import ROOT, Settings
from ..data.store import Store
from ..journal import Journal, ValidationError

log = logging.getLogger("iridium.dashboard")
STATIC = Path(__file__).parent / "static"
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff", ".json": "application/json", ".txt": "text/plain; charset=utf-8", ".webmanifest": "application/manifest+json", ".mp4": "video/mp4"}


class HTTPError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def finite(o: Any) -> Any:
    """JSON has no Infinity and no NaN: a browser refuses the WHOLE response if one is in it, and the page shows nothing new.
    (A prediction-market price with no published size has an unbounded "available" amount, which is how one got onto the board.)
    A number that is unbounded or undefined is sent as null, which every screen already reads as "not known"."""
    if isinstance(o, float):
        return o if o == o and o not in (float("inf"), float("-inf")) else None
    if isinstance(o, dict):
        return {k: finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [finite(v) for v in o]
    return o


class Response:
    """What a handler returns: JSON by default, or raw bytes with a content type."""
    def __init__(self, payload: Any = None, status: int = 200, content_type: str = "application/json", raw: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None):
        self.payload, self.status, self.content_type, self.raw, self.headers = payload, status, content_type, raw, headers or {}

    def body(self) -> bytes:
        if self.raw is not None:
            return self.raw
        try:
            return json.dumps(self.payload, default=str, allow_nan=False).encode("utf-8")
        except ValueError:                                  # an Infinity or NaN somewhere in the payload
            return json.dumps(finite(self.payload), default=str).encode("utf-8")


Handler = Callable[..., Any]


class App:
    """A tiny router: (method, path pattern) -> handler(params, query, body)."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.routes: List[Tuple[str, re.Pattern, Handler]] = []
        self.store = Store(settings.db_path)
        self.journal = Journal(self.store)
        self.state: Dict[str, Any] = {"last": None, "running": False, "lock": threading.Lock(), "errors": [], "shutdown": None}
        self._once: Dict[str, Tuple[float, Response]] = {}      # Idempotency-Key -> (when, first answer)
        self._once_lock = threading.Lock()
        self.last_request: float = time.time()     # the desktop launcher's idle watchdog reads this
        # Every request must come from this machine's browser: the server binds to loopback, checks Host and Origin, and every
        # mutation (scan, settle, journal, settings, props, shutdown) must carry the per-process token the page was served with.
        self.token: str = secrets.token_urlsafe(24)
        raw = self.store.meta_get("last_scan_json")
        if raw:
            try:
                self.state["last"] = json.loads(raw)
            except json.JSONDecodeError:
                pass
        register_routes(self)

    def route(self, method: str, pattern: str):
        # {rid} and {wid} are record numbers: anything that is not digits is simply not a route (404), never a failed int()
        rx = re.compile("^" + re.sub(r"\{(\w+)\}", lambda m: f"(?P<{m.group(1)}>" + (r"\d{1,12}" if m.group(1) in ("rid", "wid") else "[^/]+") + ")", pattern) + "$")

        def deco(fn: Handler) -> Handler:
            self.routes.append((method.upper(), rx, fn))
            return fn
        return deco

    def dispatch(self, method: str, path: str, query: Dict[str, Any], body: Any) -> Response:
        method = method.upper()
        for m, rx, fn in self.routes:
            mt = rx.match(path)
            if mt and m == method:
                params = {k: urllib.parse.unquote(v) for k, v in mt.groupdict().items()}
                try:
                    out = fn(params, query, body)
                except HTTPError as e:
                    return Response({"detail": e.detail}, e.status)
                except ValidationError as e:
                    return Response({"detail": str(e)}, 400)
                except KeyError:
                    return Response({"detail": "not found"}, 404)
                except Exception as e:  # keep stack traces out of the interface, log them here
                    log.exception("handler failed: %s %s", method, path)
                    return Response({"detail": "Something went wrong on this computer. The details are in the app's log, not in this answer."}, 500)
                return out if isinstance(out, Response) else Response(out)
        if any(rx.match(path) for _m, rx, _f in self.routes):
            return Response({"detail": "method not allowed"}, 405)
        return Response({"detail": "not found"}, 404)

    # ------------------------------------------------------------------ helpers used by routes
    def refresh_last(self) -> None:
        """Pick up scans run from the command line / Task Scheduler while the dashboard is open (published atomically)."""
        stamp = self.store.meta_get("last_scan")
        if stamp and (not self.state["last"] or self.state["last"].get("finished") != stamp):
            raw = self.store.meta_get("last_scan_json")
            if raw:
                try:
                    self.state["last"] = json.loads(raw)
                except json.JSONDecodeError:
                    pass

    def need_last(self) -> Dict[str, Any]:
        self.refresh_last()
        if not self.state["last"]:
            raise HTTPError(404, "No scan yet. Press Scan to load today's games.")
        from ..fixtures import merge_into
        return merge_into(self.state["last"], self.store) or self.state["last"]      # loaded fixture games join the slate, labelled; the scan record is unchanged

    def environment(self, query: Dict[str, Any]) -> str:
        env = (query.get("environment") or "").lower()
        if env in ("live", "demo", "replay", "paper"):
            return env
        last = self.state.get("last") or {}
        return last.get("environment") or last.get("mode") or self.settings.mode()

    def client(self) -> "TestClient":
        return TestClient(self)

    LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}

    def authorize(self, method: str, path: str, headers: Dict[str, str]) -> Optional[Response]:
        """None when the request may proceed, else the refusal. Host and Origin must name this machine; mutations need the token."""
        allow_remote = bool(getattr(self.settings, "allow_remote", False))
        host = (headers.get("host") or "").strip()
        hostname = host.rsplit(":", 1)[0] if (host.count(":") == 1 or host.startswith("[")) else host
        if host.startswith("["):
            hostname = host.split("]")[0] + "]"
        if not allow_remote and hostname.lower() not in self.LOOPBACK:
            return Response({"detail": "Iridium only answers its own machine (Host header is not loopback)."}, 403)
        origin = (headers.get("origin") or "").strip()
        if origin and not allow_remote:
            o = urllib.parse.urlsplit(origin)
            if (o.hostname or "").lower() not in {"127.0.0.1", "localhost", "::1"}:
                return Response({"detail": "cross-origin requests are refused"}, 403)
        site = (headers.get("sec-fetch-site") or "").strip().lower()
        if path.startswith("/api/") and site not in ("", "same-origin", "none") and not allow_remote:
            # A browser says where a request came from. Another site's page (an <img>, a hidden form) can make a GET that
            # carries a loopback Host and no Origin; its answer stays unreadable, but the request itself would still run.
            return Response({"detail": "cross-site requests are refused"}, 403)
        if method in ("POST", "PATCH", "DELETE", "PUT") and path.startswith("/api/"):
            tok = headers.get("x-iridium-token") or ""
            if not secrets.compare_digest(tok.encode("utf-8", "replace"), self.token.encode("utf-8")):
                return Response({"detail": "missing or invalid session token; reload the Iridium page"}, 403)
        return None

    def auto_refresh_once(self) -> Dict[str, Any]:
        """One budgeted refresh: re-scan only the leagues with games starting inside the horizon, in the last scan's mode,
        when nothing else is running and enough credits remain. Alerts go out on eligibility transitions."""
        from ..engine import scan as scan_mod
        from ..models import parse_iso, utcnow
        from ..alerts.push import Notifier
        self.refresh_last()
        last = self.state.get("last") or {}
        if not last or self.state["running"]:
            return {"ran": False, "why": "no scan yet" if not last else "a scan is running"}
        mode = last.get("mode") or self.settings.mode()
        horizon = utcnow().timestamp() + 3600 * float(self.settings.auto_horizon_hours)
        sports = sorted({e["event"]["sport"] for e in last.get("events", []) if parse_iso(e["event"]["commence"]).timestamp() <= horizon and parse_iso(e["event"]["commence"]) > utcnow()})
        if not sports:
            return {"ran": False, "why": "no games inside the horizon"}
        if mode == "live":
            est = scan_mod.estimate_credits(scan_mod.apply_user_settings(self.settings, self.store), self.store, sports, mode)
            if not est["allowed"]:
                return {"ran": False, "why": f"the refresh needs about {est['total']} credits; {est['remaining']} remain and the reserve is {est['reserve']:g}", "estimate": est}
        with self.state["lock"]:
            self.state["running"] = True
            try:
                res = scan_mod.run_scan(self.settings, self.store, sports, mode) if mode == "live" else scan_mod.run_scan(self.settings, self.store, sports, mode, provider=scan_mod.make_provider("demo", self.store, self.settings))
                self.state["last"] = res.to_dict()
                alerts = Notifier(self.settings, self.store).alert_board(res.board.eligible, res.board.picks, res.ticket_stakes)
                from ..engine import watch as watch_mod
                watches = watch_mod.check(self.store, self.state["last"], self.settings, notify=True, user=self.journal.settings())
                from ..engine import maker_guards as guards_mod
                guards = guards_mod.evaluate_guards(self.store, self.settings, notify=True)
            finally:
                self.state["running"] = False
        return {"ran": True, "sports": sports, "mode": mode, "alerts": alerts, "watches": watches, "maker_guards": guards, "finished": res.finished.isoformat()}

    def start_automation(self) -> None:
        every = float(getattr(self.settings, "auto_rescan_min", 0) or 0)
        if every <= 0:
            return

        def loop():
            while not self.state.get("shutdown"):
                time.sleep(every * 60)
                try:
                    r = self.auto_refresh_once()
                    log.info("auto refresh: %s", r)
                except Exception as e:
                    log.warning("auto refresh failed: %s", e)
        threading.Thread(target=loop, name="iridium-auto", daemon=True).start()

    def start_prop_automation(self) -> None:
        """Budgeted prop sweeps every PROP_SWEEP_MIN minutes. Off unless PROP_DAILY_CREDITS is set; never past the budget or the reserve."""
        every = float(getattr(self.settings, "prop_sweep_min", 0) or 0)
        if every <= 0 or float(getattr(self.settings, "prop_daily_credits", 0) or 0) <= 0:
            return

        def loop():
            from ..engine import proppipe
            while not self.state.get("shutdown"):
                time.sleep(every * 60)
                try:
                    log.info("prop sweep: %s", proppipe.auto_sweep(self.store, self.settings))
                except Exception as e:
                    log.warning("prop sweep failed: %s", e)
        threading.Thread(target=loop, name="iridium-props", daemon=True).start()

    def serve(self, host: str, port: int) -> ThreadingHTTPServer:
        app = self
        if host not in ("127.0.0.1", "localhost", "::1") and not getattr(self.settings, "allow_remote", False):
            log.warning("IRIDIUM_HOST=%s ignored: the desktop build listens on 127.0.0.1 only (set IRIDIUM_ALLOW_REMOTE=1 to override)", host)
            host = "127.0.0.1"
        self.start_automation()
        try:                                                # the Kalshi order-book logger: its own thread and file; it can never stop the dashboard
            from ..engine import orderbook
            orderbook.start_background(self.settings)
        except Exception as e:                              # noqa: BLE001
            log.warning("order-book logger not started: %s", e)
        self.start_prop_automation()

        class H(BaseHTTPRequestHandler):
            server_version = __product__
            sys_version = ""                    # the Server header names the app, not its version or the Python under it
            timeout = 30                        # a caller that announces a body and never sends it is dropped, not kept on a thread forever

            def send_error(self, code, message=None, explain=None):
                """The standard library's own refusals (a malformed request line, an unsupported method) carry the same headers as every other answer."""
                self.close_connection = True
                if not getattr(self, "command", None):
                    self.command = "GET"
                if not getattr(self, "request_version", None):
                    self.request_version = "HTTP/1.0"
                try:
                    self._send(Response({"detail": str(message or "bad request")[:120]}, int(code)))
                except OSError:
                    pass

            def log_message(self, format, *args):   # quiet
                log.debug(format, *args)

            def _send(self, resp: Response) -> None:
                body = resp.body()
                status, total = resp.status, len(body)
                video = resp.content_type.startswith("video/")
                span = byte_range(self.headers.get("Range"), total) if video and status == 200 else None
                if span:                                    # Safari plays a video only from a server that answers byte ranges
                    status, body = 206, body[span[0]:span[1] + 1]
                self.send_response(status)
                if video:
                    self.send_header("Accept-Ranges", "bytes")
                if span:
                    self.send_header("Content-Range", f"bytes {span[0]}-{span[1]}/{total}")
                self.send_header("Content-Type", resp.content_type)
                self.send_header("Content-Length", str(len(body)))
                private = resp.content_type.startswith(("text/html", "application/json", "text/csv"))
                self.send_header("Cache-Control", "no-store" if private else "no-cache")
                headers = {**HARDENING, **resp.headers}
                if resp.content_type.startswith("text/html"):
                    headers.setdefault("Content-Security-Policy", csp_for(app.settings))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _handle(self):
                u = urllib.parse.urlsplit(self.path)
                query = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
                # Who is asking is settled BEFORE a byte of the body is read: a refused caller cannot make the server wait for, or hold, its upload.
                refused = app.authorize(self.command, u.path, {k.lower(): v for k, v in self.headers.items()})
                if refused:
                    self.close_connection = True      # whatever body was announced is never parsed, so the connection is not reused
                    self._send(refused)
                    # The refusal is already sent. Closing with unread bytes makes Windows reset the connection, and the reset
                    # can beat the refusal to the caller. So the announced body is thrown away first: at most MAX_BODY bytes,
                    # for at most half a second, and never looked at.
                    try:
                        self.wfile.flush()
                        self.connection.settimeout(0.5)
                        self.rfile.read(max(0, min(int(self.headers.get("Content-Length") or 0), MAX_BODY)))
                    except (OSError, ValueError):
                        pass
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = -1
                if length < 0 or length > max_body(u.path):
                    self.close_connection = True
                    self._send(Response({"detail": "Content-Length must be a number" if length < 0 else f"request body is larger than {max_body(u.path)} bytes"}, 400 if length < 0 else 413))
                    return
                body = None
                if length:
                    raw = self.rfile.read(length)
                    try:
                        body = json.loads(raw.decode("utf-8")) if raw.strip() else None
                    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
                        self._send(Response({"detail": "body must be JSON"}, 400))
                        return
                app.last_request = time.time()
                resp = app.handle(self.command, u.path, query, body, idem=self.headers.get("Idempotency-Key"))
                self._send(resp)
                if u.path == "/api/shutdown" and resp.status == 200:
                    app.state["shutdown"] = time.time()
                    threading.Thread(target=self.server.shutdown, daemon=True).start()

            do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = do_HEAD = _handle

        class Server(ThreadingHTTPServer):
            # The standard library waits on 5 connections at most and Windows refuses the next one. A browser opens 6 at a
            # time, one per script, so a busy machine could refuse a script and the page never started.
            request_queue_size = 128

        srv = Server((host, port), H)
        srv.daemon_threads = True
        return srv

    def once(self, key: str, run: Callable[[], Response]) -> Response:
        """Run a creating request at most once per key: a repeat (a double click, a retry after a dropped connection) gets the
        first answer back instead of a second record. Refusals are not remembered, so a corrected retry goes through."""
        # ponytail: one lock and an in-memory table (last 256 keys, 24 h). Keys do not survive a restart; store them in the
        # database if a retry across a restart ever has to be caught.
        with self._once_lock:
            now = time.time()
            hit = self._once.get(key)
            if hit and now - hit[0] < 86400:
                first = hit[1]
                return Response(first.payload, first.status, first.content_type, first.raw, {**first.headers, "Idempotent-Replayed": "true"})
            resp = run()
            if resp.status < 400:
                self._once[key] = (now, resp)
                for old in sorted(self._once, key=lambda k: self._once[k][0])[:-256]:
                    del self._once[old]
            return resp

    def handle(self, method: str, path: str, query: Dict[str, Any], body: Any, idem: Optional[str] = None) -> Response:
        if body is not None and not isinstance(body, dict):
            return Response({"detail": "body must be a JSON object"}, 400)
        if method in ("GET", "HEAD") and path == "/favicon.ico":
            return static_file(STATIC / "iridium.ico")
        if method == "POST" and idem and path.startswith("/api/"):
            return self.once(f"{path}|{idem[:200]}", lambda: self.dispatch(method, path, query, body))
        if method in ("GET", "HEAD") and path in ("/", "/index.html", "/desk", "/desk/"):
            page = (STATIC / "index.html").read_text(encoding="utf-8").replace('<meta name="iridium-token" content="">', f'<meta name="iridium-token" content="{self.token}">', 1)
            return Response(raw=page.encode("utf-8"), content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        if method in ("GET", "HEAD") and path in ("/sign-in", "/sign-in/"):
            page = sign_in_page(self.settings, str(query.get("next") or ""))
            return Response(raw=page.encode("utf-8"), content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        notice = path[:-1] if path.endswith("/") and len(path) > 1 else path
        if method in ("GET", "HEAD") and notice in _NOTICES:
            title, paragraphs = _NOTICES[notice]
            return Response(raw=notice_document(title, paragraphs).encode("utf-8"), content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        if method in ("GET", "HEAD") and path in ("/landing", "/landing/"):
            return Response(raw=landing_page(self.settings).encode("utf-8"), content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        if method in ("GET", "HEAD") and path in ("/overview", "/overview/"):
            return Response(raw=overview_page(self.settings).encode("utf-8"), content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        if method in ("GET", "HEAD") and path.startswith("/static/"):
            target = static_target(STATIC, urllib.parse.unquote(path[len("/static/"):]))
            if target is None:
                return Response({"detail": "not found"}, 404)
            return static_file(target)
        resp = self.dispatch(method, path, query, body)
        if resp.status == 404 and method in ("GET", "HEAD") and not path.startswith("/api/"):
            page = notice_document("Page Not Found", ("There is no page at this address.", "The links above lead back to the desk and the landing page."))
            return Response(raw=page.encode("utf-8"), status=404, content_type=MIME[".html"], headers={"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        return resp


def overview_page(settings: Settings) -> str:
    """The investor overview, served apart from the workspace. Its one contact action is a mailto built from CONTACT_EMAIL; with no
    address configured the page says so instead of pretending to submit anything."""
    import html
    contact = (settings.contact_email or "").strip()
    subject = urllib.parse.quote(f"Iridium {__version__}: request access")
    action = (f'<a class="btn" href="mailto:{html.escape(contact)}?subject={subject}">Request access or a walkthrough</a><p class="fine">Opens your mail app addressed to {html.escape(contact)}. Nothing is sent until you send it.</p>'
              if contact else '<p class="fine">Contact: not configured for this build (CONTACT_EMAIL is empty). Ask the person who gave you this link.</p>')
    page = (STATIC / "overview.html").read_text(encoding="utf-8")
    return page.replace("{{VERSION}}", html.escape(__version__)).replace("{{CONTACT_ACTION}}", action)


def landing_page(settings: Settings) -> str:
    """The landing page. Like the overview, its one contact action is a mailto built from CONTACT_EMAIL, or a sentence saying
    there is none. It starts no session and takes no payment."""
    import html
    contact = (settings.contact_email or "").strip()
    subject = urllib.parse.quote("Claim Founder Beta Seat ($35/mo)", safe="()$/")
    to = urllib.parse.quote(contact, safe="@")
    mail = f"mailto:{html.escape(contact)}?subject={subject}"
    # the address is a mail link, and the same message can be started in Gmail or Outlook on the web
    action = (f'<a class="btn lp-big" href="{mail}">Claim Founder Seat</a>'
              f'<p class="lp-fine lp-copy">Or write to <a href="{mail}">{html.escape(contact)}</a>'
              f' · <a href="https://mail.google.com/mail/?view=cm&amp;to={to}&amp;su={subject}" target="_blank" rel="noopener noreferrer">Gmail</a>'
              f' · <a href="https://outlook.live.com/mail/0/deeplink/compose?to={to}&amp;subject={subject}" target="_blank" rel="noopener noreferrer">Outlook</a></p>'
              if contact else '<p class="lp-fine">Beta contact: not configured for this build (CONTACT_EMAIL is empty). Ask the person who gave you this link.</p>')
    page = (STATIC / "landing.html").read_text(encoding="utf-8")
    return page.replace("{{VERSION}}", html.escape(__version__)).replace("{{BETA_ACTION}}", action)


MAX_BODY = 1_000_000      # bytes; every request body is a small JSON document
AUTOPSY_MAX_BODY = 10_000_000     # except one: a trade-history export the user picked, sent as text to /api/autopsy/import


def max_body(path: str) -> int:
    """The largest body, in bytes, a request to `path` may carry."""
    return AUTOPSY_MAX_BODY if path == "/api/autopsy/import" else MAX_BODY
# Sent with every response. The API is for this page only: nothing else may embed it, sniff it into another type, or frame it.
HARDENING = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
             "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()"}
# The pages run only their own script files: no inline script at all (the intro's boot script is a file since the intro became a video). No eval,
# no plugin, no outside connection. Styles may be inline (templates carry style attributes) and images may come from https hosts
# (team crests) or data: (the tab icon).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self'; media-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

# A return path is one of these, or it is dropped. Nothing with a scheme, a host, or an encoding is a destination.
_NEXT = {"/": "/", "/desk": "/desk", "/desk/": "/desk"}


def internal_destination(raw: object) -> Optional[str]:
    """A same-app path the sign-in page may link to, or None. Query strings are not trusted."""
    if not isinstance(raw, str) or not raw or len(raw) > 64:
        return None
    if raw.startswith("//") or "%" in raw or "\\" in raw or any(ord(c) < 32 or c in " @" for c in raw):
        return None
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme or parts.netloc or parts.query or parts.fragment:
        return None
    return _NEXT.get(parts.path)


def sign_in_page(settings: Settings, nxt: str) -> str:
    """The local sign-in document. It never starts a session and never echoes an untrusted destination."""
    import html
    page = (STATIC / "sign-in.html").read_text(encoding="utf-8")
    dest = internal_destination(nxt)
    cont = f'<p><a class="btn sm" href="{html.escape(dest, quote=True)}">Continue</a></p>' if dest else ""
    remote = ('<p class="errbox" role="alert">Remote access is switched on for this process, and there is still no account check. '
              'Do not put this process on a network.</p>' if getattr(settings, "allow_remote", False) else "")
    return page.replace("<!-- CONTINUE -->", cont, 1).replace("<!-- REMOTE -->", remote, 1)


_UPDATED = "Last updated 8 December 2026."
_NOTICES = {
    "/privacy": ("Privacy", (
        _UPDATED,
        "This notice covers the Iridium desk running on this computer.",
        "The desk stores the operator's research records in a SQLite file in the data directory configured for this process. There is one store. There are no accounts, so this process cannot export or delete another person's data.",
        "Provider credentials stay on this machine. Reads of the desk are checked so those credentials are not included in a response. This page does not repeat them.",
        "The desk does not collect a date of birth, an identity document, a precise location, or a payment card. It loads no analytics and sets no cookies.",
        "Deleting the data directory removes the live file. A backup the operator already made is not erased by that. This desk has no hosted account whose backups could be promised gone.",
        "The public website is a separate surface with its own notice. This process receives nothing from it.",
    )),
    "/terms": ("Terms", (
        _UPDATED,
        "Iridium compares sports prices and keeps a record. It does not place a bet or a trade, hold funds, or connect to a brokerage or sportsbook account.",
        "Iridium is an informational market-analytics tool. Nothing in it is financial, investment, or legal advice, and nothing in it promises profit, a hit rate, or a result.",
        "Demo mode is labeled demo. Its prices are sample data. A paper record is the operator's note, not a brokerage statement.",
        "Iridium is intended for adults. Any decision to place a bet or a trade is yours, made on a venue of your choosing and under that venue's own terms. You are responsible for following the law where you live.",
        "The beta is free. This build has no subscription and no payment form.",
    )),
    "/risk": ("Risk", (
        _UPDATED,
        "A price can be stale. The desk marks that. A fee or a size that is unknown stays unknown and is not treated as zero.",
        "A calculation against a no-vig reference is not a promise that the price can be traded, and a past record is not a forecast.",
        "Betting and trading event contracts can lose money. If gambling is causing you harm, the National Problem Gambling Helpline, operated by the National Council on Problem Gambling, takes calls and texts at 1-800-MY-RESET.",
    )),
    "/security": ("Security", (
        _UPDATED,
        "This desk listens on the local machine, checks the Host and Origin headers, and requires the per-process token on every change. That token is not an account password.",
        "Public sign-in is not configured. Opening this page does not authenticate anyone.",
        "Report a problem to the contact address shown on the landing page. There is no separate security mailbox and no bug bounty in this build.",
        "Iridium holds no security certification and has not had an independent penetration test.",
    )),
}


def csp_for(settings: Any) -> str:
    """The page policy for this build. Only the owner's personal mode shows team crests from https hosts; a commercial
    build shows monograms, so its pages may load images from this app and nowhere else."""
    return CSP if getattr(settings, "license_mode", "commercial") == "personal" else CSP.replace(" data: https:;", " data:;")


def notice_document(title: str, paragraphs: tuple) -> str:
    import html
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)
    nav = "".join(f'<a href="{html.escape(href)}">{html.escape(label)}</a> ' for href, label in (
        ("/landing", "Home"), ("/", "Desk"), ("/sign-in", "Sign In"), ("/privacy", "Privacy"), ("/terms", "Terms"), ("/risk", "Risk"), ("/security", "Security")))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="description" content="Iridium: {html.escape(title)}. An informational market-analytics tool; it places no trades.">
<title>{html.escape(title)} · Iridium</title><link rel="icon" href="/static/iridium.ico"><link rel="stylesheet" href="/static/css/app.css">
<style>.gate{{min-height:100vh;display:flex;justify-content:center;padding:32px 16px 64px}}.gate .card{{width:min(680px,100%);padding:28px 24px}}.gate h1{{margin:0 0 12px}}.gate p{{margin:0 0 12px}}.gate nav{{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0 0 16px}}.gate nav a{{display:inline-flex;align-items:center;min-height:24px}}@media (pointer:coarse){{.gate nav a{{min-height:44px;min-width:44px}}}}@keyframes gate-rise{{from{{opacity:0;transform:translate3d(0,16px,0)}}}}@media (prefers-reduced-motion:no-preference){{.gate .card,.gate .card>*{{animation:gate-rise .55s cubic-bezier(.22,1,.36,1) both}}.gate .card>:nth-child(2){{animation-delay:70ms}}.gate .card>:nth-child(3){{animation-delay:140ms}}.gate .card>:nth-child(4){{animation-delay:210ms}}.gate .card>:nth-child(5){{animation-delay:280ms}}.gate .card>:nth-child(6){{animation-delay:350ms}}.gate .card>:nth-child(n+7){{animation-delay:420ms}}}}</style>
</head><body><main class="gate"><article class="card"><nav aria-label="Documents">{nav}</nav><h1>{html.escape(title)}</h1>{body}</article></main></body></html>"""


def static_target(root: Path, rel: str) -> Optional[Path]:
    """The file `rel` names inside `root`, or None. Inside means inside: a path that climbs out, an absolute or drive path, or a
    sibling folder whose name merely begins with the root's name is refused (a text prefix test would let that last one through)."""
    try:
        base = root.resolve()
        target = (base / rel).resolve()
        if target == base or not target.is_relative_to(base) or not target.is_file():
            return None
        return target
    except (OSError, ValueError):      # a NUL byte, a reserved device name, a path too long
        return None


def byte_range(header: Optional[str], total: int) -> Optional[Tuple[int, int]]:
    """The first and last byte a `Range: bytes=a-b` header asks for, or None when it asks for nothing this file can give
    (then the whole file is sent, which the HTTP rules allow). One range only; `a-`, `a-b` and `-n` (the last n bytes)."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (header or "").strip())
    if not m or total <= 0 or (m.group(1) == "" and m.group(2) == ""):
        return None
    if m.group(1) == "":
        n = int(m.group(2))
        return (max(0, total - n), total - 1) if n > 0 else None
    a, b = int(m.group(1)), (int(m.group(2)) if m.group(2) else total - 1)
    return (a, min(b, total - 1)) if a <= b and a < total else None


def static_file(path: Path) -> Response:
    ct = MIME.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return Response(raw=path.read_bytes(), content_type=ct)


class TestClient:
    """Minimal in-process client for tests (no sockets)."""

    class R:
        def __init__(self, resp: Response):
            self.status_code = resp.status
            self._resp = resp

        def json(self):
            if self._resp.raw is not None:
                return json.loads(self._resp.raw.decode("utf-8"))
            return json.loads(json.dumps(self._resp.payload, default=str))

        @property
        def text(self) -> str:
            return self._resp.body().decode("utf-8")

    def __init__(self, app: App):
        self.app = app

    def _call(self, method: str, url: str, json_body: Any = None):
        u = urllib.parse.urlsplit(url)
        query = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        return TestClient.R(self.app.handle(method, u.path, query, json_body))

    def get(self, url: str):
        return self._call("GET", url)

    def post(self, url: str, json: Any = None):
        return self._call("POST", url, json)

    def patch(self, url: str, json: Any = None):
        return self._call("PATCH", url, json)

    def delete(self, url: str):
        return self._call("DELETE", url)


# ====================================================================== routes
def register_routes(app: App) -> None:
    settings, store, journal, state = app.settings, app.store, app.journal, app.state

    def qint(q: Dict[str, Any], k: str) -> Optional[int]:
        v = q.get(k)
        try:
            return int(v) if v not in (None, "") else None
        except ValueError:
            raise HTTPError(400, f"{k} must be an integer")

    def qfloat(q: Dict[str, Any], k: str) -> Optional[float]:
        v = q.get(k)
        try:
            return float(v) if v not in (None, "") else None
        except ValueError:
            raise HTTPError(400, f"{k} must be a number")

    @app.route("GET", "/api/status")
    def status(params, q, body):
        from .. import sports as sports_mod
        from ..engine import presentation as presentation_mod
        from ..config import ALL_SPORTS
        from ..engine import ticket as ticket_mod
        from ..engine.settle import last_settlement
        from ..signals.ledger import Ledger
        app.refresh_last()
        last = state["last"]
        user = journal.settings()
        env = app.environment(q)
        out = {
            "product": __product__, "version": __version__, "app_dir": str(ROOT.resolve()),
            "mode": settings.mode(), "environment": env, "live_possible": settings.live_possible,
            "sports": settings.sports, "all_sports": [{"key": k, "name": sports_mod.get(k).name} for k in ALL_SPORTS],
            "venues": settings.venues, "bankroll": user.get("bankroll", settings.bankroll), "kelly_fraction": settings.kelly_fraction, "max_stake_pct": settings.max_stake_pct,
            "devig_method": settings.devig_method, "last_scan": last["finished"] if last else None, "last_mode": last.get("mode") if last else None,
            "last_sports": last["sports"] if last else [], "last_user": (last.get("user") if last else None), "scan_id": (last.get("scan_id") if last else None),
            "credits_remaining": store.meta_get("odds_api_remaining"), "db": store.stats(), "ledger": Ledger(store, env).overall(), "running": state["running"],
            "tiers": {"A": [settings.tier_a_confluence, settings.tier_a_min_ev], "B": [settings.tier_b_confluence, settings.tier_b_min_ev, settings.tier_b_min_psr]},
            "balance": ticket_mod.balance(store, settings, env),
            "user": user, "journal": journal.summary(journal.entries(limit=None, environment=env)).to_dict(), "last_settlement": last_settlement(store, env),
            "quote_policy": {"stale_min": settings.quote_stale_min, "expire_min": settings.quote_expire_min, "close_window_min": settings.close_window_min,
                             "note": "base limits; halved for prediction markets and in the last two hours before the start, doubled a day out; a stale, expired, unverified or suspended price never carries a stake"},
            "schema_version": store.schema_version(),
            "automation": {"rescan_min": float(settings.auto_rescan_min or 0), "enabled": float(settings.auto_rescan_min or 0) > 0, "horizon_hours": settings.auto_horizon_hours, "credits_reserve": getattr(settings, "credits_reserve", None)},
            "analyst_external": bool(settings.anthropic_api_key) and __import__("iridium.data.sources", fromlist=["allowed"]).allowed("analyst", settings), "contact_configured": bool((settings.contact_email or "").strip()),
            "presentation": presentation_mod.status(store), "watches_active": int(store.query("SELECT COUNT(*) FROM watches WHERE status='active' AND environment=?", (env,))[0][0]),
        }
        from .. import newuser
        out.update(newuser.status_extra(app))                       # the new-user round's fields (iridium/newuser)
        from .. import features
        out.update(features.status_extra(app))                      # the improvement round's fields (iridium/features)
        return out

    @app.route("GET", "/api/health")
    def health(params, q, body):
        from ..engine.settle import last_settlement
        from ..models import parse_iso, utcnow
        app.refresh_last()
        last = state["last"] or {}
        now = utcnow()
        ages = []
        for e in last.get("events", []):
            f = e.get("freshness") or {}
            if f.get("pinnacle_age_min") is not None:
                ages.append(f["pinnacle_age_min"])
        scans = [dict(r) for r in store.query("SELECT id, started, finished, environment, sports, n_events, n_signals, n_decisions, status, errors FROM scans ORDER BY id DESC LIMIT 5")]
        last_fin = parse_iso(last["finished"]) if last.get("finished") else None
        unresolved = None
        try:
            unresolved = json.loads(store.meta_get(f"settlement:{app.environment(q)}:unresolved") or "null")
        except json.JSONDecodeError:
            unresolved = None
        try:
            from ..engine import orderbook
            ob = orderbook.status(settings, now)
        except Exception as e:                              # noqa: BLE001
            ob = {"error": str(e)}
        return {
            "orderbook": ob,
            "ok": True, "ready": bool(last) and not state["running"], "now": now.isoformat(), "environment": last.get("environment"), "last_scan": last.get("finished"),
            "unresolved": unresolved, "credits": (last.get("data_health") or {}).get("credits"),
            "scan_age_min": (round((now - last_fin).total_seconds() / 60, 1) if last_fin else None),
            "sports": last.get("data_health", {}).get("sports", {}), "provider": last.get("data_health", {}).get("provider"),
            "pinnacle_quote_age_min": {"max": max(ages) if ages else None, "avg": (round(sum(ages) / len(ages), 1) if ages else None), "n": len(ages)},
            "stale_share": (round(sum(1 for a in ages if a > settings.quote_stale_min) / len(ages), 3) if ages else None),
            "errors": last.get("errors", []), "recent_scans": scans, "last_settlement": last_settlement(store), "db": store.stats(), "schema_version": store.schema_version(),
            "live_possible": settings.live_possible, "credits_remaining": store.meta_get("odds_api_remaining"),
            "props": __import__("iridium.features.props", fromlist=["health"]).health(store, settings),      # prop feed health: measured staleness, credits, dropped rows, unmatched players
        }

    # ---------------------------------------------------------------- settings / books
    @app.route("GET", "/api/settings")
    def get_settings(params, q, body):
        return journal.settings()

    @app.route("POST", "/api/settings")
    def post_settings(params, q, body):
        from ..engine.scan import apply_user_settings
        from ..models import utcnow
        body = body or {}
        was = apply_user_settings(settings, store).max_stake_pct
        try:
            cap = float(body.get("max_stake_pct") or 0)
        except (TypeError, ValueError):
            cap = 0.0                                               # not a number: save_settings ignores it
        raised = cap > max(0.05, was)
        if raised and body.get("cap_confirm") != "RAISE":
            raise HTTPError(400, "A max bet above 5% of bankroll needs the word RAISE typed beside it. Nothing was saved.")
        saved = journal.save_settings(body)
        if raised and saved["max_stake_pct"] == round(cap, 4):
            log_ = json.loads(store.meta_get("cap_log") or "[]")
            store.meta_set("cap_log", json.dumps(log_ + [{"at": utcnow().isoformat(), "from": was, "to": saved["max_stake_pct"]}]))
        return saved

    @app.route("GET", "/api/books")
    def books(params, q, body):
        from ..markets import book_directory
        seen = set()
        for e in (state["last"] or {}).get("events", []):
            for m in e.get("markets", {}).values():
                for sv in m.get("sides", {}).values():
                    for qq in sv.get("quotes", []):
                        seen.add(qq["book"])
        return {"directory": book_directory(), "seen_last_scan": sorted(seen), "my_books": journal.settings().get("my_books", [])}

    @app.route("GET", "/api/logos")
    def logos(params, q, body):
        # Monograms only. Team crests, league marks and sportsbook logos are never returned (Phase L).
        from ..data import logos as logos_mod
        sport = q.get("sport")
        out = {"leagues": {}, "league_candidates": logos_mod.league_logos(), "teams": {}}
        for e in (state["last"] or {}).get("events", []):
            sp = e["event"]["sport"]
            if sport and sp != sport:
                continue
            for team in (e["event"]["home"], e["event"]["away"]):
                out["teams"][f"{sp}|{team}"] = {"url": None, "urls": [], "monogram": logos_mod.monogram(team)}
        return out

    # ---------------------------------------------------------------- journal (one cohort function for everything)
    def cohort(q: Dict[str, Any], all_rows: bool = False) -> Dict[str, Any]:
        return journal.cohort(all_rows=all_rows, sport=q.get("sport") or None, environment=(q.get("environment") or app.environment(q)), since=q.get("since") or None,
                              until=q.get("until") or None, market=q.get("market") or None, year=qint(q, "year"), month=qint(q, "month"), basis=q.get("basis") or "placed")

    @app.route("GET", "/api/journal")
    def get_journal(params, q, body):
        return cohort(q)

    @app.route("GET", "/api/journal/export.csv")
    def export_journal(params, q, body):
        c = cohort(q, all_rows=True)                                # the file holds every row of the cohort, as its totals do
        return Response(raw=journal.export_csv(c["entries"]).encode("utf-8"), content_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=iridium-journal.csv"})

    def guard_entry(body: Dict[str, Any]) -> tuple:
        """(the environment a bet belongs to, its checked fields), by the journal's own rules."""
        v = journal.validate(body, float(journal.settings().get("unit_size") or 0) or 1.0)
        event = store.get_event(v["event_id"]) if v["event_id"] else None
        return (event.environment if event is not None else str(body.get("environment") or "live").lower()), v

    @app.route("POST", "/api/journal")
    def add_journal(params, q, body):
        """Write down a bet. One being placed now is read against Session Guard first: when it trips a rule the answer is 409 with the
        rules, and the same bet goes through once `guard_reason` says why. Both the rules and the reason are kept."""
        from ..engine import guard
        from ..engine.scan import apply_user_settings
        from ..models import utcnow
        body, now = body or {}, utcnow()
        env, v = guard_entry(body)
        new, tripped = guard.is_new_bet(body, env, now) and v["stake"] > 0, []
        if new:
            tripped = guard.check(store, apply_user_settings(settings, store), env, body, v["stake"], now)
            if tripped and not guard.typed(body.get("guard_reason")):
                return Response({"detail": f"Session Guard: {tripped[0]['text']} To record it anyway, type why.", "guard": tripped}, 409)
        row = journal.add(body)
        if new:
            guard.log(store, env, "took", [t["rule"] for t in tripped], str(body.get("guard_reason") or "") if tripped else "", v["stake"], guard.ticket_of(store, env, v["selection_key"]), row["id"])
        return {"ok": True, "entry": row, "summary": journal.summary(journal.entries(limit=None, environment=row.get("environment"))).to_dict()}

    @app.route("POST", "/api/journal/auto-settle")
    def auto_settle(params, q, body):
        return settle_job(params, q, body)

    @app.route("POST", "/api/settle")
    def settle_job(params, q, body):
        from ..engine.settle import settle_all
        env = app.environment(q)
        r = settle_all(store, settings, env, note="user")
        return {"ok": True, "environment": env, **r, "settled": r["journal_settled"], "summary": journal.summary(journal.entries(limit=None, environment=env)).to_dict()}

    @app.route("POST", "/api/journal/{rid}/settle")
    def settle_journal(params, q, body):
        rid = int(params["rid"])
        row = journal.settle(rid, str((body or {}).get("result", "")), (body or {}).get("profit"), by="user", note=str((body or {}).get("note") or ""))
        return {"ok": True, "entry": row}

    @app.route("PATCH", "/api/journal/{rid}")
    def patch_journal(params, q, body):
        return {"ok": True, "entry": journal.update(int(params["rid"]), body or {}, note=str((body or {}).get("note") or "edited"))}

    @app.route("DELETE", "/api/journal/{rid}")
    def delete_journal(params, q, body):
        journal.delete(int(params["rid"]))
        return {"ok": True}

    @app.route("GET", "/api/journal/{rid}/corrections")
    def journal_corrections(params, q, body):
        return {"corrections": journal.corrections(int(params["rid"]))}

    # ---------------------------------------------------------------- team / player stat windows
    def _find_profile(sport: str, team: str, event_id: Optional[str]):
        from ..stats.windows import profile_lookup
        return profile_lookup(store, settings, state["last"], sport, team, event_id)

    PROPS_EXPIRY_S = 12 * 3600

    def _props_cached(event_id: Optional[str]) -> Dict[str, Any]:
        """The props for a game with per-quote freshness computed now. Source of truth: the latest sweep in `prop_quotes`
        (engine/proppipe.py). A labelled fixture sample is the one exception: it is read from its own cache entry, never
        past its written expiry, and aged at its own as_of."""
        from ..engine import proppipe
        from ..models import utcnow
        from ..stats import props as props_mod
        if not event_id:
            return {}
        key = f"props:{event_id}"
        meta = store.cache_meta(key) or {}
        payload = store.cache_get(key, max_age_seconds=float(meta.get("expiry_seconds") or PROPS_EXPIRY_S)) or {}
        if payload.get("source") != "fixture":
            payload = proppipe.payload(store, event_id)
        if payload.get("markets"):
            from ..models import parse_iso
            # a fixture sample is aged at its own fixed as_of (reproducible); every other payload at the wall clock
            fixed = payload.get("as_of") if payload.get("source") == "fixture" else None
            now = parse_iso(fixed) if fixed else utcnow()
            payload["clock"] = {"basis": "sample as_of" if fixed else "now", "at": now.isoformat()}
            ev = store.get_event(event_id)
            mts = (ev.commence - now).total_seconds() / 60.0 if ev and ev.commence else None
            props_mod.annotate_freshness(payload["markets"], now, settings, mts)
            if payload.get("source") != "fixture":
                proppipe.add_fair_prices(payload["markets"], settings)          # PROP_PRICING=display only; never a stake
                payload["pricing"] = proppipe.pricing_mode(settings)
            payload.update({k: v for k, v in props_mod.summarize(payload["markets"]).items() if k not in payload})
        return payload

    def _props_summary(e: Dict[str, Any]) -> Dict[str, Any]:
        """The event's props summary, dropped once the cached props are past their expiry (so it never says loaded)."""
        summ = e.get("props") or {}
        if not summ:
            return {}
        if summ.get("source") != "fixture":
            from ..engine import proppipe
            return summ if proppipe.has_rows(store, e["event"]["id"]) else {}
        from ..models import parse_iso, utcnow
        meta = store.cache_meta(f"props:{e['event']['id']}")
        if not meta or not meta.get("fetched"):
            return {}
        age = (utcnow() - parse_iso(meta["fetched"])).total_seconds()
        return summ if age <= float(meta.get("expiry_seconds") or PROPS_EXPIRY_S) else {}

    @app.route("GET", "/api/team/{sport}/{team}")
    def team_stats(params, q, body):
        from ..stats import windows as win
        prof, opp, eid = _find_profile(params["sport"], params["team"], q.get("event") or None)
        if prof is None:
            raise HTTPError(404, "No profile for that team yet. Scan that league first.")
        rep = win.team_report(prof, opp, window=q.get("window") or "L25")
        rep["event_id"] = eid
        rep["props"] = {k: v for k, v in _props_cached(eid).items() if k != "markets"}
        meta = store.cache_meta(win.cache_key(params["sport"], prof.team, eid)) or {}
        rep["cache"] = {"fetched": meta.get("fetched"), "observed": meta.get("observed")}
        return rep

    @app.route("GET", "/api/player/{sport}/{team}/{player}")
    def player_stats(params, q, body):
        from ..stats import windows as win
        prof, opp, eid = _find_profile(params["sport"], params["team"], q.get("event") or None)
        if prof is None:
            raise HTTPError(404, "No profile for that team yet. Scan that league first.")
        cached = _props_cached(eid) or {}
        props = cached.get("markets") or {}
        rep = win.player_report(prof, opp, params["player"], q.get("stat") or None, qfloat(q, "line"), props=props, window=q.get("window") or "L10")
        if rep is None:
            raise HTTPError(404, "No game log for that player.")
        rep["event_id"] = eid
        ev = store.get_event(eid) if eid else None
        # the data label travels with every report: fixture (a published sample), demo (synthetic), live (a provider feed)
        label = "fixture" if (cached.get("source") == "fixture" or prof.source == "fixture") else ("demo" if (ev and ev.environment == "demo") or prof.source == "demo" else (ev.environment if ev else "unknown"))
        rep["data"] = {"label": label, "sample_version": cached.get("sample_version"), "prices_source": cached.get("source"), "logs_source": prof.source,
                       "environment": ev.environment if ev else None, "clock": cached.get("clock"), "fetched": cached.get("fetched"),
                       "superseded": [{k: s.get(k) for k in ("quote_id", "name", "side", "line", "american", "source_ts")} for s in cached.get("superseded") or []
                                      if s.get("player") == rep.get("player") and (rep.get("prop") or {}).get("market") == s.get("market")]}
        return rep

    @app.route("GET", "/api/player/{sport}/{team}/{player}/export.csv")
    def player_csv(params, q, body):
        import csv
        import io
        from ..stats import windows as win
        prof, opp, eid = _find_profile(params["sport"], params["team"], q.get("event") or None)
        if prof is None:
            raise HTTPError(404, "No profile for that team yet.")
        rep = win.player_report(prof, opp, params["player"], q.get("stat") or None, qfloat(q, "line"), props=(_props_cached(eid) or {}).get("markets") or {}, window=q.get("window") or "L10", )
        if rep is None:
            raise HTTPError(404, "No game log for that player.")
        buf = io.StringIO()
        from ..journal import csv_cell
        w = csv.writer(buf)
        w.writerow(["date", "opponent", "home", "value", "line", "hit", "push"])
        for b in rep["bars"]:
            w.writerow([csv_cell(x) for x in (b["date"], b["opponent"], b["home"], b["value"], b["line"], b["hit"], b["push"])])
        return Response(raw=buf.getvalue().encode("utf-8"), content_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=player-sample.csv"})

    @app.route("GET", "/api/zones/{sport}/{team}/{player}")
    def zones(params, q, body):
        """Strike-zone heat maps for a batter (and today's opposing starter) or a pitcher. MLB only."""
        from ..stats import zones as zones_mod
        if params["sport"] != "mlb":
            raise HTTPError(400, "Heat maps are an MLB feature.")
        prof, opp, eid = _find_profile("mlb", params["team"], q.get("event") or None)
        if prof is None:
            raise HTTPError(404, "No profile for that team yet. Scan MLB first.")
        player = params["player"]
        name = next((n for n in prof.player_logs if n.lower() == player.lower()), None) or player
        if name not in prof.player_logs and name != prof.starter:
            raise HTTPError(404, "No such player on that team.")
        demo = prof.source == "demo" or (state["last"] or {}).get("mode") == "demo"
        sav = None
        if not demo:
            from ..data import sources
            if not sources.allowed("savant", settings):
                raise HTTPError(404, sources.gate_reason("savant"))
            from ..data.savant import Savant
            sav = Savant(store=store)
        from datetime import date as _date

        def fetch(kind, pname, info, p):
            if demo:
                qv = float(p.stats.get("win_pct", 0.5)) - 0.5 if p else 0.0
                m = zones_mod.demo_batter(pname, qv * 4) if kind == "batter" else zones_mod.demo_pitcher(pname)
                meta = (info.meta or {}) if info else {}
                if meta.get("bats" if kind == "batter" else "throws"):
                    m["hand"] = meta["bats" if kind == "batter" else "throws"]
                return m
            mid = (info.meta or {}).get("mlbam_id") if info else None
            if not mid or sav is None:
                return None
            try:
                return sav.zone_map(int(mid), _date.today().year, kind)
            except Exception as e:
                log.warning("zone map failed %s: %s", pname, e)
                return None

        out = zones_mod.key_matchup(prof, opp, name, fetch)
        out["team"], out["opponent"], out["event_id"] = prof.team, (opp.team if opp else None), eid
        return out

    @app.route("GET", "/api/props/{event_id}")
    def get_props(params, q, body):
        from ..stats import props as props_mod
        from ..stats.windows import DEFAULT_PROP_MARKETS
        cached = _props_cached(params["event_id"])
        ev = store.get_event(params["event_id"])
        sport = ev.sport if ev else None
        from ..engine import propcredits as pc
        plan = pc.plan(settings, store, [ev], {ev.sport: DEFAULT_PROP_MARKETS.get(ev.sport, [])}, automated=False) if ev else {"estimate": 0}
        return {"event_id": params["event_id"], "sport": sport, "cached": bool(cached), "cost_estimate": plan["estimate"],
                "plan": {k: plan.get(k) for k in ("estimate", "allowed", "reason", "remaining", "reserve", "after", "regions")},
                "default_markets": DEFAULT_PROP_MARKETS.get(sport or "", []), "mode": settings.mode(), **cached}

    @app.route("POST", "/api/props/{event_id}")
    def fetch_props(params, q, body):
        """Fetch player props for one game. Live mode: planned first (engine/propcredits.py): markets x PROP_REGIONS credits, refused with
        the estimate (409) when it would cross CREDITS_RESERVE unless force=1. Demo: generated from the players' logs, no request."""
        from ..stats import props as props_mod
        from ..stats.windows import DEFAULT_PROP_MARKETS, profile_lookup
        from ..models import utcnow
        event_id = params["event_id"]
        ev = store.get_event(event_id)
        if not ev:
            raise HTTPError(404, "Unknown game. Scan first.")
        markets = q.get("markets")
        mk = [m.strip() for m in markets.split(",")] if markets else DEFAULT_PROP_MARKETS.get(ev.sport, [])
        if not mk:
            raise HTTPError(400, f"No player-prop markets are defined for {ev.sport}.")
        cur = _props_cached(event_id)
        if cur.get("source") == "fixture":
            # a fixture game's prices come only from its sample; never replace them with generated or live prices
            return {"event_id": event_id, "sport": ev.sport, "cached": True, **cur}
        from ..fixtures import fixture_events
        if any(c["event"]["id"] == event_id for c in fixture_events(store)):
            raise HTTPError(409, "This is a fixture game and its sample prices have expired from the cache. Load the sample again (see RUN.md); no other prices are generated for it.")
        home, _, _ = profile_lookup(store, settings, state["last"], ev.sport, ev.home, event_id)
        away, _, _ = profile_lookup(store, settings, state["last"], ev.sport, ev.away, event_id)
        if ev.environment == "demo" or not settings.live_possible:
            if home is None or away is None:
                raise HTTPError(404, "No profiles for that game. Scan first.")
            from ..engine import proppipe
            proppipe.demo_sweeps(store, settings, ev, home, away)
            payload = proppipe.payload(store, event_id)
        else:
            from ..data.odds_api import OddsAPI
            from ..engine import propcredits as pc
            api = OddsAPI(settings.odds_api_key, ",".join(pc.regions(settings)), ",".join(mk), store=store)
            force = q.get("force") in ("1", "true")
            plan = pc.plan(settings, store, [ev], {ev.sport: mk}, automated=False, force=force, include_dfs=bool(markets))
            if not plan["allowed"]:
                return Response({"detail": f"Props not fetched: {plan['reason']}.", "estimate": plan["estimate"], "plan": plan,
                                 "hint": "fetch fewer markets, or repeat with force=1 to go below the reserve knowingly"}, 409)
            out = pc.sweep(store, settings, [ev], api, {ev.sport: mk}, automated=False, force=force, fetch_only=True)
            if not out["payloads"]:
                raise HTTPError(502, "Props fetch failed: " + "; ".join(str(e.get("error")) for e in out["errors"])[:200])
            from ..engine import proppipe
            got = out["payloads"][0]
            ing = proppipe.ingest(store, settings, ev, got["data"] or {}, got["captured"], out["sweep_id"])
            try:      # the owner's machine only (LICENSE_MODE=personal): Kalshi's own prop contracts for this game
                ing["kalshi"] = proppipe.fetch_kalshi_props(store, settings, ev, got["captured"], out["sweep_id"])
            except Exception as e:
                log.info("kalshi props not read for %s: %s", ev.label(), e)
            payload = proppipe.payload(store, event_id) or props_mod.props_payload({}, "live", 0, fetched=got["captured"])
            payload["cost"] = got["actual"]
            payload["credits_remaining"] = api.remaining
            payload["credits"] = {"estimated": got["estimated"], "actual": got["actual"]}
            payload["ingest"] = {k: ing[k] for k in ("rows", "dropped", "unbound")}
        summary_keys = ("source", "fetched", "rows", "market_keys", "source_oldest", "source_newest", "quotes_without_source")
        for e in (state["last"] or {}).get("events", []):
            if e["event"]["id"] == event_id:
                e["props"] = {k: payload.get(k) for k in summary_keys}
        return {"event_id": event_id, "sport": ev.sport, "cached": True, **payload, **_props_cached(event_id)}

    @app.route("GET", "/api/props/{event_id}/history")
    def props_history(params, q, body):
        """One player's line in one market: the opening quote, then every change, per book (engine/proppipe.history)."""
        from ..engine import proppipe
        if not q.get("player_id") or not q.get("market_key"):
            raise HTTPError(400, "player_id and market_key are required")
        return proppipe.history(store, params["event_id"], str(q["player_id"]), str(q["market_key"]))

    # ---------------------------------------------------------------- scan
    @app.route("POST", "/api/scan")
    def scan(params, q, body):
        from ..alerts.push import Notifier
        from ..engine import scan as scan_mod
        from ..engine import watch as watch_mod
        if state["running"]:
            raise HTTPError(409, "A scan is already running.")
        with state["lock"]:
            state["running"] = True
            try:
                sp = [x.strip() for x in q["sports"].split(",")] if q.get("sports") else settings.sports
                md = q.get("mode") or settings.mode()
                if md not in ("demo", "live"):
                    raise HTTPError(400, "mode must be demo or live")
                if md == "live" and not settings.live_possible:
                    raise HTTPError(400, "Live mode needs ODDS_API_KEY in .env. Pick demo mode explicitly to use synthetic data.")
                if md == "demo":
                    prov = scan_mod.make_provider("demo", store, settings)
                    if not store.events(environment="demo"):
                        # a demo needs a graded past: seed finished games and grade their signals, so the hit-rate tracker has something honest to show
                        prov.seed_history(sp, per_sport=10)
                        from ..engine import backtest as bt
                        bt.run(store, settings, hours_before=0.25, environment="demo", run_id="demo")    # the seeded past is part of the demo's own synthetic record
                    res = scan_mod.run_scan(settings, store, sp, md, provider=prov)
                else:
                    try:
                        res = scan_mod.run_scan(settings, store, sp, md, enforce_reserve=q.get("force") not in ("1", "true"))
                    except scan_mod.CreditsReserve as e:
                        return Response({"detail": str(e), "estimate": e.estimate, "hint": "narrow the scan scope, raise the reserve knowingly with force=1, or wait for the quota to renew"}, 409)
                d = res.to_dict()
                state["last"] = d
                state["errors"] = res.errors
                alerts = Notifier(settings, store).alert_board(res.board.eligible, res.board.picks, res.ticket_stakes) if q.get("alert") in ("1", "true") else None
                watches = watch_mod.check(store, d, settings, notify=q.get("alert") in ("1", "true"), user=journal.settings())
                from ..engine import maker_guards as guards_mod
                guards = guards_mod.evaluate_guards(store, settings, notify=q.get("alert") in ("1", "true"))     # resting bids the user asked to have watched
                return {"ok": True, "scan_id": res.scan_id, "environment": md, "n_events": len(res.events), "n_signals": len(res.signals), "board": d["board"]["tier_counts"],
                        "eligibility": d["board"]["eligibility_counts"], "errors": res.errors, "alerts": alerts, "watches": watches, "credits_remaining": res.credits_remaining, "settlement": res.settlement,
                        "maker_guards": guards}
            finally:
                state["running"] = False

    @app.route("GET", "/api/scan/estimate")
    def scan_estimate(params, q, body):
        """What the next scan would cost in Odds API credits, and whether it clears the reserve (no request is made)."""
        from ..engine import scan as scan_mod
        sp = [x.strip() for x in q["sports"].split(",")] if q.get("sports") else settings.sports
        return scan_mod.estimate_credits(scan_mod.apply_user_settings(settings, store), store, sp, q.get("mode") or settings.mode())

    @app.route("GET", "/api/diagnostics")
    def diagnostics(params, q, body):
        """Sanitized diagnostics for a feedback report: credentials redacted, bankroll and stakes omitted. Nothing is sent."""
        from ..engine import diagnostics as diag
        app.refresh_last()
        return diag.bundle(store, settings, state.get("last") or {}, state)

    @app.route("GET", "/api/feedback")
    def feedback(params, q, body):
        """Where to send feedback and what to include. Iridium never sends it itself."""
        from ..engine import diagnostics as diag
        app.refresh_last()
        contact = (settings.contact_email or "").strip() or None
        subject = f"Iridium {__version__} feedback"
        return {"version": __version__, "contact": contact, "subject": subject,
                "mailto": (f"mailto:{contact}?subject={urllib.parse.quote(subject)}" if contact else None),
                "diagnostics": diag.bundle(store, settings, state.get("last") or {}, state),
                "note": "Copy the diagnostics into your message. They contain no credentials and none of your bankroll, stakes or profit." if contact else "No contact address is configured (CONTACT_EMAIL in .env)."}

    @app.route("GET", "/api/board")
    def board(params, q, body):
        """The latest board with a read-time overlay: the stored decisions are untouched, `current` says what each one
        looks like now (ages on both clocks, kickoff, whether a stake is still actionable)."""
        from ..engine.board import project_board_scope, project_status, venue_now
        from ..models import utcnow
        now = utcnow()
        picks = []
        counts: Dict[str, int] = {}
        from ..engine.scan import apply_user_settings
        mine_now = apply_user_settings(settings, store)             # the user's choices as they are now (a book marked limited since the scan)
        # ?scope= re-reads the stored prices for a venue set (US markets, US all, the reader's own list, every venue): the best
        # venue in scope, the stake at that price, the plan under the caps. No request is made and no credit is spent.
        from ..markets import SCOPES
        scope = str(q.get("scope") or "auto")
        if scope != "auto" and scope not in SCOPES:
            raise HTTPError(400, "unknown venue scope (one of " + ", ".join(SCOPES) + ")")
        from ..engine import ticket as ticket_mod
        last = app.need_last()
        b = project_board_scope(last["board"], mine_now, store, now, scope)
        last = {**last, "board": b}
        from ..engine import guard
        here = last.get("environment") or app.environment(q)
        bank = ticket_mod.day_bankroll(store, mine_now, here, now)["amount"]
        shut = guard.closed(store, mine_now, here, now)
        for p in b.get("picks", []):
            d = dict(p)
            d["current"] = project_status(d, mine_now, now)
            d.update(tax_line(d))                                   # the opt-in 90% loss-cap reference; nothing unless the user turned it on
            # the venue quotes keep their prices; their status and ages are read at `now`, like the decision itself
            mts = d["current"]["minutes_to_start"]
            for k in ("best_venue", "best_anywhere"):
                d[k] = venue_now(d.get(k), settings, now, mts)
            d["all_venues"] = [venue_now(v, settings, now, mts) for v in d.get("all_venues") or []]
            counts[d["current"]["eligibility"]] = counts.get(d["current"]["eligibility"], 0) + 1
            # one stake on every screen: the ticket's. The saved decision and the paper order keep the stake their own policy gave.
            t = guard.apply(ticket_mod.build(last, mine_now, d["selection_key"], now, bank=bank), shut)
            d["stake"], d["kelly_pct"] = t["stake"]["amount"], t["stake"]["pct"] or 0.0
            d["ticket"] = {"score": t["score"]["passed"], "of": t["score"]["of"], "eligible": t["eligible"], "verdict": t["verdict"], "note": t["stake"]["note"]}
            picks.append(d)
        plan = b.get("portfolio")
        if plan and plan.get("caps"):
            planned = round(sum(p["stake"] for p in picks), 2)
            b["portfolio"] = {**plan, "planned": planned, "remaining": None if plan.get("exposure_unknown") else round(max(0.0, plan["caps"]["total"] - plan["open"] - planned), 2),
                              "scopes": {**plan["scopes"], "planned": {**plan["scopes"]["planned"], "total": planned}}}
        from ..engine import tier
        env = app.environment(q)
        picks, delayed = tier.split(picks, tier.first_calls(store, env) if settings.tier == "trace" else {}, now, settings.tier, env)
        if delayed:
            b["delayed"] = delayed                                  # the free tier: signals younger than 15 minutes are left out, and counted
        b["picks"], b["as_of"], b["current_counts"] = picks, now.isoformat(), counts
        return b

    @app.route("GET", "/api/pinnacle")
    def pinnacle(params, q, body):
        rows = app.need_last()["pinnacle_signals"]
        if q.get("sport"):
            rows = [r for r in rows if r["sport"] == q["sport"]]
        return rows

    @app.route("GET", "/api/events")
    def events(params, q, body):
        from ..engine.board import project_event
        last = app.need_last()
        out = []
        for e in last["events"]:
            e = {**e, **project_event(e, settings)}         # quote ages and the started flag are read now, not at scan time
            out.append({"event": e["event"], "snapshot_count": e["snapshot_count"], "n_signals": len(e["signals"]), "current": e["current"],
                        "data_label": e.get("data_label") or ("demo" if e["event"].get("environment") == "demo" else e["event"].get("environment")),
                        "sample_version": e.get("sample_version"), "as_of": e.get("as_of"),
                        "top_confluence": (e["confluence"][0] if e["confluence"] else None), "pinnacle_history": e["pinnacle_history"],
                        "windows": e.get("windows", {}), "props": _props_summary(e), "freshness": e.get("freshness", {}), "coverage": e.get("coverage", {}),
                        "best_psr": max([s["score"] for s in e["signals"] if s["family"] == "pinnacle"], default=0),
                        "markets": {m: {"main_point": v["main_point"], "sides": {k: {"fair": sv["fair"], "fair_source": sv["fair_source"], "point": sv["point"], "best": sv["best"], "pinnacle": sv.get("pinnacle"), "prediction": sv["prediction"], "n_books": sv.get("n_books")} for k, sv in v["sides"].items()}} for m, v in e["markets"].items()}})
        return out

    @app.route("GET", "/api/event/{event_id}")
    def event(params, q, body):
        from ..engine.board import project_event
        last = app.need_last()
        for e in last["events"]:
            if e["event"]["id"] == params["event_id"]:
                m = e.get("model") or {}
                # the model's sides come from this scan's own record on the reference's basis; the record says which scan and when
                record = {"scan_id": last.get("scan_id"), "issued": last.get("finished"), "status": m.get("status"), "confidence": m.get("confidence"), "version": m.get("version")} if m else None
                return {**e, **project_event(e, settings), "model_record": record, "props": _props_summary(e), "maker_plans": maker_plans(last, params["event_id"]),
                        "data_label": e.get("data_label") or ("demo" if e["event"].get("environment") == "demo" else e["event"].get("environment"))}
        raise HTTPError(404, "Unknown game.")

    @app.route("GET", "/api/arbs")
    def arbs(params, q, body):
        last = app.need_last()
        out = []
        for e in last["events"]:
            for s in e["signals"]:
                if s["type"] in ("arbitrage", "potential_arbitrage"):
                    out.append({"event": e["event"], **s})
        return out

    @app.route("GET", "/api/middles")
    def middles_route(params, q, body):
        """Overlapping totals in the last scan (?event_id=): an Over at one book under an Under at another. Read from stored prices."""
        from ..engine import middles
        e = next((e for e in app.need_last()["events"] if e["event"]["id"] == q.get("event_id")), None)
        if e is None:
            raise HTTPError(404, "That game is not in the last scan.")
        return {"event_id": e["event"]["id"], "middles": middles.for_markets(e.get("markets") or {})}

    @app.route("GET", "/api/ledger")
    def ledger(params, q, body):
        from ..signals.ledger import Ledger
        env = app.environment(q)
        led = Ledger(store, env, settings.close_window_min, run_id=q.get("run") or None)
        sport = q.get("sport") or None
        return {"environment": env, "run_id": led.run_id, "overall": led.overall(sport), "report": led.report(sport), "recent": led.recent(60, sport), "by_tier": led.by_tier(sport),
                "by_rating": led.by_rating(sport), "bands": led.bands(sport), "rated_picks": led.rated_picks(sport, 70, 60)}

    @app.route("GET", "/api/public-record")
    def public_record(params, q, body):
        """Every call made before a game, with its close and grade (engine/audit_ledger.py). Read only."""
        from ..engine import audit_ledger
        env, sport = app.environment(q), (q.get("sport") or "").lower() or None
        rec = audit_ledger.record(store, env, sport)
        if env == "demo" and not audit_ledger.calls(store, env):       # an empty demo ledger shows the labelled sample; nothing is written
            rec["sample"] = audit_ledger.demo_sample(sport)
        return rec

    @app.route("GET", "/api/public-record.csv")
    def public_record_csv(params, q, body):
        from ..engine import audit_ledger
        env, sport = app.environment(q), (q.get("sport") or "").lower() or None
        name = f"iridium-record-{env}{'-' + sport if sport and sport.isalnum() else ''}.csv"
        return Response(raw=audit_ledger.to_csv(audit_ledger.calls(store, env, sport)).encode("utf-8"), content_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.route("GET", "/api/decisions")
    def decisions(params, q, body):
        env = app.environment(q)
        return {"environment": env, "rows": store.decisions(env, q.get("sport") or None, qint(q, "limit") or 300, q.get("eligibility") or None)}

    @app.route("GET", "/api/performance")
    def performance(params, q, body):
        """Three scopes, never blended: paper orders (unique positions under the entry policy), signal grading, your journal.
        Decision observations are listed separately so repeated scans can never inflate the paper sample."""
        from ..engine import paper as paper_mod
        from ..engine import pass_audit, ticket
        from ..signals.ledger import Ledger
        env = app.environment(q)
        sport = q.get("sport") or None
        led = Ledger(store, env, settings.close_window_min)
        rows = store.decisions(env, sport, 2000)
        elig = [r for r in rows if r["eligibility"] in ("eligible", "research_only")]
        paper = paper_mod.report(store, env, None, sport)
        paper["observations"] = len(elig)
        paper["observed_games"] = len({r["event_id"] for r in elig})
        return {
            "environment": env, "sport": sport, "policy_version": (rows[0]["policy_version"] if rows else None),
            "recommendations": paper,
            "observations": {"n": len(elig), "rows": elig[:200], "note": "Every scan writes one decision observation per priced selection; observations are evidence of what was seen, not bets."},
            "signals": {"overall": led.overall(sport), "by_rating": led.by_rating(sport), "bands": led.bands(sport), "by_tier": led.by_tier(sport)},
            "tickets": ticket.scoreboard(store, env, sport),
            "pass_audit": pass_audit.cohorts(store, env, sport),
            "journal": journal.cohort(sport=sport, environment=env, since=q.get("since") or None, until=q.get("until") or None)["summary"],
            "range": {"since": q.get("since") or None, "until": q.get("until") or None, "applies_to": ["journal"], "note": "Paper orders and signals are reported for the whole environment; the date range filters your bets by placement date."},
        }

    @app.route("GET", "/api/stats/{sport}")
    def stats(params, q, body):
        from ..stats import catalog
        try:
            return {"sport": params["sport"], "rows": catalog.as_rows(params["sport"]), "coverage": catalog.coverage_summary()}
        except KeyError as e:
            raise HTTPError(404, str(e))

    @app.route("POST", "/api/backtest")
    def backtest(params, q, body):
        """Signal replay in its own run id. The live environment is never replayed in place: live-origin data replays as 'replay'."""
        from ..engine import backtest as bt
        env = app.environment(q)
        if env == "demo" and not store.events(environment="demo"):
            from ..engine import scan as scan_mod
            scan_mod.make_provider("demo", store, settings).seed_history(settings.sports, per_sport=6)
        r = bt.run(store, settings, hours_before=qfloat(q, "hours") or 3.0, sport=q.get("sport") or None, environment=("replay" if env == "live" else env), run_id=q.get("run") or None)
        return {"environment": r.environment, "run_id": r.run_id, "scope": r.scope, "events": r.events, "signals": r.signals, "graded_close": r.graded_close, "graded_results": r.graded_results, "overall": r.overall,
                "by_type": r.by_type, "by_tier": r.by_tier, "excluded": r.excluded, "text": r.describe()}

    @app.route("POST", "/api/simulate")
    def simulate(params, q, body):
        """Chronological paper-trading replay of the whole price-evidence policy, in its own run id (?hours&sport&run)."""
        from ..engine import paper as paper_mod
        from ..engine import scan as scan_mod
        from ..models import utcnow
        env = app.environment(q)
        env = "replay" if env == "live" else env
        if env == "demo" and not store.events(environment="demo"):
            scan_mod.make_provider("demo", store, settings).seed_history(settings.sports, per_sport=6)
        run_id = q.get("run") or f"sim-{utcnow().strftime('%Y%m%dT%H%M%S')}"
        return paper_mod.simulate(store, scan_mod.apply_user_settings(settings, store), env, run_id, hours_before=qfloat(q, "hours") or 3.0, sport=q.get("sport") or None)

    @app.route("GET", "/api/runs")
    def runs(params, q, body):
        rows = store.query("SELECT environment, run_id, COUNT(*) AS n, MIN(created) AS first, MAX(created) AS last FROM paper_orders GROUP BY environment, run_id ORDER BY last DESC")
        sig = store.query("SELECT environment, run_id, COUNT(*) AS n FROM signal_ledger GROUP BY environment, run_id")
        return {"paper_runs": [dict(r) for r in rows], "ledger_runs": [dict(r) for r in sig]}

    @app.route("POST", "/api/regrade/{event_id}")
    def regrade(params, q, body):
        """Audited re-grade of one game after a score correction (body: {home_score, away_score, note})."""
        from ..engine.settle import regrade_event
        b = body or {}
        if b.get("home_score") is not None and b.get("away_score") is not None:
            try:
                v = store.save_result(params["event_id"], float(b["home_score"]), float(b["away_score"]), True, source="user", note=str(b.get("note") or "corrected by user"))
            except (TypeError, ValueError):
                raise HTTPError(400, "scores must be numbers")
            if v == 0:
                return {"event_id": params["event_id"], "regraded": 0, "note": "score unchanged"}
        return regrade_event(store, settings, params["event_id"], str(b.get("note") or "corrected score"))

    @app.route("GET", "/api/results/{event_id}")
    def result_history(params, q, body):
        return {"event_id": params["event_id"], "current": store.get_result(params["event_id"]), "version": store.result_version(params["event_id"]), "history": store.result_history(params["event_id"])}

    # ---------------------------------------------------------------- advanced research (never changes a stake)
    @app.route("GET", "/api/research-results")
    def research_results(params, q, body):
        """The versioned result files a person copied from the research folder into <data folder>/research: closing-line value
        over time with its bootstrap interval, and the reliability table. Read as written; nothing is computed here."""
        from ..engine import research_files
        return research_files.read_all(Path(settings.db_path).parent, app.environment(q))

    @app.route("GET", "/api/calibration")
    def calibration(params, q, body):
        from ..engine import research
        return research.calibration(store, app.environment(q), q.get("sport") or None, q.get("market") or None, q.get("run") or None)

    @app.route("GET", "/api/execution")
    def execution(params, q, body):
        from ..engine import research
        return research.execution(store, app.environment(q), settings.close_window_min)

    @app.route("GET", "/api/portfolio")
    def portfolio_view(params, q, body):
        from ..engine import portfolio as portfolio_mod
        from ..engine import research
        from ..engine.scan import apply_user_settings
        s = apply_user_settings(settings, store)
        return research.portfolio(store, app.environment(q), float(s.bankroll), portfolio_mod.limits_for(s))

    @app.route("POST", "/api/explain")
    def explain(params, q, body):
        """The analyst's sourced explanation of one decision on the current board (body: {selection_key})."""
        from ..engine import analyst
        from ..engine.board import project_status
        key = str((body or {}).get("selection_key") or "")
        last = app.need_last()
        pick = next((p for p in last["board"]["picks"] if p.get("selection_key") == key), None)
        if pick is None:
            raise HTTPError(404, "That selection is not on the current board.")
        pick = dict(pick)
        from ..engine.scan import apply_user_settings
        pick["current"] = project_status(pick, apply_user_settings(settings, store))
        ev_view = next((e for e in last["events"] if e["event"]["id"] == pick["event"]["id"]), None)
        return analyst.explain(pick, ev_view, settings)

    @app.route("GET", "/api/home")
    def home(params, q, body):
        """The Home page: your desk at a glance. Journal summaries for all time, this month and the last seven days (placement
        basis), the monthly goal, the current streak, the most recent bets, and the games starting soonest in the last scan."""
        from datetime import date, timedelta
        env = app.environment(q)
        user = journal.settings()
        today = date.today()
        all_rows = journal.entries(limit=None, environment=env)
        week_rows = journal.entries(limit=None, environment=env, since=(today - timedelta(days=6)).isoformat())
        m = journal.month(today.year, today.month, all_rows)
        recent = sorted(all_rows, key=lambda r: (r.get("created") or ""), reverse=True)[:8]
        last = state.get("last") or {}
        up_next = []
        for e in (last.get("events") or []):
            ev = e["event"]
            up_next.append({"id": ev["id"], "sport": ev["sport"], "home": ev["home"], "away": ev["away"], "commence": ev["commence"], "n_signals": len(e.get("signals") or []), "best_psr": max([x["score"] for x in e.get("signals") or [] if x["family"] == "pinnacle"], default=0)})
        up_next.sort(key=lambda x: x["commence"])
        return {"environment": env, "user": user, "last_scan": (last.get("finished") if last else None), "mode": (last.get("mode") if last else None),
                "all": journal.summary(all_rows).to_dict(), "week": journal.summary(week_rows).to_dict(), "month": {"year": m["year"], "month": m["month"], "goal": m["goal"], "progress": m["progress"], "summary": m["summary"], "days": m["days"]},
                "recent": recent, "up_next": up_next[:6], "n_events": len(last.get("events") or []) if last else 0}

    @app.route("GET", "/api/whatif")
    def whatif(params, q, body):
        """Iridium Lens: every venue quote for one exact contract re-priced through the board's pricing engine (?selection_key=)."""
        from ..engine import lens
        from ..engine.scan import apply_user_settings
        from ..engine.board import venue_now
        from ..models import parse_iso, utcnow
        try:
            last = app.need_last()
            w = lens.whatif(last, apply_user_settings(settings, store), str(q.get("selection_key") or ""))
            pick = next(p for p in last["board"]["picks"] if p.get("selection_key") == w["selection_key"])
            now = utcnow()
            mts = (parse_iso(pick["event"]["commence"]) - now).total_seconds() / 60.0
            w["venues"] = [venue_now(r, settings, now, mts) for r in w["venues"]]      # prices as stored; status and ages as of now
            w["as_of"] = now.isoformat()
            return w
        except KeyError:
            raise HTTPError(404, "That selection is not on the current board.")

    @app.route("GET", "/api/panel")
    def panel(params, q, body):
        """The contract panel for one selection (?selection_key=&venue=): every number its small models draw, from the pricing
        engine and the recorded quotes. A selection with a Pinnacle movement signal but no board pick answers with movement only."""
        from ..engine import panel as panel_mod
        from ..engine.scan import apply_user_settings
        try:
            return panel_mod.build(app.need_last(), apply_user_settings(settings, store), store, str(q.get("selection_key") or ""), q.get("venue") or None, app.environment(q))
        except KeyError:
            raise HTTPError(404, "That selection is not on the current board.")
        except ValueError as e:
            raise HTTPError(400, str(e))

    def ticket_desk(q: Dict[str, str]) -> tuple:
        """What a ticket is worked out from: the last scan read for the venues in scope, the user's settings and the day's bankroll."""
        from ..engine import ticket
        from ..engine.board import project_board_scope
        from ..engine.scan import apply_user_settings
        from ..markets import SCOPES
        from ..models import utcnow
        mine, now, last = apply_user_settings(settings, store), utcnow(), app.need_last()
        scope = str(q.get("scope") or "auto")
        if scope != "auto" and scope not in SCOPES:
            raise HTTPError(400, "unknown venue scope (one of " + ", ".join(SCOPES) + ")")
        return ({**last, "board": project_board_scope(last["board"], mine, store, now, scope)}, mine, now,
                ticket.day_bankroll(store, mine, last.get("environment") or app.environment(q), now))

    @app.route("GET", "/api/ticket")
    def ticket_one(params, q, body):
        """One contract as a ticket (?selection_key=&venue=&size=&scope=): what it costs at this size, up to what price it is worth
        taking, the best resting price, the score and the suggested stake. Read from the last scan; nothing is asked of a venue."""
        from ..engine import guard, ticket
        try:
            size = float(q["size"]) if q.get("size") else None
        except ValueError:
            raise HTTPError(400, "The size must be an amount in dollars.")
        if size is not None and not 1.0 <= size <= 1e6:
            raise HTTPError(400, "The size must be between $1 and $1,000,000.")
        last, mine, now, bank = ticket_desk(q)
        try:
            t = ticket.build(last, mine, str(q.get("selection_key") or ""), now, venue=q.get("venue") or None, size=size, bank=bank["amount"])
        except KeyError:
            raise HTTPError(404, "That selection is not on the current board.")
        if q.get("venue") and q["venue"] not in {v["venue"] for v in t["venues"]}:
            raise HTTPError(400, "That venue does not quote this contract.")
        board = ticket.scoreboard(store, last.get("environment") or app.environment(q))
        band = next(b for b in board["bands"] if b["band"] == t["score"]["band"])
        guard.apply(t, guard.closed(store, mine, last.get("environment") or app.environment(q), now))
        return {**t, "score": {**t["score"], "graded": band["graded"], "needed": board["needed"], "unproven": band["unproven"]}, "bankroll": bank}

    @app.route("POST", "/api/ticket/action")
    def ticket_action(params, q, body):
        """What the user did with a ticket: {selection_key, action: skipped or posted, reason}. Kept beside the ticket, which is graded either way."""
        from ..engine import guard
        body, env = body or {}, app.environment(q)
        if body.get("action") not in ("skipped", "posted"):
            raise HTTPError(400, "The action is skipped or posted.")
        tid = guard.ticket_of(store, env, body.get("selection_key"))
        if tid is None:
            raise HTTPError(404, "There is no saved ticket for that selection.")
        shut = [t["rule"] for t in guard.closed(store, settings, env)] if body["action"] == "posted" else []
        if shut and not guard.typed(body.get("reason")):
            raise HTTPError(409, "Session Guard has the day closed. To note the bid anyway, type why.")
        guard.log(store, env, body["action"], shut, body.get("reason") or "", ticket_id=tid)
        return {"ok": True}

    # ---------------------------------------------------------------- Session Guard (engine/guard.py): all of it stays on this computer
    @app.route("GET", "/api/guard")
    def guard_day(params, q, body):
        """The day so far, the user's rules and which of them close it. ?full=1 adds the imported history through the default rules and the week."""
        from ..engine import guard, ticket
        from ..engine.scan import apply_user_settings
        from ..models import utcnow
        env, now, mine = app.environment(q), utcnow(), guard.rules(store)
        bank = ticket.day_bankroll(store, apply_user_settings(settings, store), env, now)["amount"]
        state = guard.today(store, env, now, bank)
        out = {"environment": env, "rules": mine, "defaults": guard.DEFAULTS, "names": guard.RULES, "state": {k: v for k, v in state.items() if k != "wins"}, "closed": guard.evaluate(state, mine),
               "unknown": guard.unknown(state, mine), "live_needed": guard.LIVE_RECORD}
        if q.get("full") == "1":
            from ..alerts.push import Notifier
            own = guard.own_record(store, env)
            out.update(own=[r for r in own["rules"] if r["n"]], kept=own["kept"], all=own["all"], mirror=guard.mirror(store, env, now, bank), channels=Notifier(settings, store).channels())
        return out

    @app.route("POST", "/api/guard/rules")
    def guard_rules(params, q, body):
        """Change rules: {rules: {name: value}, reason}. Tightening one is free; loosening one takes a typed reason."""
        from ..engine import guard
        patch = (body or {}).get("rules")
        if not isinstance(patch, dict):
            raise HTTPError(400, "Send the rules to change.")
        try:
            return {"rules": guard.save_rules(store, patch, (body or {}).get("reason") or "", app.environment(q))}
        except ValueError as e:
            raise HTTPError(400, str(e))

    @app.route("POST", "/api/guard/deposit")
    def guard_deposit(params, q, body):
        """Note a deposit made today, for the second-deposit rule."""
        from ..engine import guard
        amount = (body or {}).get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not 0 < amount <= 1e7:
            raise HTTPError(400, "Enter the amount you deposited.")
        guard.log(store, app.environment(q), "deposit", amount=float(amount))
        return {"ok": True}

    @app.route("POST", "/api/guard/stopped")
    def guard_stopped(params, q, body):
        """The user read the rule and did not place the bet. Nothing goes in the journal; the choice is kept."""
        from ..engine import guard
        from ..engine.scan import apply_user_settings
        body = body or {}
        env, v = guard_entry(body)
        tripped = guard.check(store, apply_user_settings(settings, store), env, body, v["stake"])
        guard.log(store, env, "stopped", [t["rule"] for t in tripped], body.get("guard_reason") or "", v["stake"], guard.ticket_of(store, env, v["selection_key"]),
                  detail={k: v[k] for k in ("selection_key", "odds_decimal", "venue")})
        return {"ok": True}

    @app.route("POST", "/api/guard/mirror/send")
    def guard_mirror_send(params, q, body):
        """Send the week to the user's own phone channel. Counts and points only: the message crosses someone else's server."""
        from ..alerts.push import Notifier
        from ..engine import guard
        notifier = Notifier(settings, store)
        if not notifier.channels():
            raise HTTPError(400, "Set an ntfy topic in Settings first.")
        return {"sent": notifier.send("Iridium: your week", guard.mirror_text(guard.mirror(store, app.environment(q))))}

    @app.route("POST", "/api/parlay")
    def parlay_check(params, q, body):
        """A parlay quote beside its legs: {legs: [selection keys], price: dollars per $1} or {ticker: a Kalshi combo, price}. The ticker
        form asks Kalshi which legs it has, so it is refused unless this copy is in personal mode."""
        from ..engine import guard, ticket
        body = body or {}
        legs, price, missing = body.get("legs"), body.get("price"), []
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not 0.0 < price < 1.0:
            raise HTTPError(400, "Enter the quoted price in cents, from 1 to 99.")
        last, mine, now, bank = ticket_desk(q)
        if body.get("ticker"):
            from ..data import sources
            if not sources.direct_venue_allowed(settings):
                raise HTTPError(403, sources.SOURCES["kalshi"].why)
            from ..data.kalshi import Kalshi
            name = str(body["ticker"]).strip().upper()[:120]
            found = Kalshi().past_markets([name]).get(name)
            if not found:
                raise HTTPError(404, "Kalshi has no market with that ticker.")
            legs, missing = ticket.kalshi_legs(last, found)
            if missing:
                return {"legs": [], "unmatched": missing, "fair": None, "keeps": None, "stake": 0.0, "text": "", "correlated": False, "quote": price,
                        "note": f"{len(missing)} of {len(missing) + len(legs)} legs are not on this board, so the parlay is not priced."}
        if not isinstance(legs, list) or not all(isinstance(x, str) for x in legs):
            raise HTTPError(400, "Choose the legs from the board.")
        try:
            r = ticket.parlay(last, mine, legs, float(price), now, bank=bank["amount"])
            here = last.get("environment") or app.environment(q)
            r["guard"] = guard.evaluate(guard.today(store, here, now, bank["amount"]), guard.rules(store), {"stake": None, "live": False, "kind": "parlay", "short": False})
            if r["guard"] and r["fair"] is not None:
                r.update(stake=0.0, note=r["guard"][0]["text"])
            return r
        except KeyError:
            raise HTTPError(404, "One of those legs is not on the current board.")
        except ValueError as e:
            raise HTTPError(400, str(e))

    @app.route("GET", "/api/history")
    def history(params, q, body):
        """The stored record for one selection: saved decisions and journal entries (?selection_key=&environment=)."""
        from ..engine import lens
        return lens.history(store, app.environment(q), str(q.get("selection_key") or ""), q.get("run") or None)

    @app.route("GET", "/api/pricepath/{event_id}")
    def pricepath(params, q, body):
        """Recorded history of one exact selection for the Research chart (?market=&side=): every book's quotes with their
        clocks, Pinnacle no-vig per capture and the model forecasts by the time each became available. `example` as the
        event id serves a labelled fixture case (?case=)."""
        from ..engine import pricepath as pp
        from ..engine.scan import apply_user_settings
        s = apply_user_settings(settings, store)
        try:
            if params["event_id"] == "example":
                return pp.example(str(q.get("case") or "fixed51"), s)
            e = next((x for x in (state.get("last") or {}).get("events", []) if x["event"]["id"] == params["event_id"]), None)
            stored = store.get_event(params["event_id"])
            label = (e or {}).get("data_label") or ("demo" if stored and stored.environment == "demo" else "live")
            return pp.load(store, s, params["event_id"], str(q.get("market") or "h2h"), str(q.get("side") or ""), label)
        except KeyError:
            raise HTTPError(404, "Unknown game or example.")

    @app.route("GET", "/api/journal/{rid}/context")
    def journal_context(params, q, body):
        """One journal entry with the decision it came from and its closing-line comparison."""
        from ..engine import lens
        try:
            return lens.journal_context(store, journal, settings, int(params["rid"]))
        except (KeyError, ValueError):
            raise HTTPError(404, "No such journal entry.")

    # ---------------------------------------------------------------- Lens: watches, snapshots, freeze, backup, presentation
    @app.route("GET", "/api/watches")
    def watches_list(params, q, body):
        from ..engine import watch as watch_mod
        return {"watches": watch_mod.list_(store, app.environment(q), q.get("status") or None, q.get("selection_key") or None), "environment": app.environment(q)}

    @app.route("POST", "/api/watches")
    def watches_create(params, q, body):
        """Pin a watch to one exact contract: body {selection_key, kind: target_price|eligibility, threshold (decimal), venue?, expires?}. Never places a bet."""
        from ..engine import watch as watch_mod
        from ..engine import watch as _w
        b = body or {}
        key = str(b.get("selection_key") or "")
        last = state.get("last") or {}
        pick = next((p for p in (last.get("board") or {}).get("picks") or [] if p.get("selection_key") == key), None)
        if pick is None:
            raise HTTPError(404, "That selection is not on the current board.")
        try:
            w = watch_mod.create(store, app.environment(q), key, str(b.get("kind") or "target_price"), b.get("threshold"), b.get("venue"), b.get("expires"), str(b.get("note") or ""), pick)
        except (ValueError, TypeError) as e:
            raise HTTPError(400, str(e))
        return {"watch": w, "duplicate": bool(w.get("duplicate")), "updated": bool(w.get("updated"))}

    @app.route("DELETE", "/api/watches/{wid}")
    def watches_cancel(params, q, body):
        from ..engine import watch as watch_mod
        w = watch_mod.cancel(store, int(params["wid"]))
        if not w:
            raise HTTPError(404, "No such watch.")
        return {"watch": w}

    @app.route("POST", "/api/watches/check")
    def watches_check(params, q, body):
        from ..engine import watch as watch_mod
        app.refresh_last()
        return watch_mod.check(store, state.get("last"), settings, notify=q.get("notify") in ("1", "true"), user=journal.settings())

    @app.route("GET", "/api/snapshot")
    def snapshot(params, q, body):
        """A frozen decision snapshot for sharing (?selection_key=&include=bankroll,name,stake). Bankroll, name and stake are omitted by default."""
        from ..engine import lens
        inc = {x.strip() for x in str(q.get("include") or "").split(",") if x.strip()}
        try:
            return lens.snapshot(app.need_last(), store, settings, str(q.get("selection_key") or ""), inc, journal.settings())
        except KeyError:
            raise HTTPError(404, "That selection is not on the current board.")

    @app.route("POST", "/api/calibration/freeze")
    def calibration_freeze(params, q, body):
        """Freeze (version) the calibration holdout for this environment; later games join the next version, never this one."""
        from ..engine import research
        return research.freeze_holdout(store, app.environment(q), q.get("run") or None)

    @app.route("POST", "/api/backup")
    def backup(params, q, body):
        """Copy the database (consistent online backup) into data/backups; returns the path and schema version."""
        from ..data import store as store_mod
        from ..models import utcnow
        src = Path(settings.db_path)
        if not src.exists():
            raise HTTPError(404, "No database file yet.")
        dest = src.parent / "backups" / f"manual-v{store.schema_version()}-{utcnow().strftime('%Y%m%d-%H%M%S')}.sqlite"
        store_mod.backup_file(src, dest)
        return {"ok": True, "path": str(dest), "bytes": dest.stat().st_size, "schema_version": store_mod.file_schema_version(dest), "pre_migration_backup": str(store.pre_migration_backup) if getattr(store, "pre_migration_backup", None) else None}

    @app.route("POST", "/api/presentation")
    def presentation(params, q, body):
        """Seed or reset the deterministic presentation dataset (?action=seed|reset). Touches demo-environment presentation rows only."""
        from ..engine import presentation as presentation_mod
        action = (q.get("action") or (body or {}).get("action") or "seed").lower()
        if state["running"]:
            raise HTTPError(409, "A scan is already running.")
        if action == "reset":
            return {"ok": True, "action": "reset", "removed": presentation_mod.reset(store), "presentation": presentation_mod.status(store)}
        if action != "seed":
            raise HTTPError(400, "action must be seed or reset")
        with state["lock"]:
            state["running"] = True
            try:
                info = presentation_mod.seed(store, settings, journal, state)
            finally:
                state["running"] = False
        return {"ok": True, "action": "seed", "presentation": {"seeded": True, **info}}

    @app.route("POST", "/api/auto-refresh")
    def auto_refresh(params, q, body):
        return app.auto_refresh_once()

    @app.route("POST", "/api/alert-test")
    @app.route("POST", "/api/alerts/test")
    def alert_test(params, q, body):
        """One message to every channel the user has set up (their Discord webhook, their ntfy topic)."""
        from ..alerts.push import Notifier
        return Notifier(settings, store).send(f"{__product__} test", "If you can read this, alerts work.")

    @app.route("POST", "/api/shutdown")
    def shutdown(params, q, body):
        return {"ok": True, "message": "Iridium is shutting down. You can close this tab."}

    # ---------------------------------------------------------------- execution autopsy and the maker desk
    TAX_NOTE = "Illustrative general info under 26 U.S.C. § 165(d), not tax or legal advice."
    TIE_RULES = ("loss", "split", "50-50", "half", "win", "refund", "push")

    def tax_line(pick: Dict[str, Any]) -> Dict[str, Any]:
        """{"tax_breakeven": ...} for a board pick when the user asked for it, else {}. Arithmetic from core.ev over the best
        sportsbook price on this side (a standard -110 when no sportsbook prices it) at the user's own marginal rate."""
        from ..core import ev as ev_mod
        user = journal.settings()
        if not user.get("show_tax_breakeven"):
            return {}
        books = [float(v["decimal"]) for v in (pick.get("all_venues") or []) if v and v.get("raw_price") is None and float(v.get("decimal") or 0) > 1.0]
        dec, rate = (max(books) if books else 1.0 + 100.0 / 110.0), float(user.get("tax_marginal_rate") or 0.0)
        return {"tax_breakeven": {**ev_mod.sportsbook_after_tax_breakeven(dec, rate), "decimal_odds": dec, "marginal_tax_rate": rate, "loss_deduction_cap": 0.90,
                                  "basis": "the best sportsbook price on this side" if books else "a standard -110 price", "note": TAX_NOTE}}

    def maker_plans(last: Dict[str, Any], event_id: str) -> List[Dict[str, Any]]:
        """The maker plan and settlement warnings of every board selection of one game, as the scan priced them."""
        return [{"selection_key": p.get("selection_key"), "market": p.get("market"), "side": p.get("side"), "point": p.get("point"),
                 "maker_plan": p.get("maker_plan") or {}, "settlement_warnings": p.get("settlement_warnings") or []}
                for p in (last.get("board") or {}).get("picks") or [] if (p.get("event") or {}).get("id") == event_id]

    @app.route("POST", "/api/autopsy/import")
    def autopsy_import(params, q, body):
        """Body {filename, content}: the text of the user's own Kalshi or Polymarket US export. It is read and stored on this machine;
        no request is made to either venue or anyone else. Rows already known are not added again."""
        from ..engine import autopsy, reportcard, tradehistory
        b = body if isinstance(body, dict) else {}
        content = b.get("content")
        if not isinstance(content, str) or not content.strip():
            raise HTTPError(400, "Send the export as text: {filename, content}.")
        if len(content.encode("utf-8")) > AUTOPSY_MAX_BODY:
            raise HTTPError(413, f"That file is larger than {AUTOPSY_MAX_BODY // 1_000_000} MB. Export a shorter date range.")
        name = str(b.get("filename") or "")[:300]
        trades = tradehistory.parse(content, name)
        if not trades["fills"]:
            raise HTTPError(400, trades["warnings"][-1] if trades["source_format"] == "unknown" else "That export has no fills in it: only cash movements or empty rows.")
        added = {**tradehistory.save(store, trades, name), "venue": trades["venue"]}
        parsed, bid = trades.get("autopsy"), None             # the older fill detail reads Kalshi files only
        if parsed:
            mine = [b["id"] for b in autopsy.list_batches(store) if not b["is_demo"]]
            bid = autopsy.save_batch(store, parsed, name) if added["new_fills"] or not mine else mine[0]
        return {"batch_id": bid, "summary": {k: (parsed or trades).get(k, 0) for k in ("source_format", "row_count", "skipped_count", "unknown_unit_rows", "warnings")},
                "autopsy": autopsy.analyze_batch(store, bid, settings) if bid else None, "trades": added, "card": reportcard.card(store, settings)}

    asking: Dict[str, Any] = {"running": False, "done": 0, "total": 0, "last": None}     # the one request for results that can be under way

    @app.route("GET", "/api/trades/card")
    def trades_card(params, q, body):
        """The report card of the user's own imported trades (?demo=1: the labelled sample). ?balance= is compared, never stored."""
        from ..engine import reportcard
        balance = qfloat(q, "balance")
        if balance is not None and not math.isfinite(balance):
            raise HTTPError(400, "balance must be a number")
        if q.get("venue") not in (None, "", *reportcard.VENUE):
            raise HTTPError(400, "venue must be kalshi or polymarket_us")
        return reportcard.card(store, settings, balance, demo=q.get("demo") == "1", venue=q.get("venue") or None)

    @app.route("GET", "/api/trades/fetch")
    def trades_fetch_state(params, q, body):
        return asking

    @app.route("POST", "/api/trades/fetch")
    def trades_fetch(params, q, body):
        """Ask Kalshi and Polymarket US how the imported markets settled, when each game began and the last price before it. The market
        names go to the venue that listed them; no amount, side or time of a trade does. Refused unless this copy is in personal mode."""
        from ..data import sources
        from ..engine import tradehistory
        if not sources.direct_venue_allowed(settings):
            raise HTTPError(403, sources.SOURCES["kalshi"].why)
        if not asking["running"]:
            asking.update(running=True, done=0, total=0, last=None)

            def ask() -> None:
                try:
                    asking["last"] = tradehistory.fetch_markets(store, settings, progress=lambda done, total: asking.update(done=done, total=total))
                except Exception as e:  # noqa: BLE001  the page reads the reason
                    log.exception("asking the venues for results failed")
                    asking["last"] = {"fetched": 0, "failed": asking["total"], "refused": str(e)}
                finally:
                    asking["running"] = False
            threading.Thread(target=ask, name="iridium-trades", daemon=True).start()
        return asking

    @app.route("DELETE", "/api/trades")
    def trades_forget(params, q, body):
        """Delete every imported trade, cash row and file report from this computer."""
        from ..engine import tradehistory
        if asking["running"]:
            raise HTTPError(409, "Iridium is still asking the venues for results. Try again when it is done.")
        tradehistory.forget(store)
        return {"ok": True}

    @app.route("POST", "/api/autopsy/demo")
    def autopsy_demo(params, q, body):
        """The labelled sample batch (made-up fills with their own made-up reference paths), created the first time it is asked for."""
        from ..engine import autopsy, reportcard, tradehistory
        bid = autopsy.seed_demo_autopsy(store)
        tradehistory.seed_demo(store)
        return {"batch_id": bid, "demo": True, "autopsy": autopsy.analyze_batch(store, bid, settings), "card": reportcard.card(store, settings, demo=True)}

    @app.route("GET", "/api/autopsy")
    def autopsy_get(params, q, body):
        """The stored imports, newest first; ?batch_id= gives one import's full four-part report."""
        from ..engine import autopsy
        bid = qint(q, "batch_id")
        if bid is None:
            return {"batches": autopsy.list_batches(store)}
        try:
            return autopsy.analyze_batch(store, bid, settings)
        except KeyError:
            raise HTTPError(404, "No such import.")

    def guard_out(g: Dict[str, Any]) -> Dict[str, Any]:
        from ..core.odds import implied_to_american
        p = g.get("cancel_trigger_prob")
        return {**g, "cancel_trigger_american": (implied_to_american(float(p)) if p is not None and 0.0 < float(p) < 1.0 else None)}

    @app.route("GET", "/api/maker-guards")
    def guards_list(params, q, body):
        """Active guards as they stand now against the latest stored Pinnacle price, then the fired and the closed ones. Reading fires nothing."""
        from ..engine import maker_guards as guards_mod
        from ..engine.scan import apply_user_settings
        return {k: [guard_out(g) for g in rows] for k, rows in guards_mod.view(store, apply_user_settings(settings, store)).items()}

    @app.route("POST", "/api/maker-guards")
    def guards_create(params, q, body):
        """Arm a cancel guard on a resting bid the user placed themselves: body {event_id, market, side, point?, limit_price_cents,
        contracts?, maker_mult?, tie_rule?, pre_tipoff_cancel_min?, notes?}. The cancel trigger is worked out HERE from the price,
        the size, the fee multiplier and the tie rule (core.ev.cancel_trigger_for_bid); one sent by the page is ignored.
        Iridium never places, changes or cancels an order."""
        from .. import sports as sports_mod
        from ..core import ev as ev_mod
        from ..engine import maker_guards as guards_mod
        from ..markets.contracts import push_probability, tie_probability
        if not isinstance(body, dict):
            raise HTTPError(400, "Send the guard as JSON.")
        b: Dict[str, Any] = body
        ev = store.get_event(str(b.get("event_id") or ""))
        if ev is None:
            raise HTTPError(404, "Unknown game.")
        user = journal.settings()

        def num(key: str, default: Any, lo: float, hi: float) -> float:
            v: Any = b.get(key) if b.get(key) is not None else default
            try:
                x = float(v)
            except (TypeError, ValueError):
                raise HTTPError(400, f"{key} must be a number")
            if isinstance(v, bool) or x != x or not lo <= x <= hi:
                raise HTTPError(400, f"{key} must be between {lo:g} and {hi:g}")
            return x

        cents = num("limit_price_cents", None, 1, 99)
        contracts = num("contracts", user.get("maker_default_contracts") or 100.0, 0, 1e7)
        if cents != int(cents) or contracts <= 0:
            raise HTTPError(400, "limit_price_cents is a whole number of cents and contracts is more than zero")
        maker_mult = num("maker_mult", 0.0, 0, 2)
        window = num("pre_tipoff_cancel_min", user.get("maker_pre_tipoff_cancel_min", 10.0), 0, 1440)
        market, side = str(b.get("market") or "h2h"), str(b.get("side") or "")
        try:
            three_way = bool(sports_mod.get(ev.sport).three_way and market == "h2h")
        except KeyError:
            three_way = False
        sides = {"h2h": [ev.home, ev.away] + (["Draw"] if three_way else []), "spreads": [ev.home, ev.away], "totals": ["Over", "Under"]}.get(market)
        if sides is None:
            raise HTTPError(400, "market must be h2h, spreads or totals")
        if side not in sides:
            raise HTTPError(400, f"side must be one of: {', '.join(sides)}")
        point = None if market == "h2h" else num("point", None, -10000, 10000)       # a spread or a total is a different contract at every line
        tie_rule = b.get("tie_rule")
        if tie_rule is not None and tie_rule not in TIE_RULES:
            raise HTTPError(400, f"tie_rule must be one of: {', '.join(TIE_RULES)}")
        p_tie, p_push = tie_probability(ev.sport, market, three_way), push_probability(ev.sport, market, point)
        trigger = ev_mod.cancel_trigger_for_bid(int(cents), contracts, tie_rule, p_tie, p_push, maker_mult=maker_mult)
        if trigger is None:
            raise HTTPError(400, "This line can tie or push and the contract's tie rule was not given, so a cancel trigger cannot be worked out. Give the tie rule from the contract's terms."
                            if (p_tie > 0 or p_push > 0) and tie_rule is None else "No Pinnacle probability between 0% and 100% makes that price worth its cost, so there is nothing to watch for.")
        try:
            g = guards_mod.create_guard(store, ev.id, market, side, int(cents), contracts, trigger, environment=ev.environment, event_label=ev.label(), sport=ev.sport,
                                        commence=ev.commence.isoformat(), point=point, maker_mult=maker_mult, tie_rule=tie_rule, pre_tipoff_cancel_min=window, notes=str(b.get("notes") or ""))
        except ValueError as e:
            raise HTTPError(400, str(e))
        return {"guard": guard_out(g)}

    @app.route("POST", "/api/maker-guards/{rid}/dismiss")
    def guards_dismiss(params, q, body):
        """Close a guard: body {"as": "cancelled" | "filled"} (cancelled when left out). The order itself is the user's to cancel."""
        from ..engine import maker_guards as guards_mod
        how = str((body if isinstance(body, dict) else {}).get("as") or "cancelled")
        if how not in ("cancelled", "filled"):
            raise HTTPError(400, "as must be cancelled or filled")
        g = (guards_mod.mark_filled if how == "filled" else guards_mod.cancel_guard)(store, int(params["rid"]))
        if not g:
            raise HTTPError(404, "No such guard.")
        return {"guard": guard_out(g)}

    from .. import newuser
    newuser.register_routes(app)                                    # the new-user round's routes (iridium/newuser)
    from .. import features
    features.register_routes(app)                                   # the improvement round's routes (iridium/features)


def create_app(settings: Settings) -> App:
    return App(settings)
