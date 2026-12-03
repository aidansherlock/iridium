"""Fix 4 of the new-user round: paste your Odds API key in the dashboard. Checked, saved to .env, switched on; never leaked.

No test here contacts The Odds API (the check is replaced) or touches the real .env (IRIDIUM_ENV_FILE points at a temp file,
and one test proves the real file is byte-for-byte what it was)."""
import http.client
import json
import logging
import threading
import urllib.parse

import pytest

from iridium import config
from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.newuser import apikey

GOOD = "0123456789abcdef0123456789abcdef"
OTHER = "ffffeeeeddddccccbbbbaaaa99998888"


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    env = tmp_path / "scratch.env"
    monkeypatch.setenv("IRIDIUM_ENV_FILE", str(env))
    monkeypatch.setenv("ODDS_API_KEY", "")                     # so the route's change to the process is undone after the test
    asked = []

    def fake(key, timeout=10.0):
        asked.append(key)
        return {"ok": True, "why": "", "remaining": 487, "used": 13} if key in (GOOD, OTHER) else {"ok": False, "why": "rejected", "status": 401}
    monkeypatch.setattr(apikey, "ASK", fake)
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", demo=False)
    app = create_app(s)
    return app, app.client(), s, env, asked


def test_a_good_key_is_checked_saved_and_switched_on_without_a_restart(desk):
    app, c, s, env, asked = desk
    assert not s.live_possible and s.mode() == "demo"
    r = c.post("/api/key", json={"key": "  " + GOOD + "\n"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["live_possible"] is True and body["mode"] == "live" and body["credits_remaining"] == 487
    assert asked == [GOOD]                                      # the provider was asked once, with the trimmed key
    assert env.read_text(encoding="utf-8") == f"ODDS_API_KEY={GOOD}\n"
    assert s.live_possible and s.mode() == "live"
    st = c.get("/api/status").json()
    assert st["live_possible"] is True and st["mode"] == "live" and st["credits_remaining"] == "487"
    # a fresh start reads the same file and is live too
    assert config.read_env_file(env)["ODDS_API_KEY"] == GOOD


def test_the_key_is_never_echoed_logged_or_put_in_diagnostics(desk, caplog):
    app, c, _s, _env, _asked = desk
    with caplog.at_level(logging.DEBUG):
        r = c.post("/api/key", json={"key": GOOD})
        seen = [r.text, c.get("/api/status").text, c.get("/api/diagnostics").text, c.get("/api/feedback").text, c.get("/api/settings").text, c.get("/api/health").text]
    assert all(GOOD not in t for t in seen)
    assert GOOD not in caplog.text
    raw = b"".join(p.read_bytes() for p in app.settings.db_path.parent.glob("iridium.sqlite*"))
    assert GOOD.encode() not in raw                             # not in the database, its cache or its journal files


def test_a_rejected_key_is_not_saved_and_the_message_does_not_repeat_it(desk):
    _app, c, s, env, asked = desk
    bad = "deadbeefdeadbeefdeadbeefdeadbeef"
    r = c.post("/api/key", json={"key": bad})
    assert r.status_code == 400
    assert "does not recognise that key" in r.json()["detail"] and bad not in r.text
    assert asked == [bad] and not env.exists() and not s.live_possible


@pytest.mark.parametrize("junk", ["", "   ", "short", "has spaces in the middle of it 0123456789", "0123456789abcdef0123456789abcde!", "x" * 65, "ODDS_API_KEY=0123456789abcdef0123456789abcdef", GOOD + "\nIRIDIUM_ALLOW_REMOTE=1"])
def test_something_that_is_not_a_key_is_refused_before_it_goes_anywhere(desk, junk):
    _app, c, s, env, asked = desk
    r = c.post("/api/key", json={"key": junk})
    assert r.status_code == 400 and "does not look like an Odds API key" in r.json()["detail"]
    assert asked == [] and not env.exists() and not s.live_possible


@pytest.mark.parametrize("why,status", [("unreachable", 502), ("busy", 502), ("error", 502)])
def test_when_the_provider_cannot_be_asked_nothing_is_saved(desk, monkeypatch, why, status):
    _app, c, s, env, _asked = desk
    monkeypatch.setattr(apikey, "ASK", lambda key, timeout=10.0: {"ok": False, "why": why})
    r = c.post("/api/key", json={"key": GOOD})
    assert r.status_code == status and "not saved" in r.json()["detail"] and GOOD not in r.text
    assert not env.exists() and not s.live_possible


def test_every_other_line_of_the_env_file_is_left_as_it_was(desk):
    _app, c, _s, env, _asked = desk
    env.write_text("# my settings\nBANKROLL=2500\nODDS_API_KEY=\n\nNTFY_TOPIC=iridium-x7q2-blue   # phone alerts\nexport ODDS_API_KEY=oldoldoldoldoldoldoldoldoldoldold\nKELLY_FRACTION=0.25\n", encoding="utf-8")
    assert c.post("/api/key", json={"key": GOOD}).status_code == 200
    assert env.read_text(encoding="utf-8") == f"# my settings\nBANKROLL=2500\nODDS_API_KEY={GOOD}\n\nNTFY_TOPIC=iridium-x7q2-blue   # phone alerts\nKELLY_FRACTION=0.25\n"
    assert c.post("/api/key", json={"key": OTHER}).status_code == 200          # replacing it later
    assert f"ODDS_API_KEY={OTHER}\n" in env.read_text(encoding="utf-8") and GOOD not in env.read_text(encoding="utf-8")
    assert not env.with_name(env.name + ".tmp").exists()


def test_a_desk_forced_to_demo_stays_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("IRIDIUM_ENV_FILE", str(tmp_path / "scratch.env"))
    monkeypatch.setenv("ODDS_API_KEY", "")
    monkeypatch.setattr(apikey, "ASK", lambda key, timeout=10.0: {"ok": True, "why": "", "remaining": 500, "used": 0})
    s = Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", demo=True)
    body = create_app(s).client().post("/api/key", json={"key": GOOD}).json()
    assert body["ok"] is True and body["mode"] == "demo" and s.mode() == "demo"   # saved, but live is never switched on behind a forced demo


def test_the_real_env_file_is_never_touched(desk):
    _app, c, _s, env, _asked = desk
    real = config.ROOT / ".env"
    before = real.read_bytes() if real.exists() else None
    assert apikey.env_path() == env and env != real
    c.post("/api/key", json={"key": GOOD})
    assert (real.read_bytes() if real.exists() else None) == before


def test_the_only_place_the_key_is_sent_is_the_odds_api(monkeypatch):
    calls = []

    class Reply:
        status = 200
        headers = {"x-requests-remaining": "480", "x-requests-used": "20"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout=None, context=None):
        calls.append(req.full_url)
        return Reply()
    monkeypatch.setattr(apikey.urllib.request, "urlopen", fake_open)
    out = apikey.ask_provider(GOOD)
    assert out == {"ok": True, "why": "", "remaining": 480, "used": 20}
    assert len(calls) == 1
    u = urllib.parse.urlsplit(calls[0])
    assert (u.scheme, u.netloc, u.path) == ("https", "api.the-odds-api.com", "/v4/sports")
    assert urllib.parse.parse_qs(u.query) == {"apiKey": [GOOD]}


def test_a_network_failure_keeps_only_the_kind_of_error(monkeypatch):
    def boom(req, timeout=None, context=None):
        raise OSError(f"could not open {req.full_url}")          # the text holds the key; it must not travel
    monkeypatch.setattr(apikey.urllib.request, "urlopen", boom)
    out = apikey.ask_provider(GOOD)
    assert out == {"ok": False, "why": "unreachable", "kind": "OSError"} and GOOD not in json.dumps(out)


def test_it_needs_the_session_token_like_every_other_change(desk):
    app, _c, s, env, asked = desk
    srv = app.serve("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        def post(headers):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            body = json.dumps({"key": GOOD}).encode()
            conn.request("POST", "/api/key", body=body, headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json", "Content-Length": str(len(body)), **headers})
            r = conn.getresponse()
            out = (r.status, r.read())
            conn.close()
            return out
        assert post({})[0] == 403                               # no token: refused before the key is even read
        assert post({"X-Iridium-Token": "not-the-token"})[0] == 403
        assert asked == [] and not env.exists() and not s.live_possible
        assert post({"X-Iridium-Token": app.token})[0] == 200
        assert asked == [GOOD] and env.exists()
    finally:
        srv.shutdown()


def test_clear_key_removes_it_from_the_file_and_the_running_app_and_nothing_else(desk):
    _app, c, s, env, asked = desk
    env.write_text("BANKROLL=2500\n", encoding="utf-8")
    assert c.post("/api/key", json={"key": GOOD}).status_code == 200 and s.live_possible
    r = c.post("/api/key/clear", json={})
    assert r.status_code == 200 and r.json()["live_possible"] is False and r.json()["mode"] == "demo"
    assert env.read_text(encoding="utf-8") == "BANKROLL=2500\nODDS_API_KEY=\n"       # the other line stays; the key is gone
    assert not s.live_possible and c.get("/api/status").json()["live_possible"] is False
    assert asked == [GOOD]                                      # clearing never contacts the provider
    assert GOOD not in r.text
