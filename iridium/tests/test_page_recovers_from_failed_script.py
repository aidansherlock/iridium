"""The page is one entry script that imports about 56 others. If one of them does not arrive, nothing starts and the intro
stays up with nothing under it. A small plain script, loaded beside the entry script, reloads the page once and then says so.
The same guard lifts the intro plate when the intro's own script (introplay.js) is the one that did not arrive.
The behaviour itself is checked in a browser; this is the judge that the guard is on the page and can run at all."""
import re
import threading
import urllib.request
from pathlib import Path

from iridium.config import Settings
from iridium.dashboard.server import create_app

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
ENTRY = '<script type="module" src="/static/js/app.js"></script>'
GUARD = '<script src="/static/js/loadguard.js"></script>'


def text(path):
    return path.read_text(encoding="utf-8")


def test_the_guard_is_on_the_page_right_after_the_entry_script():
    # after it, and not deferred: it runs while the page is still being read, so it is listening before the entry script can fail
    assert ENTRY + "\n" + GUARD in text(STATIC / "index.html")


def test_the_guard_is_a_plain_script_that_needs_nothing_else():
    js = text(STATIC / "js" / "loadguard.js")
    # a module that fails to load takes every script that imports it down with it, so the guard imports and exports nothing
    assert not re.search(r"^\s*(import|export)\b", js, re.M)
    assert "import(" not in js
    assert 'addEventListener("error"' in js


def test_the_guard_reloads_once_and_only_once():
    js = text(STATIC / "js" / "loadguard.js")
    assert js.count("location.reload()") == 2               # the one automatic try, and the Reload button
    assert "sessionStorage" in js                           # what stops the automatic try from repeating


def test_the_guard_says_so_in_words_and_offers_a_reload():
    js = text(STATIC / "js" / "loadguard.js")
    assert "The desk did not finish loading. Reload to try again." in js
    assert '>Reload</button>' in js
    assert 'getElementById("intro-skip")' in js and "skip.click()" in js    # the intro video leaves first, so the message is never under it


def test_the_intro_plate_leaves_even_when_its_own_script_never_arrives():
    # the plate is in the page's markup and only introplay.js removes it; if that file does not arrive, the guard does it.
    # The line is outside the entry script's error handler: that handler never fires when only introplay.js is missing.
    js, play = text(STATIC / "js" / "loadguard.js"), text(STATIC / "js" / "introplay.js")
    lift = 'if (!window.irIntroDone) { var intro = document.getElementById("intro"); if (intro) intro.remove(); }'
    assert lift in js and js.index(lift) < js.index("if (!entry) return;") < js.index('addEventListener("error"')
    assert "window.irIntroDone = new Promise" in play            # set as introplay.js starts, before any early return
    assert play.index("window.irIntroDone = new Promise") < play.index("return")
    page = text(STATIC / "index.html")                          # the guard runs after introplay.js, so a script that arrived is never mistaken for a missing one
    assert page.index('<script src="/static/js/introplay.js"></script>') < page.index(GUARD)
    assert "e.stopImmediatePropagation();" in play              # no key reaches the app under the video (two listeners on document: stopPropagation is not enough)


def test_the_server_hands_the_guard_out_under_the_page_policy(tmp_path):
    app = create_app(Settings(db_path=tmp_path / "iridium.sqlite", kalshi_logger_enabled=False))
    srv = app.serve("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = "http://127.0.0.1:%d" % srv.server_address[1]
        with urllib.request.urlopen(base + "/static/js/loadguard.js", timeout=10) as r:
            assert r.status == 200 and r.headers["Content-Type"].startswith("text/javascript")
        with urllib.request.urlopen(base + "/", timeout=10) as r:
            assert "script-src 'self'" in r.headers["Content-Security-Policy"]      # no inline script was let in for this
    finally:
        app.state["shutdown"] = True
        srv.shutdown()
        srv.server_close()
