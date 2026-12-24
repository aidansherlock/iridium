"""penaltyblog against Iridium's devig, the shape every result file shares, and the walls around the folder."""
import json
import re
from pathlib import Path

import pytest

import common
import devig_agreement

APP = common.APP_ROOT / "iridium"


def test_penaltyblog_agrees_with_iridium_power_and_shin():
    doc = devig_agreement.build()
    rows = doc["data"]["table"]
    assert [(r["method"], r["shape"]) for r in rows] == [("power", "two_way"), ("power", "three_way"), ("shin", "two_way"), ("shin", "three_way")]
    for r in rows:
        assert r["markets"] >= 100 and r["penaltyblog_errors"] == 0
        assert r["max_abs_diff"] <= devig_agreement.TOLERANCE, r["worst_case"]
    assert doc["data"]["all_within_tolerance"] and "| power | two-way |" in devig_agreement.markdown(doc)


def test_the_judge_is_given_a_known_answer():
    # Two-way, 1.90 and 1.90: the two sides are the same, so any devig must return exactly one half each.
    import penaltyblog as pb
    from iridium.core import devig
    for method in ("power", "shin"):
        assert getattr(devig, method)([1 / 1.9, 1 / 1.9]) == pytest.approx([0.5, 0.5], abs=1e-9)
        assert list(pb.implied.calculate_implied([1.9, 1.9], method=method).probabilities) == pytest.approx([0.5, 0.5], abs=1e-9)


def test_envelope_and_write(tmp_path):
    doc = common.envelope("thing", 1, {"from": None, "to": None, "n": 0, "environment": "demo", "source": common.source_label("demo")}, {"m": 1}, {"d": None})
    assert list(doc) == ["schema", "version", "generated_at", "inputs", "method", "data"]
    assert doc["inputs"]["source"] == "synthetic demo data" and doc["generated_at"].endswith("+00:00")
    path = common.write(doc, str(tmp_path / "out"), str(tmp_path / "copy"))
    assert path.name == "thing.v1.json" and json.loads((tmp_path / "copy" / "thing.v1.json").read_text()) == doc
    with pytest.raises(ValueError):
        common.envelope("thing", 1, {"from": None}, {}, {})
    with pytest.raises(ValueError):                              # a NaN can never reach a result file
        common.write(dict(doc, data={"x": float("nan")}), str(tmp_path / "out"))
    assert common.num(float("inf")) is None and common.num(None) is None and common.num(0) == 0.0


def test_an_app_checkouts_own_data_file_is_refused(tmp_path):
    (tmp_path / "iridium").mkdir()
    (tmp_path / "data").mkdir()
    owner = tmp_path / "data" / "iridium.sqlite"
    owner.write_bytes(b"")
    with pytest.raises(SystemExit, match="refused"):
        common.open_readonly(str(owner))
    with pytest.raises(SystemExit, match="no database"):
        common.open_readonly(str(tmp_path / "missing.sqlite"))


def test_the_database_is_opened_read_only(db):
    import sqlite3
    path, _ = db
    con = common.open_readonly(str(path))
    with pytest.raises(sqlite3.OperationalError):
        con.execute("INSERT INTO events VALUES ('x', 'nba', 'now', 'demo')")


def test_the_app_never_imports_research():
    # iridium/engine/research.py is the app's own module, reached by relative imports; a top-level `research` import would be this folder.
    bad = [str(p) for p in APP.rglob("*.py") if re.search(r"^\s*(from|import)\s+research\b", p.read_text(encoding="utf-8", errors="replace"), re.M)]
    assert bad == []


def test_every_schema_file_names_its_result():
    for name in ("quotes_asof", "devig_agreement", "clv_bootstrap", "calibration"):
        schema = json.loads((common.RESEARCH / "schemas" / f"{name}.v1.schema.json").read_text(encoding="utf-8"))
        assert schema["properties"]["schema"]["const"] == name and schema["properties"]["version"]["const"] == 1
        assert schema["required"] == ["schema", "version", "generated_at", "inputs", "method", "data"]


def _required_present(schema, value, where="$"):
    """A small structural check (no validator is installed): every key a schema marks required is there, all the way down."""
    missing = []
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                missing.append(f"{where}.{key}")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                missing += _required_present(sub, value[key], f"{where}.{key}")
    elif isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            missing += _required_present(schema["items"], item, f"{where}[{i}]")
    return missing


def test_results_carry_every_key_their_schema_requires(db):
    import calibration
    import clv_bootstrap
    import quotes_asof
    path, con = db
    con.execute("INSERT INTO events VALUES ('e', 'nba', '2026-12-20T20:00:00+00:00', 'demo')")
    con.executemany("INSERT INTO quotes (id, event_id, ts, book, market, outcome, decimal) VALUES (?,?,?,?,?,?,?)",
                    [(1, "e", "2026-12-20T18:00:00+00:00", "pinnacle", "h2h", "A", 1.9), (2, "e", "2026-12-20T18:05:00+00:00", "kalshi", "h2h", "A", 2.0)])
    con.executemany("INSERT INTO signal_ledger (fired_at, environment, run_id, event_id, pin_fair_at_fire, clv_points, close_status, result) VALUES (?,?,?,?,?,?,?,?)",
                    [("2026-12-20T18:00:00+00:00", "demo", "demo", "e", 0.5, 0.01, "qualified", "WIN"), ("2026-12-21T18:00:00+00:00", "demo", "demo", "f", 0.4, 0.02, "qualified", "LOSS")])
    con.commit()
    ro = common.open_readonly(str(path))
    docs = [quotes_asof.build(ro, "demo"), devig_agreement.build(), clv_bootstrap.build(ro, "demo", 200), calibration.build(ro, "demo")]
    for doc in docs:
        schema = json.loads((common.RESEARCH / "schemas" / f"{doc['schema']}.v{doc['version']}.schema.json").read_text(encoding="utf-8"))
        assert _required_present(schema, doc) == []
        json.dumps(doc, allow_nan=False)
