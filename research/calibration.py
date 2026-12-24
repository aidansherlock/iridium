"""Reliability table and proper scores on the sealed ledger.

    python calibration.py <path to a scratch iridium.sqlite> [--environment demo]

Three forecasts are scored, each against the graded WIN or LOSS (a push is counted and not scored):

  decisions.market_reference   Pinnacle no-vig at call time (decisions.fair_prob)
  decisions.model              the experimental model (decisions.model_prob)
  signals.pinnacle_at_fire     Pinnacle no-vig when the signal fired (signal_ledger.pin_fair_at_fire)

The decisions unit is the app's own (iridium/engine/research.py): one observation per selection per game, the last
decision that carries both probabilities. Ten equal bins; every bin is listed, and one with fewer than MIN_BIN_N
calls carries too_few: true. scikit-learn makes the bins and scores; scoringrules scores them a second time.
"""
from __future__ import annotations

import argparse
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import scoringrules as sr
import sklearn
from sklearn.calibration import calibration_curve
from sklearn.metrics import brier_score_loss, log_loss

import common

SCHEMA, VERSION = "calibration", 1
BINS, MIN_BIN_N = 10, 20
SCORE_TOLERANCE = 1e-12          # scikit-learn and scoringrules must give the same Brier and log score within this


def reliability(probs: Sequence[float], won: Sequence[int], bins: int = BINS, min_bin_n: int = MIN_BIN_N) -> Dict[str, Any]:
    """Bins, Brier score and log score for forecasts `probs` of outcomes `won` (1 or 0).

    Bin i covers (i/bins, (i+1)/bins]; the first also takes 0. That is scikit-learn's own edge rule
    (np.searchsorted on the inner edges), so a forecast of exactly 0.6 falls in the 0.5 to 0.6 bin.
    """
    n = len(probs)
    edges = [i / bins for i in range(bins + 1)]
    empty = [{"lo": edges[i], "hi": edges[i + 1], "n": 0, "forecast_mean": None, "observed_freq": None, "too_few": True} for i in range(bins)]
    if n == 0:
        return {"n": 0, "wins": 0, "brier": None, "log_score": None, "scores_agree": None, "scoringrules": {"brier": None, "log_score": None}, "min_bin_n": min_bin_n, "bins": empty}
    p, y = np.asarray(probs, dtype=float), np.asarray(won, dtype=int)
    counts = np.bincount(np.searchsorted(np.linspace(0.0, 1.0, bins + 1)[1:-1], p), minlength=bins)
    observed, forecast = calibration_curve(y, p, n_bins=bins, strategy="uniform")     # non-empty bins only, in order
    out_bins, j = empty, 0
    for i in range(bins):
        if counts[i]:
            out_bins[i].update(n=int(counts[i]), forecast_mean=float(forecast[j]), observed_freq=float(observed[j]), too_few=bool(counts[i] < min_bin_n))
            j += 1
    brier, logs = float(brier_score_loss(y, p)), float(log_loss(y, p, labels=[0, 1]))
    sr_brier, sr_log = float(np.mean(sr.brier_score(y, p))), float(np.mean(sr.log_score(y, p)))
    agree = bool(abs(brier - sr_brier) <= SCORE_TOLERANCE and (abs(logs - sr_log) <= SCORE_TOLERANCE or not (np.isfinite(logs) and np.isfinite(sr_log))))
    return {"n": n, "wins": int(y.sum()), "brier": common.num(brier), "log_score": common.num(logs), "scores_agree": agree,
            "scoringrules": {"brier": common.num(sr_brier), "log_score": common.num(sr_log)}, "min_bin_n": min_bin_n, "bins": out_bins}


def _split(rows: List[Dict[str, Any]], key: str) -> Tuple[List[float], List[int]]:
    use = [r for r in rows if r.get(key) is not None]
    return [float(r[key]) for r in use], [1 if r["result"] == "WIN" else 0 for r in use]


