"""Do the research numbers agree with what the app already computes in the standard library?

    python compare_app.py <path to a scratch iridium.sqlite> [--environment demo]

Reads the same database twice: once through the research scripts, once through the app's own functions, which are
handed a read-only stand-in for the store (nothing is written). Prints one line per comparison and exits 1 on a
mismatch. The app's functions are imported read-only; the app never imports this folder.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from typing import Any, List, Optional, Sequence

# the app reads its settings when imported: give it an empty scratch folder and no key, never the owner's
os.environ.update(IRIDIUM_DATA_DIR=tempfile.mkdtemp(prefix="iridium-research-"), IRIDIUM_DEMO="1", ODDS_API_KEY="")

import calibration  # noqa: E402
import clv_bootstrap  # noqa: E402
import common  # noqa: E402

sys.path.insert(0, str(common.APP_ROOT))
from iridium.engine import audit_ledger, paper, research  # noqa: E402
from iridium.signals.ledger import Ledger  # noqa: E402

TOL = 1e-12
ROUNDED = 5e-5        # the app rounds its calibration scores and bin means to four places


class ReadOnlyStore:
    """Just enough of the app's Store for its read paths, on a read-only connection."""

    def __init__(self, con: Any):
        self.con = con

    def query(self, sql: str, args: Sequence[Any] = ()) -> List[Any]:
        return self.con.execute(sql, tuple(args)).fetchall()

    def meta_get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        r = self.con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def get_event(self, event_id: str) -> None:
        return None            # research.calibration then orders games by decision time; only its counts are compared here


def close(a: Optional[float], b: Optional[float], tol: float) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol)


def compare(con: Any, environment: str) -> List[dict]:
    store = ReadOnlyStore(con)
    out: List[dict] = []

    def line(what: str, app_fn: str, ours: Any, theirs: Any, ok: Optional[bool], note: str = "") -> None:
        out.append({"what": what, "app_function": app_fn, "research": ours, "app": theirs, "agree": ok, "note": note})

    clv = clv_bootstrap.build(con, environment, n_resamples=2000)["data"]
    cal = calibration.build(con, environment)["data"]

    overall = Ledger(store, environment).overall()
    sig = clv["signals"]
    line("signals: graded closes", "iridium.signals.ledger.Ledger.overall", sig["graded"], overall["graded_close"], sig["graded"] == overall["graded_close"])
    line("signals: mean CLV", "iridium.signals.ledger.Ledger.overall", (sig["final"] or {}).get("mean"), overall["avg_clv_points"],
         close((sig["final"] or {}).get("mean"), overall["avg_clv_points"], TOL))

    rep = paper.close_report(store, environment)
    orders = clv["orders"]
    line("paper orders: with a qualified close", "iridium.engine.paper.close_report", orders["graded"], rep["n_with_qualified_close"], orders["graded"] == rep["n_with_qualified_close"],
         "the app counts every order with a qualified close under its own window; research also applies the 60 minute window and the dedupe key, so the two can differ on a live ledger")
    line("paper orders: mean CLV", "iridium.engine.paper.close_report", (orders["final"] or {}).get("mean"), rep["mean_clv_points"],
         close((orders["final"] or {}).get("mean"), rep["mean_clv_points"], 5e-7), "the app rounds to six places")
    line("paper orders: 95% interval", "iridium.engine.paper.close_report", [(orders["final"] or {}).get("lo"), (orders["final"] or {}).get("hi")], rep["ci95"], None,
         "not the same interval by design: the app resamples single orders 2,000 times (seed 20261125) and shows none under 30 closes; research resamples whole games 10,000 times (seed 20261121)")

    rec = audit_ledger.summarize(audit_ledger.calls(store, environment))
    line("track record: calls, graded closes, mean CLV", "iridium.engine.audit_ledger.calls / summarize", None, [rec["calls"], rec["graded_close"], rec["avg_clv_points"]], None,
         "the app's public record counts the first eligible decision per selection; research counts paper orders (the pre-registered unit). Shown side by side, not compared")

    app_cal = research.calibration(store, environment)
    line("calibration: decision observations", "iridium.engine.research.calibration", cal["decisions"]["observations"], app_cal["observations"], cal["decisions"]["observations"] == app_cal["observations"])
    for name, key in (("market_reference", "fair_prob"), ("model", "model_prob")):
        ours, theirs = cal["decisions"][name], app_cal["all"][name]
        ok = ours["n"] == theirs["n"] and close(ours["brier"], theirs["brier"], ROUNDED) and close(ours["log_score"], theirs["log_loss"], ROUNDED)
        line(f"calibration: decisions {name} n, Brier, log score", "iridium.engine.research.calibration -> _score", [ours["n"], ours["brier"], ours["log_score"]], [theirs["n"], theirs["brier"], theirs["log_loss"]], ok)

    # the app has no calibration of the signal ledger; its pure scorer is run on the same rows as an independent check
    rows = [dict(r) for r in store.query("SELECT pin_fair_at_fire, result FROM signal_ledger WHERE environment=? AND run_id=? AND result IN ('WIN','LOSS')", (environment, environment))]
    theirs, ours = research._score(rows, "pin_fair_at_fire"), cal["signals"]["pinnacle_at_fire"]
    ok = ours["n"] == theirs["n"] and close(ours["brier"], theirs["brier"], ROUNDED) and close(ours["log_score"], theirs["log_loss"], ROUNDED)
    line("calibration: signals n, Brier, log score", "iridium.engine.research._score", [ours["n"], ours["brier"], ours["log_score"]], [theirs["n"], theirs["brier"], theirs["log_loss"]], ok)
    mine = [(round(b["lo"], 1), b["n"], round(b["forecast_mean"], 4), round(b["observed_freq"], 4)) for b in ours["bins"] if b["n"]]
    app_bins = [(round(b["lo"], 1), b["n"], b["predicted"], b["observed"]) for b in theirs["bins"]]
    line("calibration: signals bins (lo, n, forecast mean, observed)", "iridium.engine.research._score", mine, app_bins,
         len(mine) == len(app_bins) and all(a[:2] == b[:2] and close(a[2], b[2], ROUNDED) and close(a[3], b[3], ROUNDED) for a, b in zip(mine, app_bins)),
         "equal unless a forecast sits exactly on a bin edge (the two use opposite edge rules)")
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--environment", default="demo")
    a = ap.parse_args(argv)
    result = compare(common.open_readonly(a.db), a.environment)
    for r in result:
        verdict = {True: "AGREE", False: "MISMATCH", None: "not compared"}[r["agree"]]
        print(f"[{verdict}] {r['what']}\n    research: {r['research']}\n    app ({r['app_function']}): {r['app']}" + (f"\n    note: {r['note']}" if r["note"] else ""))
    return 1 if any(r["agree"] is False for r in result) else 0


if __name__ == "__main__":
    raise SystemExit(main())
