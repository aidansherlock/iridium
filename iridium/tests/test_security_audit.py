"""The security audit of 3 December 2026: one test per gap it found, each failing on the code as it was."""
import http.client
import json
import threading

import pytest

from iridium.config import Settings
from iridium.dashboard import server as server_mod
from iridium.dashboard.server import HTTPError, create_app, csp_for
from iridium.data.store import Store
from iridium.engine.scan import run_scan

LOCAL = {"host": "127.0.0.1:8765"}


@pytest.fixture()
def desk(tmp_path):
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")
    run_scan(s, Store(s.db_path), ["nba"], mode="demo", log_to_ledger=False, settle=False)
    app = create_app(s)
    return app, app.client()


@pytest.fixture()
def site(tmp_path):
    app = create_app(Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key=""))
    srv = app.serve("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield app, srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_another_sites_page_cannot_make_the_app_act_through_a_get(desk):
    app, _c = desk
    for site in ("cross-site", "same-site"):                    # same-site is another program on another localhost port
        r = app.authorize("GET", "/api/doctor", {**LOCAL, "sec-fetch-site": site})
        assert r is not None and r.status == 403, site
    for ok in ({}, {"sec-fetch-site": "same-origin"}, {"sec-fetch-site": "none"}):      # the page itself, a typed address, a program with no browser
        assert app.authorize("GET", "/api/status", {**LOCAL, **ok}) is None
    assert app.authorize("GET", "/landing", {**LOCAL, "sec-fetch-site": "cross-site"}) is None      # a link from elsewhere may still open a page


def test_a_token_that_is_not_plain_text_is_refused_not_a_crash(desk):
    app, _c = desk
    r = app.authorize("POST", "/api/settings", {**LOCAL, "x-iridium-token": "tök\u00e9n"})
    assert r is not None and r.status == 403


def test_a_failure_inside_a_route_tells_the_caller_nothing_about_this_computer(desk):
    app, c = desk

    @app.route("GET", "/api/boom")
    def boom(params, q, body):
        raise RuntimeError(r"C:\Users\someone\secret.sqlite could not be opened")
    r = c.get("/api/boom")
    assert r.status_code == 500 and "secret" not in r.text and "RuntimeError" not in r.text and "Users" not in r.text


def test_a_body_that_is_not_an_object_is_refused_before_any_route_sees_it(desk):
    _app, c = desk
    for bad in ([1], "x", 5):
        r = c.post("/api/settings", json=bad)
        assert r.status_code == 400 and "object" in r.json()["detail"], bad


@pytest.mark.parametrize("profit", [float("inf"), float("nan"), "abc", "1e999"])
def test_a_settled_profit_that_is_not_an_amount_is_refused_and_nothing_changes(desk, profit):
    _app, c = desk
    p = c.get("/api/board").json()["picks"][0]
    rid = c.post("/api/journal", json={"event_id": p["event"]["id"], "sport": p["event"]["sport"], "market": "h2h", "side": p["side"], "odds_american": -110, "stake": 10, "venue": "draftkings"}).json()["entry"]["id"]
    r = c.post(f"/api/journal/{rid}/settle", json={"result": "WIN", "profit": profit})
    assert r.status_code == 400, r.text
    json.dumps(c.get("/api/journal").json(), allow_nan=False)   # every total is still a number
    assert c.post(f"/api/journal/{rid}/settle", json={"result": "WIN", "profit": 9.09}).status_code == 200


def test_a_commercial_page_may_load_images_from_this_app_only():
    commercial, personal = csp_for(Settings(odds_api_key="")), csp_for(type("S", (), {"license_mode": "personal"})())
    assert "img-src 'self' data:;" in commercial and "https:" not in commercial
    assert "img-src 'self' data: https:;" in personal


def test_an_unknown_page_answers_with_a_page_and_an_unknown_api_path_with_json(desk):
    _app, c = desk
    r = c.get("/no-such-page")
    assert r.status_code == 404 and "<title>Page Not Found · Iridium</title>" in r.text and 'href="/landing"' in r.text and "Draft for review" not in r.text
    assert c.get("/api/no-such-thing").status_code == 404 and c.get("/api/no-such-thing").json() == {"detail": "not found"}
    assert "Draft" not in c.get("/privacy").text and "Last updated" in c.get("/privacy").text         # the notices are official: dated, no draft label
    assert c.get("/favicon.ico").status_code == 200


def raw(port, data):
    import socket
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(data)
        out = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            out += chunk
    return out.decode("latin-1")


def test_the_standard_librarys_own_refusals_carry_the_same_headers(site):
    _app, port = site
    for req in (b"OPTIONS / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n", b"NONSENSE\r\n\r\n"):
        text = raw(port, req).lower()
        assert "x-content-type-options: nosniff" in text and "x-frame-options: deny" in text, req
        assert "python/" not in text                            # no interpreter version in the Server header


def test_the_server_header_names_no_version_and_a_deep_body_is_a_plain_refusal(site):
    app, port = site
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", "/api/status")
    r = c.getresponse(); r.read()
    assert r.getheader("Server", "").strip() == "Iridium"
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST", "/api/settings", body=b"[" * 100000, headers={"X-Iridium-Token": app.token, "Content-Type": "application/json"})
    r = c.getresponse()
    assert r.status == 400 and b"JSON" in r.read()


def test_a_silent_caller_is_dropped_after_the_timeout(site, monkeypatch):
    import socket
    import time
    _app, port = site
    # the handler class is built inside serve(); an earlier test's server may have left its own class behind, so set them all
    handlers = [o for o in __import__("gc").get_objects() if isinstance(o, type) and o.__name__ == "H" and o.__module__ == server_mod.__name__]
    assert handlers and all(h.timeout in (30, 0.4) for h in handlers)
    for h in handlers:
        monkeypatch.setattr(h, "timeout", 0.4)
    t0 = time.time()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(b"GET /api/status HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 5\r\n\r\n")       # announces a body, sends none
        assert s.recv(100) == b"" and time.time() - t0 < 4


def test_a_redirect_cannot_carry_a_request_past_the_licence_gate(monkeypatch):
    from iridium.data import http as http_mod
    from iridium.data import sources

    class Landed:
        status, headers = 200, {}
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def geturl(self): return "https://not-a-registered-host.example/v1"
        def read(self): raise AssertionError("the answer from an unregistered host must never be read")
    monkeypatch.setattr(http_mod.urllib.request, "urlopen", lambda *a, **k: Landed())
    h = http_mod.Http(settings=Settings(odds_api_key=""), retries=0)
    with pytest.raises(sources.SourceGated):
        h.request("https://api.the-odds-api.com/v4/sports")


def test_settlements_find_their_fills_without_scanning_every_fill(monkeypatch):
    from iridium.engine import autopsy
    src = open(autopsy.__file__, encoding="utf-8").read()
    assert 'for f in out["fills"] if f["ticker"] ==' not in src  # the every-fill-per-settlement scan is gone; test_autopsy.py pins the results
