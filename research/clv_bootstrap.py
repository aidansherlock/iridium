"""Bootstrap interval for mean closing-line value (CLV) over time, from the sealed ledger.

    python clv_bootstrap.py <path to a scratch iridium.sqlite> [--environment demo]

Two series, never blended:

  orders   the pre-registered unit (CLV pre-registration of 21 November 2026, sections 3 to 6): one paper order per
           distinct selection, graded by its linked decision's sealed close. Every order that meets the entry rule is
           counted; one with no qualified close is listed with its reason and left out of the mean, never scored as 0.
  signals  every signal_ledger row with a qualified close. This is a different quantity (Pinnacle no-vig at the close
           minus Pinnacle no-vig when the signal fired; no venue price, no fee) and is labelled as such.

The interval is the pre-registration's: resample whole games with replacement, mean over the selections drawn,
B = 10,000, seed 20261121, percentile 95% (scipy.stats.bootstrap). This file describes a ledger; it is not the test.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import scipy
from scipy import stats

import common

sys.path.insert(0, str(common.APP_ROOT))
from iridium.markets import settlement  # noqa: E402  (read-only: the settlement-basis registry of addendum 2)

SCHEMA, VERSION = "clv_bootstrap", 1
RESAMPLES, SEED, LEVEL = 10_000, 20261121, 0.95
MIN_N = 30                       # the app's own floor for showing a CLV interval (CLV_CI_MIN_N in iridium/engine/paper.py)
TEST_MARKETS = ("h2h", "spreads", "totals")
CLOSE_WINDOW = timedelta(minutes=60)
POSTPONED = timedelta(hours=24)
RULE = {"document": "CLV_PREREGISTRATION_2026-11-21.md", "sha256": "18f22e5941ebc64f4bd9506518927d9af390338394726a94ad35653ab0bca386",
        "where": "git commit 46cbfb5, prereg/CLV_PREREGISTRATION_2026-11-21.md (not in docs/prereg/ of this branch, which holds only the addendum 2 draft)",
        "sections": {"3": "the close and its 60 minute window", "4": "unit, dedupe key event_id|market|side, rows that enter", "5": "game-cluster bootstrap, B = 10,000, seed 20261121, percentile 95%",
                     "6": "ungraded selections stay out of the mean and are listed with a reason"},
        "addendum_2_draft": "docs/prereg/CLV_PREREGISTRATION_ADDENDUM_2_DRAFT_2026-12-19.md (a draft with no force; reported beside the original rule, never instead of it)"}


def cluster_bootstrap_mean(values: Sequence[float], clusters: Sequence[Any], n_resamples: int = RESAMPLES, seed: int = SEED, level: float = LEVEL) -> Dict[str, Any]:
    """Mean of `values` with a percentile interval from resampling whole clusters (games) with replacement.

    Each cluster is reduced to (sum, count); a resample draws len(clusters) clusters and its statistic is
    total sum / total count, which is the mean over every selection in the drawn games. With one value per cluster
    this is the ordinary bootstrap of the mean. Fewer than two clusters gives no interval (unknown, not zero width).
    """
    n = len(values)
    if n == 0:
        return {"n": 0, "n_clusters": 0, "mean": None, "lo": None, "hi": None, "interval": "no graded rows"}
    sums: Dict[Any, float] = defaultdict(float)
    counts: Dict[Any, int] = defaultdict(int)
    for v, c in zip(values, clusters):
        sums[c] += float(v)
        counts[c] += 1
    keys = list(sums)                                   # first-seen order, so a fixed input gives a fixed draw
    s, k = np.array([sums[c] for c in keys]), np.array([counts[c] for c in keys], dtype=float)
    out: Dict[str, Any] = {"n": n, "n_clusters": len(keys), "mean": float(s.sum() / k.sum()), "lo": None, "hi": None, "interval": "ok"}
    if len(keys) < 2:
        out["interval"] = "fewer than two games: no interval"
        return out
    res = stats.bootstrap((s, k), lambda a, b, axis=-1: a.sum(axis=axis) / b.sum(axis=axis), paired=True, vectorized=True,
                          n_resamples=n_resamples, confidence_level=level, method="percentile", rng=np.random.default_rng(seed))
    out["lo"], out["hi"] = float(res.confidence_interval.low), float(res.confidence_interval.high)
    return out


def series(graded: List[Dict[str, Any]], n_resamples: int = RESAMPLES, seed: int = SEED) -> List[Dict[str, Any]]:
    """Cumulative mean CLV at the end of each UTC day that has a graded row. Rows: {"t", "clv", "game"}, any order."""
    graded = sorted(graded, key=lambda r: r["t"])
    days = sorted({r["t"].date() for r in graded})
    points = []
    for day in days:
        upto = [r for r in graded if r["t"].date() <= day]
        b = cluster_bootstrap_mean([r["clv"] for r in upto], [r["game"] for r in upto], n_resamples, seed)
        points.append({"t": day.isoformat(), "n": b["n"], "n_games": b["n_clusters"], "mean": common.num(b["mean"]), "lo": common.num(b["lo"]), "hi": common.num(b["hi"]),
                       "interval": b["interval"], "too_few": b["n"] < MIN_N})
    return points


def _final(points: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return points[-1] if points else None


def orders(con: Any, environment: str, n_resamples: int, seed: int) -> Tuple[Dict[str, Any], List[Any]]:
    """Paper orders under the pre-registered entry rule, each graded by its linked decision's sealed close."""
    raw = common.rows(con, "SELECT p.id, p.created, p.event_id, p.market, p.side, p.sport, p.venue, p.commence_at_open, e.commence AS commence_latest, "
                           "d.clv_points, d.close_status, d.close_ts FROM paper_orders p LEFT JOIN events e ON e.id = p.event_id LEFT JOIN decisions d ON d.id = p.decision_id "
                           "WHERE p.environment = ? AND p.run_id = ? ORDER BY p.created, p.id", (environment, environment))
    left_out: Counter = Counter()
    entered: Dict[Tuple, Dict[str, Any]] = {}
    for r in raw:
        opened, start = common.parse_ts(r["created"]), common.parse_ts(r["commence_latest"]) or common.parse_ts(r["commence_at_open"])
        if r["market"] not in TEST_MARKETS:
            left_out["market outside h2h, spreads, totals"] += 1
        elif opened is None or start is None:
            left_out["open time or start time cannot be read"] += 1
        elif opened >= start:
            left_out["opened at or after the start"] += 1
        else:
            key = (r["event_id"], r["market"], r["side"])
            if key in entered:
                left_out["later order on a selection already counted (dedupe)"] += 1    # rows arrive oldest first: the earliest open represents the key
            else:
                entered[key] = dict(r, opened=opened, start=start)
    graded, ungraded, graded_a2 = [], Counter(), []
    not_comparable = 0
    for r in entered.values():
        close, at_open = common.parse_ts(r["close_ts"]), common.parse_ts(r["commence_at_open"])
        if at_open is not None and abs(r["start"] - at_open) > POSTPONED:
            ungraded["postponed"] += 1
        elif r["close_status"] != "qualified" or r["clv_points"] is None:
            ungraded["no qualified close"] += 1
        elif close is None:
            ungraded["close time not recorded"] += 1
        elif close < r["opened"]:
            ungraded["close fetched before the open"] += 1
        elif close > r["start"] or close < r["start"] - CLOSE_WINDOW:
            ungraded["close outside the 60 minute window"] += 1
        else:
            row = {"t": r["opened"], "clv": float(r["clv_points"]), "game": r["event_id"]}
            graded.append(row)
            if settlement.comparable(r["venue"] or "", r["sport"] or "", r["market"] or ""):
                graded_a2.append(row)
            else:
                not_comparable += 1
    pts = series(graded, n_resamples, seed)
    a2 = _final(series(graded_a2, n_resamples, seed)) if not_comparable else _final(pts)
    out = {"definition": "one paper order per distinct selection (event_id|market|side, earliest open), opened before the start, in h2h, spreads or totals; CLV is the linked decision's sealed clv_points",
           "quantity": "close minus the fee-adjusted price paid, in probability points, as sealed by the app's settlement job",
           "orders_read": len(raw), "left_out_by_entry_rule": dict(left_out), "selections": len(entered), "graded": len(graded), "ungraded": dict(ungraded),
           "close_coverage": (len(graded) / len(entered)) if entered else None,
           "points": pts, "final": _final(pts),
           "addendum_2_draft": {"not_comparable": not_comparable, "graded": len(graded_a2), "final": a2},
           "not_applied": ["environment = 'live' only (this file reports whatever environment was asked for)", "open at or after the publication timestamp", "the install exclusion list (one local database holds one install)",
                           "the recompute of the fee and of the close from raw pooled Pinnacle snapshots (iridium/engine/ledger_merge.py does that on testers' exports)"]}
    return out, [r["t"] for r in graded]


