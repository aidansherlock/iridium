"""
Iridium desktop launcher.

This is what runs when you double-click Iridium.exe (or Iridium.pyw). It:
  1. starts the dashboard server on your computer (127.0.0.1 only; nothing is exposed to the network),
  2. opens the dashboard in your default browser,
  3. keeps running in the background with no console window,
  4. stops itself when you press Quit in Settings, or a few minutes after the last browser tab is closed.

No third-party packages are used: the Python standard library is enough, which is what lets the
launcher be a renamed copy of the official, code-signed pythonw.exe (see make_app.py).

If something goes wrong there is no window to show it in, so everything is written to
data/launcher.log next to the app.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)

IDLE_MINUTES = float(os.environ.get("IRIDIUM_IDLE_MINUTES") or 10)             # stop this long after the last request (an open page polls every minute)
STARTUP_GRACE_MINUTES = float(os.environ.get("IRIDIUM_STARTUP_GRACE_MINUTES") or 3)  # never stop sooner than this after launch


def _log_path() -> str:
    d = os.environ.get("IRIDIUM_DATA_DIR") or os.path.join(APP_DIR, "data")
    try:
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "launcher.log")
    except OSError:
        return os.path.join(os.path.expanduser("~"), "iridium-launcher.log")


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n"
    try:
        with open(_log_path(), "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass
    if sys.stderr is not None:          # a console is attached (python, not pythonw): echo it
        try:
            sys.stderr.write(line)
        except Exception:
            pass


def _iridium_status(host: str, port: int) -> dict | None:
    """Status JSON when something on host:port answers as Iridium; otherwise None."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/status", timeout=1.5) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data.get("product") == "Iridium":
            return data
    except Exception:
        return None
    return None


def _same_install(status: dict, app_dir: str) -> bool:
    """True when the running instance reports this exact install folder."""
    remote = status.get("app_dir")
    if not remote:
        return False  # older build with no app_dir: cannot verify, so do not reuse
    try:
        return os.path.normcase(os.path.realpath(remote)) == os.path.normcase(os.path.realpath(app_dir))
    except OSError:
        return False


def _reuse_url(host: str, preferred: int, app_dir: str) -> str | None:
    """URL of a same-folder Iridium already on preferred, or None (start a new instance)."""
    status = _iridium_status(host, preferred)
    if status is None:
        return None
    if _same_install(status, app_dir):
        return f"http://{host}:{preferred}/"
    other = status.get("app_dir") or "another folder"
    log(f"port {preferred} already has Iridium from {other}; starting a new instance")
    return None


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _listener_present(host: str, port: int) -> bool:
    """True when something already accepts TCP on host:port (needed on Windows, where SO_REUSEADDR can make bind succeed anyway)."""
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def _pick_port(host: str, preferred: int) -> int:
    for p in [preferred] + list(range(preferred + 1, preferred + 20)):
        if _listener_present(host, p):
            continue
        if _port_free(host, p):
            return p
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url, new=2)
        log(f"opened {url}")
    except Exception as e:      # the server keeps running; the log has the address
        log(f"could not open a browser ({e}); open {url} yourself")


def main() -> int:
    log(f"launch: python {sys.version.split()[0]} at {sys.executable}; app dir {APP_DIR}")
    try:
        from iridium import __version__
        from iridium.config import Settings
        from iridium.dashboard.server import create_app
        from iridium.features import funnel
    except Exception:
        detail = traceback.format_exc()
        log("Iridium could not be imported:\n" + detail)
        try:
            from pathlib import Path
            # Funnel helper may itself have failed to import; write the plain file without it.
            failed = Path(APP_DIR) / "START_FAILED.txt"
            failed.write_text(
                "Iridium could not start (Python could not load the app).\n\n"
                "What usually fixes it:\n"
                "1. Install Python 3.10+ from https://www.python.org/downloads/ and tick \"Add python.exe to PATH\".\n"
                "2. Right-click the iridium-<version>.zip you downloaded > Properties > Unblock, then unzip into a new folder.\n"
                "3. Shift+right-click this folder > Open in Terminal, then run:  py -3 install.py\n\n"
                "See data/launcher.log for the full error.\n\n" + detail,
                encoding="utf-8",
            )
            log(f"wrote {failed}")
        except Exception:
            pass
        return 2

    funnel.stamp("first_launch")
    log(f"funnel: {funnel.summary().get('stage')}")

    settings = Settings()
    host, preferred = settings.host, settings.port

    from pathlib import Path as _Path

    reuse = _reuse_url(host, preferred, APP_DIR)
    if reuse:
        log(f"Iridium is already running on port {preferred}; opening it")
        if funnel.clear_start_failed(_Path(APP_DIR)):
            log("cleared stale START_FAILED.txt")
        _open_browser(reuse)
        return 0

    port = _pick_port(host, preferred)
    if port != preferred:
        log(f"port {preferred} is busy; using {port}")

    try:
        app = create_app(settings)
        srv = app.serve(host, port)
        try:
            funnel.stamp("first_launch", app.store)
        except Exception:
            pass
    except Exception:
        detail = traceback.format_exc()
        log("the server could not start:\n" + detail)
        funnel.write_start_failed(_Path(APP_DIR), "The dashboard server could not start.", detail)
        return 3

    if funnel.clear_start_failed(_Path(APP_DIR)):
        log("cleared stale START_FAILED.txt")

    url = f"http://{host}:{port}/"
    log(f"Iridium {__version__} ({settings.mode()} mode) listening on {url}")
    t = threading.Thread(target=srv.serve_forever, name="iridium-http", daemon=True)
    t.start()
    _open_browser(url)

    started = time.time()
    try:
        while t.is_alive():
            time.sleep(5)
            if app.state.get("shutdown"):
                log("quit requested from Settings")
                break
            idle_min = (time.time() - app.last_request) / 60.0
            up_min = (time.time() - started) / 60.0
            if idle_min >= IDLE_MINUTES and up_min >= STARTUP_GRACE_MINUTES:
                log(f"no browser tab has talked to Iridium for {idle_min:.0f} min; stopping")
                break
    except KeyboardInterrupt:
        log("interrupted")
    finally:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
    log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
elif os.environ.get("IRIDIUM_LAUNCHER_NOAUTORUN") != "1":
    # Imported by the "import iridium_launcher" line in iridium_app.pth while Iridium.exe starts up.
    # Run right away, then end the process: raising SystemExit inside start-up would look like a crash.
    _rc = main()
    try:
        sys.stdout and sys.stdout.flush()
        sys.stderr and sys.stderr.flush()
    except Exception:
        pass
    os._exit(_rc)
