"""penaltyblog as an independent judge of Iridium's power and Shin devig.

    python devig_agreement.py [--markdown ../docs/qa/model/research/devig-agreement.md]

Iridium's `power` and `shin` (iridium/core/devig.py, imported read-only) and penaltyblog's
`penaltyblog.implied.calculate_implied(odds, method=...)` are run on the same grid of two-way and three-way decimal
prices. The table gives the largest absolute difference in any fair probability, per method and market shape, beside
the tolerance. Nothing in the app is changed by this script, whatever it finds.
"""
from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import penaltyblog as pb

import common

sys.path.insert(0, str(common.APP_ROOT))
from iridium.core import devig as ours  # noqa: E402

SCHEMA, VERSION = "devig_agreement", 1
TOLERANCE = 1e-8          # Iridium stops its bisection when the probabilities sum to 1 within 1e-10; this leaves room for that
METHODS = ("power", "shin")
OVERROUNDS = (0.005, 0.01, 0.02, 0.03, 0.045, 0.06, 0.08, 0.10, 0.12)


def grid() -> List[Dict[str, Any]]:
    """Decimal prices to three places, built from a fair split and an overround spread in proportion. Every market
    keeps a positive overround: both libraries are compared on prices with vig, the only kind a book posts."""
    two = [(p, 1 - p) for p in (0.03, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7, 0.8, 0.9, 0.95, 0.97)]
    parts = (0.05, 0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7)
    three = sorted({(a, b, round(1 - a - b, 10)) for a, b in itertools.product(parts, parts) if 1 - a - b >= 0.049})
    out = []
    for shape, fairs in (("two_way", two), ("three_way", three)):
        for fair, o in itertools.product(fairs, OVERROUNDS):
            prices = [round(1.0 / (p * (1 + o)), 3) for p in fair]
            if all(d > 1.0 for d in prices) and sum(1.0 / d for d in prices) > 1.0:
                out.append({"shape": shape, "prices": prices})
    return out


def compare(markets: List[Dict[str, Any]]) -> Dict[str, Any]:
    table, worst_all = [], None
    for method, shape in itertools.product(METHODS, ("two_way", "three_way")):
        worst: Optional[Dict[str, Any]] = None
        n = errors = 0
        for m in (m for m in markets if m["shape"] == shape):
            mine = getattr(ours, method)([1.0 / d for d in m["prices"]])
            try:
                theirs = list(pb.implied.calculate_implied(m["prices"], method=method).probabilities)
            except Exception as e:                      # a market penaltyblog cannot solve is reported, never skipped quietly
                errors += 1
                worst = worst or {"prices": m["prices"], "error": f"{type(e).__name__}: {e}"}
                continue
            n += 1
            d = max(abs(a - b) for a, b in zip(mine, theirs))
            if worst is None or d > worst.get("max_abs_diff", -1):
                worst = {"prices": m["prices"], "iridium": mine, "penaltyblog": theirs, "max_abs_diff": d}
        row = {"method": method, "shape": shape, "markets": n, "penaltyblog_errors": errors, "max_abs_diff": (worst or {}).get("max_abs_diff"),
               "tolerance": TOLERANCE, "within_tolerance": bool(worst and errors == 0 and worst.get("max_abs_diff", 1) <= TOLERANCE), "worst_case": worst}
        table.append(row)
        if row["max_abs_diff"] is not None and (worst_all is None or row["max_abs_diff"] > worst_all):
            worst_all = row["max_abs_diff"]
    return {"table": table, "max_abs_diff": worst_all, "tolerance": TOLERANCE, "all_within_tolerance": all(r["within_tolerance"] for r in table)}


def markdown(doc: Dict[str, Any]) -> str:
    d, m = doc["data"], doc["method"]
    lines = ["# Devig agreement: Iridium against penaltyblog", "",
             f"Generated {doc['generated_at']} by `research/devig_agreement.py`. {m['iridium']} against {m['penaltyblog']}.", "",
             f"Grid: {doc['inputs']['n']} markets ({doc['inputs']['source']}). Tolerance: {d['tolerance']:.0e} in any fair probability.", "",
             "| Method | Market shape | Markets | Max absolute difference | Tolerance | Within tolerance |", "|---|---|---|---|---|---|"]
    for r in d["table"]:
        diff = "not computed" if r["max_abs_diff"] is None else f"{r['max_abs_diff']:.3e}"
        lines.append(f"| {r['method']} | {r['shape'].replace('_', '-')} | {r['markets']} | {diff} | {r['tolerance']:.0e} | {'yes' if r['within_tolerance'] else 'NO'} |")
    lines += ["", "Result: " + ("every method agrees within the tolerance on every market of the grid." if d["all_within_tolerance"]
                                else "at least one method is outside the tolerance. The worst case of each row is in `devig_agreement.v1.json`. `iridium/core/devig.py` was not changed."), "",
              "Worst case per row (decimal prices):", ""]
    for r in d["table"]:
        w = r["worst_case"] or {}
        lines.append(f"- {r['method']}, {r['shape'].replace('_', '-')}: prices {w.get('prices')}" + (f", error {w['error']}" if "error" in w else f", difference {w.get('max_abs_diff'):.3e}"))
    lines += ["", "Limits: the grid holds prices with a positive overround only. With no vig Iridium's Shin returns the multiplicative answer by design and penaltyblog's solver has no root to find, so that case is not compared. "
              "The additive and multiplicative methods are not part of this check.", ""]
    return "\n".join(lines)


def build() -> Dict[str, Any]:
    markets = grid()
    inputs = {"from": None, "to": None, "n": len(markets), "environment": None,
              "source": "a price grid generated in the script (no ledger data): two-way and three-way decimal prices to three places, overround 0.5% to 12%"}
    method = {"iridium": "iridium/core/devig.py power and shin (bisection, stops at a sum within 1e-10 of 1, then renormalises)",
              "penaltyblog": f"penaltyblog {pb.__version__} penaltyblog.implied.calculate_implied(odds, method='power'|'shin') (scipy ridder root, no renormalising)",
              "metric": "largest absolute difference in any outcome's fair probability", "tolerance": TOLERANCE, "overrounds": list(OVERROUNDS)}
    return common.envelope(SCHEMA, VERSION, inputs, method, compare(markets))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--markdown", default=None, help="also write the agreement table as Markdown to this file")
    common.add_output_args(ap)
    a = ap.parse_args(argv)
    doc = build()
    common.write(doc, a.out, a.copy_to)
    if a.markdown:
        Path(a.markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(a.markdown).write_text(markdown(doc), encoding="utf-8")
        print(f"wrote {a.markdown}")
    for r in doc["data"]["table"]:
        print(f"{r['method']:6s} {r['shape']:9s} markets={r['markets']:4d} max_abs_diff={r['max_abs_diff']:.3e} tolerance={r['tolerance']:.0e} within={r['within_tolerance']}")
    return 0 if doc["data"]["all_within_tolerance"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