def decisions(con: Any, environment: str) -> Tuple[Dict[str, Any], List[Any]]:
    graded = common.rows(con, "SELECT event_id, selection_key, market, side, point, created, fair_prob, model_prob, result FROM decisions "
                              "WHERE environment = ? AND run_id = ? AND result IN ('WIN','LOSS','PUSH') ORDER BY created, id", (environment, environment))
    last: Dict[Any, Dict[str, Any]] = {}
    for r in graded:                                   # oldest first, so the last write wins: the app's _paired rule
        if r["result"] == "PUSH" or r["fair_prob"] is None or r["model_prob"] is None:
            continue
        last[(r["event_id"], r["selection_key"] or (r["market"], r["side"], r["point"]))] = r
    obs = list(last.values())
    return {"unit": "one selection in one game: the last decided decision that carries both a model probability and a market reference (as iridium/engine/research.py pairs them)",
            "decisions_read": len(graded), "pushes_not_scored": sum(1 for r in graded if r["result"] == "PUSH"), "observations": len(obs),
            "market_reference": reliability(*_split(obs, "fair_prob")), "model": reliability(*_split(obs, "model_prob"))}, [common.parse_ts(r["created"]) for r in obs]


def signals(con: Any, environment: str) -> Tuple[Dict[str, Any], List[Any]]:
    graded = common.rows(con, "SELECT fired_at, pin_fair_at_fire, result FROM signal_ledger WHERE environment = ? AND run_id = ? AND result IN ('WIN','LOSS','PUSH') ORDER BY fired_at, id", (environment, environment))
    obs = [r for r in graded if r["result"] != "PUSH" and r["pin_fair_at_fire"] is not None]
    return {"unit": "every graded signal_ledger row with a Pinnacle no-vig probability at fire, not deduplicated: several signals on one selection each count",
            "rows_read": len(graded), "pushes_not_scored": sum(1 for r in graded if r["result"] == "PUSH"),
            "no_reference_at_fire": sum(1 for r in graded if r["result"] != "PUSH" and r["pin_fair_at_fire"] is None), "observations": len(obs),
            "pinnacle_at_fire": reliability(*_split(obs, "pin_fair_at_fire"))}, [common.parse_ts(r["fired_at"]) for r in obs]


def build(con: Any, environment: str) -> Dict[str, Any]:
    d, td = decisions(con, environment)
    s, ts = signals(con, environment)
    times = sorted(t for t in td + ts if t is not None)
    inputs = {"from": times[0].isoformat() if times else None, "to": times[-1].isoformat() if times else None, "n": d["observations"] + s["observations"],
              "environment": environment, "source": common.source_label(environment), "n_decision_observations": d["observations"], "n_signal_observations": s["observations"]}
    method = {"tools": f"scikit-learn {sklearn.__version__} (calibration_curve, brier_score_loss, log_loss); scoringrules {sr.__version__} (brier_score, log_score)",
              "bins": BINS, "bin_rule": "equal width; bin i covers (i/10, (i+1)/10], the first also takes 0 (scikit-learn's edges). The app's own table uses [lo, hi), so a forecast exactly on an edge sits one bin higher there.",
              "min_bin_n": MIN_BIN_N, "too_few": f"a bin with fewer than {MIN_BIN_N} calls is flagged too_few and still listed; an empty bin has null means",
              "brier": "mean of (forecast - outcome) squared; lower is better", "log_score": "mean of -ln(probability given to what happened), natural log, no clipping; lower is better; null when not finite",
              "outcome": "WIN = 1, LOSS = 0; a push is counted and not scored", "score_tolerance": SCORE_TOLERANCE,
              "reading": "A reliability table on a small sample says little. Nothing here is evidence of skill."}
    return common.envelope(SCHEMA, VERSION, inputs, method, {"decisions": d, "signals": s})


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", help="path to a scratch iridium.sqlite (never the owner's)")
    ap.add_argument("--environment", default="demo")
    common.add_output_args(ap)
    a = ap.parse_args(argv)
    doc = build(common.open_readonly(a.db), a.environment)
    common.write(doc, a.out, a.copy_to)
    for name, key in (("decisions", "market_reference"), ("decisions", "model"), ("signals", "pinnacle_at_fire")):
        t = doc["data"][name][key]
        print(f"{name}.{key}: n={t['n']} brier={t['brier']} log_score={t['log_score']} scores_agree={t['scores_agree']} bins_too_few={sum(1 for b in t['bins'] if b['too_few'])}/{BINS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
