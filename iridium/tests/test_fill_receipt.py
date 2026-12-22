"""The shareable fill receipt: one graded fill of the user's own export as a few lines of text they can paste somewhere.
It carries prices and points only: no contract count, no dollars, no account or fill id, no time of day. The figures are
worked by hand here. An export has no order book in it, so depth is not on the receipt at all."""
from typing import Any, Dict

from iridium.engine import autopsy


def row(**over: Any) -> Dict[str, Any]:
    # 49c paid, 1.75c of fee per contract, Pinnacle 52.57% at the fill and 53.40% at the close
    base: Dict[str, Any] = {"fill_uid": "acct-778-fill-9", "event_id": "ev1", "ticker": "KXNBAGAME-26DEC01BOSNYK-BOS", "side": "yes", "fill_ts": "2026-12-01T23:41:07+00:00",
                            "contracts": 250.0, "price_dollars": 0.49, "all_in": 0.5075, "fee_role": "taker", "entry_fair": 0.5257, "post_fair": 0.53, "close_fair": 0.534,
                            "clv": 0.534 - 0.5075, "gap": 0.5257 - 0.5075, "post_tipoff_snipe": False, "picked_off": False, "reasons": [], "realized_pnl": 123.45, "settled_payout": 1.0}
    base.update(over)
    return base


def test_the_receipt_is_the_hand_worked_figures_and_nothing_that_names_the_trader():
    r = autopsy.fill_receipt(row())
    assert (r["price_cents"], r["fee_cents"], r["all_in_cents"], r["clv_pts"], r["gap_pts"]) == (49.0, 1.75, 50.75, 2.65, 1.82)
    assert r["text"].splitlines() == [
        "Iridium fill receipt",
        "KXNBAGAME-26DEC01BOSNYK-BOS · YES · 1 Dec 2026 · crossing (taker)",
        "Price 49.00¢ · fee 1.75¢ per contract · all-in 50.75¢",
        "Pinnacle no-vig at the fill 52.57% · at the close 53.40%",
        "Against the close: +2.65 points (close less all-in price)",
        "One fill says little on its own. General information, not advice.",
    ]
    blob = repr(r)
    for private in ("250", "123.45", "acct-778", "ev1", "23:41", "$"):
        assert private not in blob, private


def test_an_unknown_fee_reads_na_and_is_never_a_zero():
    r = autopsy.fill_receipt(row(all_in=None, clv=None, gap=None, fee_role="unknown"))
    assert r["fee_cents"] is None and r["all_in_cents"] is None and r["clv_pts"] is None
    assert "fee N/A · all-in N/A" in r["text"] and "Against the close: N/A (the fee is not known)" in r["text"] and "role N/A" in r["text"]
    assert "0.00" not in r["text"]


def test_a_fill_after_the_start_has_no_closing_line_and_a_negative_uses_a_real_minus():
    late = autopsy.fill_receipt(row(clv=None, post_tipoff_snipe=True))
    assert late["clv_pts"] is None and "Against the close: N/A (filled after the start, so there is no closing line)" in late["text"]
    worse = autopsy.fill_receipt(row(close_fair=0.50, clv=0.50 - 0.5075, fee_role="maker_zero"))
    assert worse["clv_pts"] == -0.75 and "Against the close: −0.75 points" in worse["text"] and "resting (maker)" in worse["text"]


def test_a_split_settlement_and_a_demo_fill_say_so():
    split = autopsy.fill_receipt(row(settled_payout=0.5))
    assert "Settled at a split payout (0.50). Venues can settle a tie or overtime differently: read the market's rules." in split["text"]
    demo = autopsy.fill_receipt(row(), demo=True)
    assert demo["label"] == "Synthetic demo data" and demo["text"].splitlines()[1] == "Synthetic demo data"


def test_every_graded_fill_in_a_report_carries_its_receipt(tmp_path):
    from iridium.data.store import Store
    store = Store(tmp_path / "t.sqlite")
    report = autopsy.analyze_batch(store, autopsy.seed_demo_autopsy(store))
    log = report["pinnacle"]["log"]
    assert log and all(r["receipt"]["text"].splitlines()[1] == "Synthetic demo data" for r in log)
    assert any(r["receipt"]["clv_pts"] is None for r in log)         # the demo has fills after the start


def test_the_page_offers_the_receipt_the_server_wrote_and_works_nothing_out_itself():
    from pathlib import Path
    page = (Path(autopsy.__file__).resolve().parents[1] / "dashboard" / "static" / "js" / "pages" / "autopsy.js").read_text(encoding="utf-8")
    assert 'copyBtn(r.receipt.text, "Copy receipt", "Receipt copied: prices and points only")' in page
