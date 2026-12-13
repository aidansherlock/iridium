"""The demo's Track Record shows a labelled sample when the demo ledger has no call in it, so a visitor can see what a graded
record looks like. The sample is a constant in the code: it is never written to the sealed decisions table, it is never in the
CSV, and a live ledger never carries it. The summary figures are worked by hand here."""
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.dashboard import server
from iridium.engine import audit_ledger

A = pytest.approx


def test_the_sample_is_labelled_and_its_summary_is_the_hand_worked_one():
    s = audit_ledger.demo_sample()
    assert s["label"] == "Synthetic demo data" and s["environment"] == "demo" and len(s["rows"]) == 6
    m = s["summary"]
    # CLV points: +2.1, +0.8, -1.2, +1.5, unqualified, +0.4  ->  5 graded, 4 beat the close, average 3.6 / 5 = 0.72 points
    assert (m["calls"], m["graded_close"], m["beat_close"]) == (6, 5, 4) and m["beat_rate"] == A(0.8) and m["avg_clv_points"] == A(0.0072)
    assert (m["wins"], m["losses"], m["pushes"]) == (3, 2, 1)
    unq = [r for r in s["rows"] if r["close_status"] != "qualified"]
    assert len(unq) == 1 and unq[0]["close_fair"] is None and unq[0]["clv_points"] is None          # unknown, never zero
    assert any(r["result"] == "LOSS" and r["clv_points"] > 0 for r in s["rows"])                     # a good price can still lose
    assert [r["sport"] for r in audit_ledger.demo_sample("nfl")["rows"]] == ["nfl", "nfl"]


def test_only_an_empty_demo_ledger_carries_the_sample_and_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.setenv("IRIDIUM_DEMO", "1")
    app = server.create_app(Settings(db_path=tmp_path / "iridium.sqlite"))
    c = app.client()
    demo = c.get("/api/public-record?environment=demo").json()
    assert demo["summary"]["calls"] == 0 and demo["rows"] == [] and demo["sample"]["label"] == "Synthetic demo data"
    assert "sample" not in c.get("/api/public-record?environment=live").json()
    assert c.get("/api/public-record.csv?environment=demo").text.strip().count("\n") == 0             # the header only: the sample is not a record
    assert app.store.query("SELECT COUNT(*) AS n FROM decisions")[0]["n"] == 0


def test_the_page_draws_the_sample_under_its_label_and_offers_no_export_of_it():
    page = (Path(server.__file__).resolve().parent / "static" / "js" / "pages" / "record.js").read_text(encoding="utf-8")
    assert "const real = R.data, d = real.sample || real" in page and "Synthetic demo data" in page and "None of these calls was made" in page
    assert 'real.sample ? "" : `<a class="btn ghost sm"' in page
