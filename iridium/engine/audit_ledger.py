"""The audited record: every call the desk made before a game, read from the sealed `decisions` table and never rewritten.

A call is the first eligible decision for a selection, written before the game's start time. A later scan of the same
selection is another look at the same call, not a second one, so it is not counted. Each call shows the venue price it saw,
the Pinnacle no-vig reference at that moment, the Pinnacle no-vig close and the grade the settlement job wrote.

The closing-line value is the sealed `clv_points` (close minus the fee-adjusted price paid, in probability points, with the
line adjustment for a spread or total). A close that did not qualify stays unknown: it is never counted as zero.
This is a record of price, not of profit, and a small sample says little (CLAUDE.md rules 5 to 7)."""
from __future__ import annotations

import csv
import hashlib
import io
from typing import Any, Dict, List, Optional

from ..core import stats
from ..data.store import Store
from ..models import parse_iso
from ..signals.ledger import _wilson

RESULTS = ("WIN", "LOSS", "PUSH")
CSV_COLUMNS = ("id", "signal_at", "sport", "event", "commence", "market", "side", "point", "venue", "decimal", "entry_cost",
               "reference_fair", "fair_source", "close_status", "close_fair", "clv_points", "result")


def _before_start(created: Optional[str], commence: Optional[str]) -> bool:
    try:
        return bool(created and commence) and parse_iso(str(created)) < parse_iso(str(commence))
    except (ValueError, TypeError):
        return False                                   # a time that cannot be read is not proof the call came first


def calls(store: Store, environment: str, sport: Optional[str] = None) -> List[Dict[str, Any]]:
    """One row per call, oldest first."""
    q = ("SELECT d.*, e.home AS home, e.away AS away, e.commence AS commence FROM decisions d LEFT JOIN events e ON e.id=d.event_id "
         "WHERE d.environment=? AND d.run_id=? AND d.eligibility='eligible'")
    args: List[Any] = [environment, environment]
    if sport:
        q += " AND d.sport=?"
        args.append(sport)
    seen: set = set()
    out: List[Dict[str, Any]] = []
    for r in store.query(q + " ORDER BY d.id", args):
        if r["selection_key"] in seen:
            continue
        seen.add(r["selection_key"])                    # the first look is the call, whether or not it can be shown
        if not _before_start(r["created"], r["commence"]) or not r["decimal"] or r["decimal"] <= 1:
            continue
        qualified = r["close_status"] == "qualified" and r["clv_points"] is not None
        out.append({
            "id": r["id"], "signal_at": r["created"], "sport": r["sport"], "event": f"{r['away']} @ {r['home']}", "commence": r["commence"],
            "market": r["market"], "side": r["side"], "point": r["point"], "venue": r["venue"], "decimal": r["decimal"],
            "entry_cost": 1.0 / r["decimal"], "reference_fair": r["fair_prob"], "fair_source": r["fair_source"],
            "close_status": r["close_status"], "close_fair": (r["close_fair"] if qualified else None),
            "clv_points": (r["clv_points"] if qualified else None), "result": (r["result"] if r["result"] in RESULTS else None),
        })
    return out


