"""Paper orders report CLV vs the close from their linked decisions; under 30 qualified closes there is no CI."""
from iridium.data.store import Store
from iridium.engine import paper


def _store(tmp_path):
    return Store(tmp_path / "t.sqlite")


def _decision(st, clv, status):
    st.execute("INSERT INTO decisions(created,environment,run_id,event_id,selection_key,clv_points,close_status,close_fair) VALUES('2026-01-01','live','live','e','k',?,?,?)",
               (clv, status, 0.5 if clv is not None else None))
    return int(st.query("SELECT MAX(id) FROM decisions")[0][0])


def _order(st, i, decision_id):
    st.execute("INSERT INTO paper_orders(created,environment,run_id,decision_id,event_id,selection_key,decimal,stake,status) VALUES('2026-01-01','live','live',?,?,?,2.0,10,'open')",
               (decision_id, "e%d" % i, "k%d" % i))


def test_report_clv_from_linked_decisions(tmp_path):
    st = _store(tmp_path)
    _order(st, 1, _decision(st, 0.02, "qualified"))
    _order(st, 2, _decision(st, -0.01, "qualified"))
    _order(st, 3, None)
    c = paper.report(st, "live")["clv"]
    assert c["n_orders"] == 3
    assert c["n_with_qualified_close"] == 2
    assert abs(c["mean_clv_points"] - 0.005) < 1e-9
    assert abs(c["median_clv_points"] - 0.005) < 1e-9
    assert c["beat_close_share"] == 0.5
    assert c["ci95"] is None and c["ci95_status"] == "not enough data"


def test_unqualified_close_is_not_counted(tmp_path):
    st = _store(tmp_path)
    _order(st, 1, _decision(st, 0.03, "unqualified"))
    c = paper.report(st, "live")["clv"]
    assert c["n_orders"] == 1 and c["n_with_qualified_close"] == 0
    assert c["mean_clv_points"] is None and c["beat_close_share"] is None


def test_ci_at_30_qualified_closes(tmp_path):
    st = _store(tmp_path)
    for i in range(30):
        _order(st, i, _decision(st, 0.01 * ((i % 5) - 2), "qualified"))
    c = paper.report(st, "live")["clv"]
    assert c["n_with_qualified_close"] == 30 and c["ci95_status"] == "ok"
    lo, hi = c["ci95"]
    assert lo <= c["mean_clv_points"] <= hi
    assert paper.report(st, "live")["clv"]["ci95"] == [lo, hi]     # fixed seed: same data, same interval


def test_paper_clv_tile_copy():
    """IRI-112 #13: the tile says what it counts ("With A Close", not "Orders Closed", which reads as settled),
    the unit is not repeated in the label, and the empty state is a sentence, not a row of N/As."""
    from pathlib import Path
    js = (Path(paper.__file__).resolve().parents[1] / "dashboard" / "static" / "js" / "pages" / "performance.js").read_text(encoding="utf-8")
    line = next(l for l in js.splitlines() if 'T("paper_clv"' in l)
    assert "Orders Closed" not in line and "With A Close" in line
    assert 'T("paper_clv", "Avg. Paper CLV")' in line
    assert "No Qualified Closes Yet" in line


def test_an_order_at_a_venue_that_settles_by_another_rule_is_not_counted_as_a_close(tmp_path):
    """Orders sealed before the settlement-basis rule stay in the ledger; their close against Pinnacle is not a comparison."""
    st = _store(tmp_path)
    for i, venue in enumerate(("onexbet", "draftkings")):
        st.execute("INSERT INTO paper_orders(created,environment,run_id,decision_id,event_id,selection_key,decimal,stake,status,sport,market,venue) VALUES('2026-01-01','live','live',?,?,?,2.0,10,'open','nhl','totals',?)",
                   (_decision(st, 0.06 if venue == "onexbet" else 0.01, "qualified"), "e%d" % i, "k%d" % i, venue))
    c = paper.report(st, "live")["clv"]
    assert c["n_orders"] == 2 and c["n_not_comparable"] == 1 and c["n_with_qualified_close"] == 1
    assert abs(c["mean_clv_points"] - 0.01) < 1e-9
