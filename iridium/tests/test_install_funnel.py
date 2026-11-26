"""IRI-70: install funnel stamps (setup -> first launch -> first scan) and the plain START_FAILED note."""
import json

from iridium import config
from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.features import funnel


def _point_data_dir(monkeypatch, path):
    """Funnel stamps follow config.DATA_DIR (resolved once at import; tests override it)."""
    path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("IRIDIUM_DATA_DIR", str(path))
    monkeypatch.setattr(config, "DATA_DIR", path)


def test_stamps_are_once_only_and_report_seconds(tmp_path, monkeypatch):
    _point_data_dir(monkeypatch, tmp_path)
    a = funnel.stamp("install_started", when="2026-11-21T12:00:00Z")
    b = funnel.stamp("install_started", when="2026-11-21T12:99:00Z")          # second call must not overwrite
    assert a["install_started"] == b["install_started"] == "2026-11-21T12:00:00Z"
    funnel.stamp("first_launch", when="2026-11-21T12:05:00Z")
    out = funnel.stamp("first_scan", when="2026-11-21T12:08:00Z")
    assert out["stage"] == "scanned"
    assert out["seconds_install_to_launch"] == 300
    assert out["seconds_launch_to_scan"] == 180
    assert out["seconds_install_to_scan"] == 480
    raw = json.loads((tmp_path / "install_funnel.json").read_text(encoding="utf-8"))
    assert set(raw) >= {"install_started", "first_launch", "first_scan"}


def test_diagnostics_include_the_funnel_and_a_demo_scan_closes_it(tmp_path, monkeypatch):
    _point_data_dir(monkeypatch, tmp_path)
    funnel.stamp("install_started", when="2026-11-21T10:00:00Z")
    app = create_app(Settings(db_path=tmp_path / "t.sqlite", odds_api_key=""))
    funnel.stamp("first_launch", app.store, when="2026-11-21T10:01:00Z")
    assert app.client().post("/api/scan?sports=nba&mode=demo").status_code == 200
    d = app.client().get("/api/diagnostics").json()
    f = d["install_funnel"]
    assert f["stage"] == "scanned" and f["install_started"] and f["first_launch"] and f["first_scan"]
    assert f["seconds_install_to_scan"] is not None and f["seconds_install_to_scan"] >= 0
    assert "odds_api_key" not in json.dumps(d).lower() or d["settings"]["odds_api_configured"] is False


def test_stamps_land_in_config_data_dir_when_app_folder_not_writable(tmp_path, monkeypatch):
    """IRI-108: when config falls back off a non-writable app folder, funnel stamps follow DATA_DIR."""
    app_data = tmp_path / "Program Files" / "Iridium" / "data"
    app_data.mkdir(parents=True)
    # What config.py sets after ROOT/data.mkdir raises OSError (e.g. Program Files).
    fallback = tmp_path / "home" / "Iridium" / "data"
    fallback.mkdir(parents=True)
    monkeypatch.delenv("IRIDIUM_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "DATA_DIR", fallback)

    out = funnel.stamp("install_started", when="2026-11-21T15:00:00Z")
    assert out["install_started"] == "2026-11-21T15:00:00Z"
    assert funnel._data_dir() == fallback
    stamp_path = fallback / "install_funnel.json"
    assert stamp_path.is_file()
    assert json.loads(stamp_path.read_text(encoding="utf-8"))["install_started"] == "2026-11-21T15:00:00Z"
    assert not (app_data / "install_funnel.json").exists()


def test_start_failed_file_names_python_and_unblock(tmp_path):
    p = funnel.write_start_failed(tmp_path, "Python could not load Iridium.", "ImportError: no module")
    text = p.read_text(encoding="utf-8")
    assert "Add python.exe to PATH" in text and "Unblock" in text and "py -3 install.py" in text
    assert "ImportError" in text


def test_successful_launch_clears_stale_start_failed(tmp_path):
    """IRI-107: a later good start must remove START_FAILED.txt so it cannot mislead the next read."""
    failed = funnel.write_start_failed(tmp_path, "Earlier launch failed.", "ImportError: stale")
    assert failed.is_file() and "Earlier launch failed" in failed.read_text(encoding="utf-8")
    assert funnel.clear_start_failed(tmp_path) is True
    assert not failed.exists()
    assert funnel.clear_start_failed(tmp_path) is False  # already gone; second call is a no-op


def test_start_failed_names_the_real_zip_file(tmp_path):
    from iridium import __version__
    text = funnel.write_start_failed(tmp_path, "x").read_text(encoding="utf-8")
    assert f"iridium-{__version__}.zip" in text and "Iridium.zip" not in text
