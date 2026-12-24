"""The dashboard answers only this machine's browser. These go through a real socket, the way a browser or another program would."""
import csv
import http.client
import io
import json
import threading
import urllib.request

import pytest

from iridium.config import Settings
from iridium.dashboard import server as server_mod
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.engine.scan import run_scan
from iridium.journal import Journal

CANARY = {"odds_api_key": "CANARY-odds-7f3a", "pushover_token": "CANARY-push-91bc", "pushover_user": "CANARY-user-55de", "telegram_bot_token": "CANARY-tele-0a2e",
          "anthropic_api_key": "CANARY-llm-c4d1", "ntfy_topic": "CANARY-ntfy-8e70"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    db = tmp_path_factory.mktemp("iridium-sec") / "iridium.sqlite"
    s = Settings(db_path=db, **CANARY)
    run_scan(s, Store(db), ["nba"], mode="demo", log_to_ledger=False, settle=False)
    app = create_app(s)
    srv = app.serve("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield app, srv.server_address[1]
    srv.shutdown()


def call(port, method, path, headers=None, body=None, timeout=5):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    h = {"Host": f"127.0.0.1:{port}", **(headers or {})}
    for k, v in h.items():
        c.putheader(k, v)
    c.endheaders(body)
    r = c.getresponse()
    out = (r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read())
    c.close()
    return out


def test_only_this_machine_is_answered(site):
    _app, port = site
    assert call(port, "GET", "/api/status")[0] == 200
    assert call(port, "GET", "/api/status", {"Host": "localhost:%d" % port})[0] == 200
    for host in ("evil.example", "evil.example:%d" % port, "127.0.0.1.evil.example", "localhost.evil.example:%d" % port, ""):
        assert call(port, "GET", "/api/status", {"Host": host})[0] == 403, host
    for origin in ("http://evil.example", "https://127.0.0.1.evil.example", "null", "file://"):
        assert call(port, "GET", "/api/status", {"Origin": origin})[0] == 403, origin
    assert call(port, "GET", "/api/status", {"Origin": "http://127.0.0.1:%d" % port})[0] == 200


def test_every_change_needs_the_session_token(site):
    app, port = site
    changing = [(m, rx.pattern.strip("^$").replace("(?P<rid>[^/]+)", "1").replace("(?P<wid>[^/]+)", "1").replace("(?P<event_id>[^/]+)", "x")) for m, rx, _f in app.routes if m != "GET"]
    assert len(changing) > 15
    for method, path in changing:
        status, _h, _b = call(port, method, path, {"Content-Length": "0"})
        assert status == 403, (method, path)
        assert call(port, method, path, {"Content-Length": "0", "X-Iridium-Token": "wrong"})[0] == 403, (method, path)
    assert all(m in ("GET", "POST", "PATCH", "DELETE") for m, _rx, _f in app.routes)


def test_a_refused_request_is_refused_before_its_body_is_read(site):
    _app, port = site
    # a stranger announces a huge body and never sends it: the refusal must come at once, not after waiting for the bytes
    assert call(port, "POST", "/api/settings", {"Host": "evil.example", "Content-Length": "500000000"}, timeout=3)[0] == 403
    assert call(port, "POST", "/api/settings", {"Content-Length": "500000000"}, timeout=3)[0] == 403      # no token


def test_oversized_and_malformed_bodies_are_refused(site):
    app, port = site
    tok = {"X-Iridium-Token": app.token, "Content-Type": "application/json"}
    assert call(port, "POST", "/api/watches/check", {**tok, "Content-Length": "500000000"}, timeout=3)[0] == 413
    assert call(port, "POST", "/api/watches/check", {**tok, "Content-Length": "abc"}, timeout=3)[0] == 400
    assert call(port, "POST", "/api/watches/check", {**tok, "Content-Length": "-5"}, timeout=3)[0] == 400
    assert call(port, "POST", "/api/watches/check", {**tok, "Content-Length": "9"}, body=b"not json!")[0] == 400


def test_responses_carry_the_hardening_headers(site):
    _app, port = site
    for path in ("/api/status", "/api/board", "/static/js/app.js", "/", "/api/nope"):
        _s, h, _b = call(port, "GET", path)
        assert h.get("x-content-type-options") == "nosniff", path
        assert h.get("cross-origin-resource-policy") == "same-origin", path
        assert h.get("x-frame-options") == "DENY" and h.get("referrer-policy") == "no-referrer", path
        assert "camera=()" in h.get("permissions-policy", "") and "geolocation=()" in h.get("permissions-policy", ""), path
    status_headers = call(port, "GET", "/api/status")[1]
    assert status_headers.get("cache-control") == "no-store"
    assert call(port, "GET", "/")[1].get("cache-control") == "no-store"
    for path in ("/", "/overview", "/sign-in"):
        csp = call(port, "GET", path)[1].get("content-security-policy", "")
        directives = dict((d.strip().split(" ", 1) + [""])[:2] for d in csp.split(";") if d.strip())
        script = directives.get("script-src", "")
        assert script.startswith("'self'") and "unsafe-inline" not in script and "unsafe-eval" not in script, csp
        assert directives.get("object-src") == "'none'" and directives.get("frame-ancestors") == "'none'", csp
        assert directives.get("default-src") == "'self'" and directives.get("base-uri") == "'none'" and directives.get("connect-src") == "'self'", csp
        assert script == "'self'", csp                    # no inline script anywhere: the desk shell's boot script is a file


def test_static_files_stay_inside_the_static_folder(site, tmp_path):
    _app, port = site
    assert call(port, "GET", "/static/js/app.js")[0] == 200
    for path in ("/static/../server.py", "/static/..%2fserver.py", "/static/%2e%2e/%2e%2e/config.py", "/static/..%5cserver.py", "/static/js/..%2f..%2f..%2f..%2f.env",
                 "/static/C:/Windows/win.ini", "/static//etc/passwd", "/static/js/%00", "/static/"):
        status, _h, body = call(port, "GET", path)
        assert status == 404 and b"import" not in body and b"ODDS_API_KEY" not in body, path
    # a folder beside static whose name merely starts with "static" is not inside it
    root = tmp_path / "static"; (root / "js").mkdir(parents=True); (root / "js" / "a.js").write_text("ok")
    beside = tmp_path / "static-old"; beside.mkdir(); (beside / "secret.txt").write_text("no")
    assert server_mod.static_target(root, "js/a.js") == (root / "js" / "a.js").resolve()
    for rel in ("../static-old/secret.txt", "..\\static-old\\secret.txt", str(beside / "secret.txt"), "js/../../static-old/secret.txt", "js", ""):
        assert server_mod.static_target(root, rel) is None, rel


def test_no_secret_leaves_through_any_read(site, monkeypatch):
    app, port = site
    def offline(*a, **k):
        raise AssertionError("a read must not call out")
    monkeypatch.setattr(urllib.request, "urlopen", offline)
    paths = ["/", "/overview"] + [rx.pattern.strip("^$") for m, rx, _f in app.routes if m == "GET" and "(?P<" not in rx.pattern]
    assert len(paths) > 25
    for path in paths:
        status, _h, body = call(port, "GET", path)
        text = body.decode("utf-8", "replace")
        assert status < 500, (path, text[:200])
        for name, secret in CANARY.items():
            assert secret not in text, (path, name)
        if path != "/":
            assert app.token not in text, path      # the session token exists only in the page it was served with


def test_exported_cells_cannot_be_spreadsheet_formulas():
    rows = [{"id": 1, "side": "+cmd|' /C calc'!A0", "event_label": "=HYPERLINK(\"http://evil.example\",\"x\")", "notes": "@SUM(1+1)", "prop_player": "-2+3", "odds_american": -110, "stake": 5.0, "profit": -5.0}]
    out = list(csv.DictReader(io.StringIO(Journal.export_csv(None, rows))))[0]
    for k in ("side", "event_label", "notes", "prop_player"):
        assert out[k].startswith("'"), (k, out[k])
    assert out["odds_american"] == "-110" and out["profit"] == "-5.0" and out["stake"] == "5.0"      # numbers stay numbers


# ---------------------------------------------------------------- a repeated create never makes a second record
def _bet(port, app, key=None, stake=5):
    h = {"X-Iridium-Token": app.token, "Content-Type": "application/json", **({"Idempotency-Key": key} if key else {})}
    body = json.dumps({"market": "h2h", "side": "Home", "odds_american": -110, "stake": stake, "environment": "demo", "event_label": "A @ B", "guard_reason": "past the bet budget on purpose"}).encode()
    return call(port, "POST", "/api/journal", {**h, "Content-Length": str(len(body))}, body)


def test_a_repeated_idempotency_key_creates_one_record_and_repeats_the_first_answer(site):
    app, port = site
    count = lambda: len(app.journal.entries(limit=5000, environment="demo"))
    before = count()
    s1, h1, b1 = _bet(port, app, "key-one")
    s2, h2, b2 = _bet(port, app, "key-one")
    assert (s1, s2) == (200, 200) and count() == before + 1
    assert json.loads(b1)["entry"]["id"] == json.loads(b2)["entry"]["id"]
    assert h2.get("idempotent-replayed") == "true" and "idempotent-replayed" not in h1
    s3, _h, b3 = _bet(port, app, "key-two")                    # another key is another bet
    assert s3 == 200 and count() == before + 2 and json.loads(b3)["entry"]["id"] != json.loads(b1)["entry"]["id"]
    _bet(port, app); _bet(port, app)                           # no key: every request stands on its own, as before
    assert count() == before + 4


def test_a_refused_create_is_not_remembered_so_the_corrected_retry_goes_through(site):
    app, port = site
    h = {"X-Iridium-Token": app.token, "Content-Type": "application/json", "Idempotency-Key": "key-retry"}
    bad = b"{}"
    s1, _h, _b = call(port, "POST", "/api/journal", {**h, "Content-Length": str(len(bad))}, bad)
    assert s1 >= 400
    s2, h2, _b = _bet(port, app, "key-retry")
    assert s2 == 200 and "idempotent-replayed" not in h2


def test_a_key_is_no_way_around_the_session_token(site):
    app, port = site
    body = b"{}"
    s, _h, _b = call(port, "POST", "/api/journal", {"Content-Type": "application/json", "Idempotency-Key": "key-one", "Content-Length": str(len(body))}, body)
    assert s == 403


def test_a_refusal_always_reaches_the_caller(site):
    # A refused request's body is never parsed. But closing a connection with unread bytes makes Windows reset it, and the
    # reset could beat the 403 to the caller (a "connection aborted" instead of the reason). A large body makes that near certain.
    _app, port = site
    body = b'{"note": "' + b"x" * 200_000 + b'"}'
    for _ in range(20):
        s, _h, b = call(port, "POST", "/api/journal", {"Content-Type": "application/json", "Content-Length": str(len(body))}, body)
        assert s == 403 and b"session token" in b


def test_only_the_local_desk_is_a_return_destination():
    from iridium.dashboard.server import internal_destination
    assert internal_destination("/") == "/"
    assert internal_destination("/desk") == "/desk"
    assert internal_destination("/desk/") == "/desk"
    for bad in ("", None, "https://evil.example", "//evil.example", "/\\evil", "/%2e%2e/desk", "/sign-in",
                "/desk?next=/", "/desk#x", "javascript:alert(1)", "http://127.0.0.1:8765/", "/desk/extra", " /desk", 0):
        assert internal_destination(bad) is None, bad


def test_sign_in_fails_closed_and_drops_external_destinations(site):
    _app, port = site
    status, headers, body = call(port, "GET", "/sign-in")
    assert status == 200 and b"Public sign-in is not configured" in body
    assert b"iridium-token" not in body and "set-cookie" not in headers
    allowed = call(port, "GET", "/sign-in?next=/desk")[2]
    assert b'href="/desk"' in allowed
    for nxt in ("https://evil.example/phish", "//evil.example", "/%2f%2fevil.example", "/sign-in", "javascript:alert(1)", "/desk/../../etc/passwd"):
        _s, _h, blocked = call(port, "GET", "/sign-in?next=" + nxt)
        assert b"evil.example" not in blocked and b"passwd" not in blocked and b"alert(1)" not in blocked, nxt
        assert b'href="/desk"' not in blocked, nxt
    desk_status, _h, desk = call(port, "GET", "/desk")
    assert desk_status == 200 and b'name="iridium-token" content="' in desk and b'content=""' not in desk
    for path in ("/privacy", "/terms", "/risk", "/security"):
        s, h, b = call(port, "GET", path)
        assert s == 200 and b"Last updated" in b and b"raft" not in b and h.get("cache-control") == "no-store", path


def test_a_video_is_sent_whole_or_by_the_byte_range_asked_for():
    from iridium.dashboard.server import byte_range
    # hand-worked on a 1,000 byte file: first 100, from 900 to the end, the last 50, an end past the file, and three asks it cannot meet
    assert byte_range("bytes=0-99", 1000) == (0, 99) and byte_range("bytes=900-", 1000) == (900, 999)
    assert byte_range("bytes=-50", 1000) == (950, 999) and byte_range("bytes=990-5000", 1000) == (990, 999)
    assert byte_range("bytes=1000-", 1000) is None and byte_range("bytes=5-2", 1000) is None and byte_range("items=0-1", 1000) is None
    assert byte_range(None, 1000) is None and byte_range("bytes=-", 1000) is None and byte_range("bytes=0-1,5-6", 1000) is None


def test_the_intro_video_answers_a_byte_range_over_the_socket(site):
    # what Safari asks before it plays anything: the first two bytes, and it wants 206 with the range and the whole size named
    _app, port = site
    status, headers, body = call(port, "GET", "/static/video/intro.mp4", headers={"Range": "bytes=0-1"})
    assert status == 206 and len(body) == 2 and headers["content-length"] == "2"
    assert headers["content-range"] == "bytes 0-1/987261" and headers["accept-ranges"] == "bytes"
    status, headers, body = call(port, "GET", "/static/video/intro.mp4")
    assert status == 200 and len(body) == 987261 and headers["content-type"] == "video/mp4"
