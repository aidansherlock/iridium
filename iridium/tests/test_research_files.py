"""The research result files are read as written, and a file the app does not know is refused, never drawn."""
import json

from iridium.engine import research_files as rf


def _write(folder, name, **over):
    d = {"schema": name.split(".")[0], "version": 1, "generated_at": "2026-12-24T03:41:40+00:00",
         "inputs": {"from": "2026-12-14", "to": "2026-12-22", "n": 2, "environment": "demo"}, "method": {"confidence_level": 0.95},
         "data": {"orders": {"points": [{"t": "2026-12-14", "n": 2, "n_games": 2, "mean": 0.01, "lo": 0.0, "hi": 0.02, "interval": "ok", "too_few": True}]}}}
    d.update(over)
    (folder / "research").mkdir(exist_ok=True)
    (folder / "research" / name).write_text(json.dumps(d), encoding="utf-8")


def test_a_known_file_comes_back_word_for_word(tmp_path):
    _write(tmp_path, "clv_bootstrap.v1.json")
    got = rf.read_all(tmp_path, "demo")
    assert got["clv"]["why"] is None
    assert got["clv"]["file"]["data"]["orders"]["points"][0] == {"t": "2026-12-14", "n": 2, "n_games": 2, "mean": 0.01, "lo": 0.0, "hi": 0.02, "interval": "ok", "too_few": True}
    assert got["calibration"] == {"file": None, "why": "no result file"}


def test_a_file_for_another_ledger_or_another_version_is_refused(tmp_path):
    _write(tmp_path, "clv_bootstrap.v1.json")
    assert rf.read_all(tmp_path, "live")["clv"] == {"file": None, "why": "result is for the demo ledger"}
    _write(tmp_path, "clv_bootstrap.v1.json", version=2)
    assert rf.read_all(tmp_path, "demo")["clv"] == {"file": None, "why": "unknown schema or version"}
    _write(tmp_path, "calibration.v1.json", schema="something_else")
    assert rf.read_all(tmp_path, "demo")["calibration"] == {"file": None, "why": "unknown schema or version"}
    (tmp_path / "research" / "calibration.v1.json").write_text("{not json", encoding="utf-8")
    assert rf.read_all(tmp_path, "demo")["calibration"] == {"file": None, "why": "file is not readable JSON"}


def test_the_app_reads_files_and_never_imports_the_research_code():
    src = open(rf.__file__, encoding="utf-8").read()
    assert "import research" not in src and "from research" not in src and "duckdb" not in src
