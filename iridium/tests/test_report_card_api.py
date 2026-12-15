"""The report card through the server and the command line: one import route, the user's own file, nothing sent anywhere."""
from iridium import cli
from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import tradehistory as th
from iridium.tests.test_monopoly_api import app  # noqa: F401  the same small app
from iridium.tests.test_trade_history import DIR, KALSHI, POLY


def send(c, text, name):
    return c.post("/api/autopsy/import", {"filename": name, "content": text})


def test_one_drop_takes_either_venues_file_and_returns_the_card(app):  # noqa: F811
    c = app.client()
    k, p = send(c, KALSHI, "k.csv").json(), send(c, POLY, "trades.csv").json()
    assert k["trades"] == {"new_fills": 6, "known_fills": 0, "venue": "kalshi"} and k["autopsy"]["batch"]["row_count"] == 6
    assert p["trades"]["new_fills"] == 4 and p["batch_id"] is None and p["autopsy"] is None        # the older fill detail reads Kalshi only
    assert p["card"]["totals"]["fills"] == 10 and [v["key"] for v in p["card"]["totals"]["venues"]] == ["kalshi", "polymarket_us"]
    assert c.get("/api/trades/card").json() == p["card"]


def test_the_same_file_again_adds_no_trade_and_no_second_batch(app):  # noqa: F811
    c = app.client()
    a, b = send(c, KALSHI, "k.csv").json(), send(c, KALSHI, "k.csv").json()
    assert b["trades"]["new_fills"] == 0 and b["batch_id"] == a["batch_id"] and len(c.get("/api/autopsy").json()["batches"]) == 1


def test_the_balance_is_compared_and_nonsense_is_refused(app):  # noqa: F811
    c = app.client()
    send(c, KALSHI, "k.csv")
    assert c.get("/api/trades/card?balance=100").json()["cash"]["balance"] == 100
    assert c.get("/api/trades/card?balance=abc").status_code == 400
    assert c.get("/api/trades/card?venue=kalshi").json()["venue"] == "kalshi" and c.get("/api/trades/card?venue=nope").status_code == 400


def test_the_sample_never_mixes_with_real_trades(app):  # noqa: F811
    c = app.client()
    demo = c.post("/api/autopsy/demo").json()["card"]
    assert demo["is_demo"] and demo["totals"]["fills"] == 24 and demo["closing"]["venue"]["bets"] > 0
    real = send(c, KALSHI, "k.csv").json()["card"]
    assert not real["is_demo"] and real["totals"]["fills"] == 6
    assert c.post("/api/autopsy/demo").json()["card"]["totals"]["fills"] == 24 and c.get("/api/trades/card").json()["totals"]["fills"] == 6


def test_asking_the_venues_is_refused_outside_personal_mode(app):  # noqa: F811
    c = app.client()
    send(c, KALSHI, "k.csv")
    assert c.get("/api/trades/card").json()["fetch"]["allowed"] is False
    r = c.post("/api/trades/fetch")
    assert r.status_code == 403 and "permission" in r.json()["detail"]


def test_delete_removes_the_history_and_the_imported_files(app):  # noqa: F811
    c = app.client()
    send(c, KALSHI, "k.csv")
    assert c.delete("/api/trades").status_code == 200
    assert c.get("/api/trades/card").json()["totals"]["bets"] == 0 and c.get("/api/autopsy").json()["batches"] == []


def test_the_command_reads_a_file_and_prints_totals_not_rows(tmp_path, capsys):
    args = cli.build_parser().parse_args(["import-trades", str(DIR / "kalshi_recent_activity.csv")])
    assert args.fn(args, Settings(db_path=tmp_path / "c.sqlite")) == 0
    out = capsys.readouterr().out
    assert "6 new" in out and "KXMLB" not in out and len(th.fills(Store(tmp_path / "c.sqlite"))) == 6
