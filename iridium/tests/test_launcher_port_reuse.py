"""IRI-109: launcher reuses a preferred-port instance only when it is this install folder."""
import os
import sys
from pathlib import Path

import pytest

from iridium import config
from iridium.config import Settings
from iridium.dashboard.server import create_app

# Import the launcher without auto-running (Iridium.exe path uses import-as-main).
os.environ.setdefault("IRIDIUM_LAUNCHER_NOAUTORUN", "1")
# Ensure the app folder is on path the way Iridium.exe / Start Iridium.py do.
_APP = Path(__file__).resolve().parents[2]
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))
import iridium_launcher as launcher  # noqa: E402


def test_status_reports_resolved_app_dir(tmp_path):
    app = create_app(Settings(db_path=tmp_path / "t.sqlite", odds_api_key=""))
    status = app.client().get("/api/status").json()
    assert status["product"] == "Iridium"
    assert Path(status["app_dir"]).resolve() == config.ROOT.resolve()


def test_same_install_requires_matching_app_dir(tmp_path):
    here = tmp_path / "this"
    other = tmp_path / "other"
    here.mkdir()
    other.mkdir()
    assert launcher._same_install({"app_dir": str(here)}, str(here)) is True
    assert launcher._same_install({"app_dir": str(other)}, str(here)) is False
    assert launcher._same_install({"product": "Iridium"}, str(here)) is False  # no app_dir: refuse


def test_reuse_url_only_when_same_folder(tmp_path, monkeypatch):
    here = str((tmp_path / "v2").resolve())
    other = str((tmp_path / "v1").resolve())
    (tmp_path / "v2").mkdir()
    (tmp_path / "v1").mkdir()

    monkeypatch.setattr(
        launcher, "_iridium_status",
        lambda host, port: {"product": "Iridium", "app_dir": other},
    )
    assert launcher._reuse_url("127.0.0.1", 8765, here) is None

    monkeypatch.setattr(
        launcher, "_iridium_status",
        lambda host, port: {"product": "Iridium", "app_dir": here},
    )
    assert launcher._reuse_url("127.0.0.1", 8765, here) == "http://127.0.0.1:8765/"

    monkeypatch.setattr(launcher, "_iridium_status", lambda host, port: None)
    assert launcher._reuse_url("127.0.0.1", 8765, here) is None


def test_pick_port_skips_a_port_that_already_accepts(monkeypatch):
    """After refusing another folder on the preferred port, the next pick must not reuse it."""
    preferred = 8765

    def present(host, port):
        return port == preferred

    monkeypatch.setattr(launcher, "_listener_present", present)
    monkeypatch.setattr(launcher, "_port_free", lambda host, port: True)
    assert launcher._pick_port("127.0.0.1", preferred) == preferred + 1