def signals(con: Any, environment: str, n_resamples: int, seed: int) -> Tuple[Dict[str, Any], List[Any]]:
    raw = common.rows(con, "SELECT id, fired_at, event_id, clv_points, close_status FROM signal_ledger WHERE environment = ? AND run_id = ? ORDER BY fired_at, id", (environment, environment))
    graded, ungraded = [], Counter()
    for r in raw:
        t = common.parse_ts(r["fired_at"])
        if r["close_status"] != "qualified" or r["clv_points"] is None:
            ungraded[r["close_status"] or "no close yet"] += 1
        elif t is None:
            ungraded["fired time cannot be read"] += 1
        else:
            graded.append({"t": t, "clv": float(r["clv_points"]), "game": r["event_id"]})
    pts = series(graded, n_resamples, seed)
    return {"definition": "every signal_ledger row with close_status 'qualified' (the app's own close window), not deduplicated, as Ledger.overall counts them",
            "quantity": "Pinnacle no-vig at the close minus Pinnacle no-vig when the signal fired, plus the line adjustment; no venue price and no fee. This is not the pre-registered CLV.",
            "rows_read": len(raw), "graded": len(graded), "ungraded": dict(ungraded), "points": pts, "final": _final(pts)}, [r["t"] for r in graded]


def build(con: Any, environment: str, n_resamples: int = RESAMPLES, seed: int = SEED) -> Dict[str, Any]:
    o, to = orders(con, environment, n_resamples, seed)
    s, ts = signals(con, environment, n_resamples, seed)
    times = sorted(to + ts)
    inputs = {"from": times[0].isoformat() if times else None, "to": times[-1].isoformat() if times else None, "n": len(times),
              "environment": environment, "source": common.source_label(environment), "n_orders_graded": o["graded"], "n_signals_graded": s["graded"]}
    method = {"tool": f"scipy {scipy.__version__} scipy.stats.bootstrap", "interval": "percentile", "confidence_level": LEVEL, "resamples": n_resamples, "seed": seed,
              "resampling_unit": "the game (event_id), drawn with replacement; every graded selection of a drawn game comes with it",
              "statistic": "unweighted mean of clv_points over the resampled selections",
              "time_axis": "cumulative through the end of each UTC day that has a graded row (order open time, signal fired time); each point is bootstrapped afresh from the same seed",
              "min_n": MIN_N, "too_few": f"a point with fewer than {MIN_N} graded rows is flagged too_few and still shown",
              "units": "probability points as a fraction (0.01 is one point)", "rule": RULE,
              "not_a_test": "This describes one ledger. It is not the pre-registered test, makes no pass claim, and a small sample is not evidence of skill."}
    return common.envelope(SCHEMA, VERSION, inputs, method, {"orders": o, "signals": s})


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", help="path to a scratch iridium.sqlite (never the owner's)")
    ap.add_argument("--environment", default="demo")
    ap.add_argument("--resamples", type=int, default=RESAMPLES)
    ap.add_argument("--seed", type=int, default=SEED)
    common.add_output_args(ap)
    a = ap.parse_args(argv)
    doc = build(common.open_readonly(a.db), a.environment, a.resamples, a.seed)
    common.write(doc, a.out, a.copy_to)
    for name in ("orders", "signals"):
        f = doc["data"][name]["final"]
        print(f"{name}: graded={doc['data'][name]['graded']} final={f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
