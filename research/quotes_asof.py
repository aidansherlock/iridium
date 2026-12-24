"""As-of joins over the stored quotes: what each venue and the Pinnacle reference showed at every observed moment.

    python quotes_asof.py <path to a scratch iridium.sqlite> [--environment demo]

A venue quote is paired with the latest reference quote of the same selection (event, market, outcome) at or before
it on the chosen clock, never a later one. A venue quote with no earlier reference keeps a null reference: unknown,
not zero. DuckDB does the join (ASOF LEFT JOIN); a plain Python loop repeats it on a sample and the two are compared
row by row, exactly.
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import pandas as pd

import common

sys.path.insert(0, str(common.APP_ROOT))
from iridium.core.devig import power  # noqa: E402  (read-only use of the app's own devig)

SCHEMA, VERSION = "quotes_asof", 1
CLOCKS = ("ts", "captured_ts", "source_ts")
COLS = ["id", "event_id", "book", "market", "outcome", "decimal", "point", "t"]
_US = timedelta(microseconds=1)
PAIR_COLS = ["id", "event_id", "market", "outcome", "book", "t", "decimal", "point", "ref_id", "ref_t", "ref_decimal", "ref_point"]

ASOF_SQL = """
WITH ref AS (
  SELECT id, event_id, market, outcome, t, decimal, point FROM quotes WHERE book = ?
  -- two reference rows of one selection at the same instant: the later-written one (highest id) is the one kept
  QUALIFY row_number() OVER (PARTITION BY event_id, market, outcome, t ORDER BY id DESC) = 1
)
SELECT v.id, v.event_id, v.market, v.outcome, v.book, v.t, v.decimal, v.point,
       r.id AS ref_id, r.t AS ref_t, r.decimal AS ref_decimal, r.point AS ref_point
FROM (SELECT * FROM quotes WHERE book <> ?) v
ASOF LEFT JOIN ref r
  ON v.event_id = r.event_id AND v.market = r.market AND v.outcome = r.outcome AND v.t >= r.t
ORDER BY v.id
"""


def load_quotes(con: Any, environment: str, clock: str) -> Tuple[List[Tuple], int]:
    """Stored quotes of one environment as tuples in COLS order, the clock as integer microseconds since 1970 UTC.
    Returns the rows and how many were left out because the clock could not be read."""
    if clock not in CLOCKS:
        raise SystemExit(f"clock must be one of {CLOCKS}")
    raw = common.rows(con, f"SELECT q.id, q.event_id, q.book, q.market, q.outcome, q.decimal, q.point, q.{clock} AS t "
                           "FROM quotes q JOIN events e ON e.id = q.event_id WHERE e.environment = ? ORDER BY q.id", (environment,))
    out, unreadable = [], 0
    for r in raw:
        t = common.parse_ts(r["t"])
        if t is None or r["decimal"] is None:
            unreadable += 1
            continue
        micros = (t - datetime(1970, 1, 1, tzinfo=timezone.utc)) // _US
        out.append((r["id"], r["event_id"], r["book"], r["market"], r["outcome"], float(r["decimal"]), r["point"], micros))
    return out, unreadable



def asof_duckdb(quotes: List[Tuple], reference: str) -> List[Tuple]:
    """Every venue quote with the latest reference quote at or before it. Rows in PAIR_COLS order, by venue quote id."""
    df = pd.DataFrame(quotes, columns=COLS).astype({"id": "int64", "t": "int64", "decimal": "float64", "point": "float64"})  # noqa: F841 (read by DuckDB)
    db = duckdb.connect(":memory:")
    db.execute("CREATE TABLE quotes AS SELECT * FROM df")
    return db.execute(ASOF_SQL, [reference, reference]).fetchall()


def asof_loop(quotes: List[Tuple], reference: str, only_ids: Optional[set] = None) -> List[Tuple]:
    """The same pairing with no library: for each venue quote, walk every reference quote of its selection and keep
    the one with the greatest (time, id) whose time is not after the venue quote's."""
    refs: Dict[Tuple, List[Tuple]] = defaultdict(list)
    for q in quotes:
        if q[2] == reference:
            refs[(q[1], q[3], q[4])].append(q)
    out = []
    for q in quotes:
        if q[2] == reference or (only_ids is not None and q[0] not in only_ids):
            continue
        best = None
        for r in refs.get((q[1], q[3], q[4]), ()):
            if r[7] <= q[7] and (best is None or (r[7], r[0]) > (best[7], best[0])):
                best = r
        out.append((q[0], q[1], q[3], q[4], q[2], q[7], q[5], q[6]) + ((best[0], best[7], best[5], best[6]) if best else (None, None, None, None)))
    return sorted(out)


