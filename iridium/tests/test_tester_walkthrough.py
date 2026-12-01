"""IRI-115/117: the fresh-tester walkthrough fixes (one banner and one "Done." from install, plain labels, honest cost line)."""
import inspect
from pathlib import Path

from iridium import cli
from iridium.data import http as http_mod

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_JS = ROOT / "iridium" / "dashboard" / "static" / "js" / "pages" / "settings.js"


def _offline(monkeypatch, tmp_path):
    monkeypatch.setenv("IRIDIUM_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli.default_settings, "odds_api_key", "")
    monkeypatch.setattr(cli.default_settings, "db_path", tmp_path / "iridium.sqlite")

    def no_net(self, *a, **k):
        raise OSError("offline in tests")
    monkeypatch.setattr(http_mod.Http, "request", no_net)


def test_doctor_prints_its_banner_alone_but_not_when_install_already_did(monkeypatch, tmp_path, capsys):
    _offline(monkeypatch, tmp_path)
    head = cli.banner().strip().splitlines()[-1].strip()
    assert cli.main(["doctor"]) == 0
    assert capsys.readouterr().out.count(head) == 1
    assert cli.main(["doctor", "--no-banner"]) == 0
    out = capsys.readouterr().out
    assert head not in out and "mode: demo" in out


def test_install_asks_for_no_second_banner_and_no_second_done():
    src = (ROOT / "install.py").read_text(encoding="utf-8")
    assert 'cli_main(["doctor", "--no-banner"])' in src
    assert "make_app.build(standalone=False)" in src
    assert "'ODDS_API_KEY missing' just means demo mode" in src
    assert "Done. Next: double-click the Iridium shortcut on your Desktop, then press Scan (top right)." in src
    import make_app
    assert inspect.signature(make_app.build).parameters["standalone"].default is True


def test_first_run_dialog_label_and_first_save_toast():
    js = SETTINGS_JS.read_text(encoding="utf-8")
    assert "Unit: One Normal Bet ($)<input name=\"unit_size\"" in js and ">1u ($)<input" not in js
    assert 'was && was.setup_done ? "Saved. The board is re-read for your venues and limits; no credits used." : "Saved. Now press Scan (top right) to see the demo board."' in js


def test_readme_points_at_the_shortcut_and_makes_no_all_day_promise():
    md = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "the file to open is **Iridium (shortcut)**" in md
    assert "Leave the other fields at their defaults if you are unsure." in md
    assert "plenty for all-day scanning" not in md
    assert "the $30 plan, 20,000 credits, covers about 20 scans a day" in md