def summarize(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    clv = [r["clv_points"] for r in rows if r["clv_points"] is not None]
    beat = sum(1 for c in clv if c > 0)
    # Brier: the entry reference against the close, on the same decided games, so the two numbers can be compared.
    decided = [r for r in rows if r["result"] in ("WIN", "LOSS") and r["reference_fair"] is not None and r["close_fair"] is not None]
    won = [1.0 if r["result"] == "WIN" else 0.0 for r in decided]
    brier = lambda key: (sum((r[key] - y) ** 2 for r, y in zip(decided, won)) / len(decided)) if decided else None
    stamps = sorted(r["signal_at"] for r in rows)
    return {
        "calls": len(rows), "open": sum(1 for r in rows if r["result"] is None and r["clv_points"] is None),
        "settled": sum(1 for r in rows if r["result"] is not None),
        "wins": sum(1 for r in rows if r["result"] == "WIN"), "losses": sum(1 for r in rows if r["result"] == "LOSS"),
        "pushes": sum(1 for r in rows if r["result"] == "PUSH"),
        "graded_close": len(clv), "beat_close": beat, "beat_rate": (beat / len(clv)) if clv else None, "beat_interval": _wilson(beat, len(clv)),
        "avg_clv_points": (sum(clv) / len(clv)) if clv else None,
        # is the average CLV far enough from zero, and how many wins the prices paid called for (iridium/core/stats.py)
        "clv_t": stats.sample_t_stat(clv),
        "price_wins": stats.expected_vs_actual_wins([(r["entry_cost"], 1 if r["result"] == "WIN" else 0) for r in rows if r["result"] in ("WIN", "LOSS")]),
        "brier_n": len(decided), "brier_entry": brier("reference_fair"), "brier_close": brier("close_fair"),
        "first": (stamps[0] if stamps else None), "last": (stamps[-1] if stamps else None),
    }


def record(store: Store, environment: str, sport: Optional[str] = None) -> Dict[str, Any]:
    rows = calls(store, environment, sport)
    graded = [r for r in rows if r["result"] is not None or r["clv_points"] is not None]
    return {"environment": environment, "sport": sport, "summary": summarize(rows), "rows": graded[::-1],
            "note": "A record of price against the Pinnacle close, with its sample size and dates. It is not a record of profit, and a small sample is not proof of skill."}


# A sample for the demo's empty ledger: made-up games, so a visitor can see what a graded record looks like. It lives here as a
# constant and is never written to the sealed table. (sport, away, home, market, side, point, venue, entry cost, reference, CLV, result)
_SAMPLE = (("nba", "Harbor City", "Ridgefield", "h2h", "Harbor City", None, "kalshi", 0.5075, 0.5257, 0.021, "WIN"),
           ("nba", "Northgate", "Lakemont", "h2h", "Lakemont", None, "polymarket", 0.41, 0.425, 0.008, "LOSS"),
           ("nfl", "Ironvale", "Port Astor", "h2h", "Port Astor", None, "kalshi", 0.62, 0.631, -0.012, "LOSS"),
           ("nba", "Eastfield", "Calder", "h2h", "Eastfield", None, "draftkings", 0.465, 0.478, 0.015, "WIN"),
           ("nba", "Redmoor", "Halston", "h2h", "Halston", None, "kalshi", 0.55, 0.561, None, "WIN"),          # its close did not qualify: unknown, not zero
           ("nfl", "Summit Bay", "Alder Creek", "spreads", "Alder Creek", 3.0, "fanduel", 0.50, 0.512, 0.004, "PUSH"))


def demo_sample(sport: Optional[str] = None) -> Dict[str, Any]:
    """The labelled sample record, in the shape record() returns."""
    rows: List[Dict[str, Any]] = []
    for i, (sp, away, home, market, side, point, venue, entry, ref, clv, result) in enumerate(_SAMPLE):
        if sport and sp != sport:
            continue
        rows.append({"id": f"sample-{i + 1}", "signal_at": f"2026-11-{10 + 2 * i:02d}T18:30:00+00:00", "sport": sp, "event": f"{away} @ {home}",
                     "commence": f"2026-11-{10 + 2 * i:02d}T23:00:00+00:00", "market": market, "side": side, "point": point, "venue": venue, "decimal": 1.0 / entry,
                     "entry_cost": entry, "reference_fair": ref, "fair_source": "pinnacle",
                     "close_status": ("qualified" if clv is not None else "no_qualified_close"),
                     "close_fair": (round(entry + clv, 4) if clv is not None else None), "clv_points": clv, "result": result})
    return {"environment": "demo", "sport": sport, "label": "Synthetic demo data", "summary": summarize(rows), "rows": rows[::-1],
            "note": "A sample of what a graded record looks like. None of these calls was made. It is not a record of profit, and a small sample is not proof of skill."}


def _cell(v: Any) -> Any:
    """A name that opens with a formula character is written as text, so a spreadsheet does not run it."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else ("" if v is None else v)


def to_csv(rows: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([_cell(r[c]) for c in CSV_COLUMNS])
    return buf.getvalue()


FEED_PRICES = ("decimal", "entry_cost", "reference_fair", "close_fair")      # prices that came from the odds feed


def snapshot(store: Any, environment: str, clv_only: bool = False) -> Dict[str, Any]:
    """The live record as one CSV text and its SHA-256, for publishing by hand. Demo and replay data are refused.
    `clv_only` leaves the feed's prices out and keeps the times, the game, the side, the CLV and the result."""
    if environment != "live":
        raise ValueError(f"Only the live record can be published: the {environment} ledger is synthetic or replayed.")
    rows = calls(store, environment)
    text = to_csv([{**r, **{k: None for k in FEED_PRICES}} for r in rows] if clv_only else rows)
    return {"environment": environment, "rows": len(rows), "clv_only": clv_only, "csv": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "summary": summarize(rows)}


def verify_snapshot(text: str, sha256: str) -> bool:
    return hashlib.sha256(text.encode("utf-8")).hexdigest() == sha256