def _same(a: Any, b: Any) -> bool:
    """Exact equality; a missing value (None or NaN) only equals a missing value."""
    na, nb = a is None or a != a, b is None or b != b
    return (na and nb) or (not na and not nb and a == b)


def check(quotes: List[Tuple], pairs: List[Tuple], reference: str, sample: int, seed: int) -> Dict[str, Any]:
    """Compare the DuckDB pairing with the loop on a sample of venue quotes (all of them when there are no more than `sample`)."""
    ids = [p[0] for p in pairs]
    chosen = set(ids) if len(ids) <= sample else set(random.Random(seed).sample(ids, sample))
    by_id = {p[0]: p for p in pairs}
    diffs = []
    for row in asof_loop(quotes, reference, chosen):
        got = by_id.get(row[0])
        if got is None or not all(_same(a, b) for a, b in zip(row, got)):
            diffs.append({"venue_quote_id": row[0], "loop": list(row), "duckdb": (list(got) if got else None)})
    return {"population": len(ids), "sample_size": len(chosen), "sampled": ("all venue quotes" if len(chosen) == len(ids) else f"random sample, seed {seed}"),
            "comparison": "exact equality of every field (no tolerance)", "agree": not diffs, "n_differences": len(diffs), "differences": diffs[:20]}


def _iso(micros: Optional[int]) -> Optional[str]:
    return None if micros is None else (datetime(1970, 1, 1, tzinfo=timezone.utc) + micros * _US).isoformat()


def reference_fair(quotes: List[Tuple], reference: str) -> Dict[Tuple, Optional[float]]:
    """(reference quote id) -> its power-devigged probability, from every outcome the reference showed for that
    market at that same instant. None when fewer than two outcomes were shown then: unknown, not zero."""
    snap: Dict[Tuple, Dict[str, Tuple]] = defaultdict(dict)
    for q in quotes:
        if q[2] == reference:
            cur = snap[(q[1], q[3], q[7])].get(q[4])
            if cur is None or q[0] > cur[0]:
                snap[(q[1], q[3], q[7])][q[4]] = q
    fair: Dict[Tuple, Optional[float]] = {}
    for sides in snap.values():
        qs = list(sides.values())
        try:
            probs = power([1.0 / q[5] for q in qs]) if len(qs) >= 2 else [None] * len(qs)
        except ValueError:
            probs = [None] * len(qs)
        for q, p in zip(qs, probs):
            fair[q[0]] = p
    return fair


def build(con: Any, environment: str, clock: str = "ts", reference: str = "pinnacle", sample: int = 20000, seed: int = 20261223, max_series: int = 3) -> Dict[str, Any]:
    quotes, unreadable = load_quotes(con, environment, clock)
    pairs = asof_duckdb(quotes, reference)
    chk = check(quotes, pairs, reference, sample, seed)
    fair = reference_fair(quotes, reference)

    venues: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"quotes": 0, "paired": 0, "no_earlier_reference": 0, "ages": []})
    sels: Dict[Tuple, List[Tuple]] = defaultdict(list)
    same_line = diff_line = 0
    for p in pairs:
        v = venues[p[4]]
        v["quotes"] += 1
        if p[8] is None:
            v["no_earlier_reference"] += 1
        else:
            v["paired"] += 1
            v["ages"].append((p[5] - p[9]) / 1e6)
            if _same(p[7], p[11]):
                same_line += 1
            else:
                diff_line += 1
        sels[(p[1], p[2], p[3])].append(p)
    venue_rows = [{"venue": k, "quotes": v["quotes"], "paired": v["paired"], "no_earlier_reference": v["no_earlier_reference"],
                   "median_reference_age_s": (statistics.median(v["ages"]) if v["ages"] else None),
                   "max_reference_age_s": (max(v["ages"]) if v["ages"] else None)} for k, v in sorted(venues.items())]
    keys = sorted(sels)
    summary = [{"event_id": k[0], "market": k[1], "outcome": k[2], "venue_quotes": len(sels[k]), "paired": sum(1 for p in sels[k] if p[8] is not None),
                "venues": sorted({p[4] for p in sels[k]}), "first": _iso(min(p[5] for p in sels[k])), "last": _iso(max(p[5] for p in sels[k]))} for k in keys]
    series_cols = ["t", "venue", "decimal", "point", "ref_t", "ref_decimal", "ref_point", "ref_fair", "ref_age_s"]
    series = [{"event_id": k[0], "market": k[1], "outcome": k[2], "columns": series_cols,
               "rows": [[_iso(p[5]), p[4], p[6], common.num(p[7]), _iso(p[9]), p[10], common.num(p[11]), common.num(fair.get(p[8])),
                         (None if p[9] is None else (p[5] - p[9]) / 1e6)] for p in sorted(sels[k], key=lambda p: (p[5], p[4], p[0]))]} for k in keys[:max_series]]
    times = [q[7] for q in quotes]
    inputs = {"from": _iso(min(times)) if times else None, "to": _iso(max(times)) if times else None, "n": len(quotes),
              "environment": environment, "source": common.source_label(environment)}
    method = {"tool": f"DuckDB {duckdb.__version__}, ASOF LEFT JOIN", "clock": clock, "reference": reference,
              "selection": "event_id, market, outcome (the line is carried on each side, not matched on)",
              "rule": "a venue quote is paired with the latest reference quote of the same selection at or before it on the clock; ties at one instant go to the highest quote id; no later quote is ever used",
              "ref_fair": "power devig (iridium/core/devig.py) of every outcome the reference showed for that market at the paired instant; null when fewer than two",
              "check": "the same pairing by a plain Python loop, compared field by field with no tolerance"}
    data = {"totals": {"quotes_read": len(quotes), "reference_quotes": len(quotes) - len(pairs), "venue_quotes": len(pairs),
                       "paired": sum(v["paired"] for v in venues.values()), "no_earlier_reference": sum(v["no_earlier_reference"] for v in venues.values()),
                       "same_line": same_line, "different_line": diff_line, "unreadable_clock_or_price": unreadable, "selections": len(keys)},
            "venues": venue_rows, "check": chk, "selections_total": len(keys), "selection_summary": summary,
            "series_included": len(series), "series_note": f"full series for the first {max_series} selections in key order, to keep the file small; rerun with --max-series for more",
            "series": series}
    return common.envelope(SCHEMA, VERSION, inputs, method, data)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", help="path to a scratch iridium.sqlite (never the owner's)")
    ap.add_argument("--environment", default="demo")
    ap.add_argument("--clock", default="ts", choices=CLOCKS, help="which stored clock orders the quotes (default ts, the snapshot time the app itself replays on)")
    ap.add_argument("--reference", default="pinnacle")
    ap.add_argument("--sample", type=int, default=20000, help="venue quotes checked against the plain loop (all when there are no more than this)")
    ap.add_argument("--max-series", type=int, default=3)
    common.add_output_args(ap)
    a = ap.parse_args(argv)
    doc = build(common.open_readonly(a.db), a.environment, a.clock, a.reference, a.sample, max_series=a.max_series)
    common.write(doc, a.out, a.copy_to)
    c = doc["data"]["check"]
    print(f"DuckDB vs plain loop: sample {c['sample_size']} of {c['population']} venue quotes, agree={c['agree']}, differences={c['n_differences']}")
    return 0 if c["agree"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
