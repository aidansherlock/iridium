"""
The Ledger merge: testers' export files -> one row per DISTINCT selection, the table the Ledger page reads.

Rules (docs/LEDGER_EXPORT.md; pre-registration sections 2-4 and 6):
  * weekly files are full copies, so the latest `exported_at` copy of each (install_id, order_id) is kept;
  * the dedupe key is event_id|market|side (the line is left out); the earliest open represents the key, ties to the
    smallest install_id then order_id; every other order on the key is counted, never as a separate observation;
  * the close is pooled across installs: the latest Pinnacle fetch at or before the game's start, then qualified
    (within 60 minutes of the start, not before the open, every outcome present); 180 minutes is a sensitivity column;
  * the price is recomputed: sportsbook = raw decimal, prediction = C / (C*p + fee) with C = max(1, floor(stake / p)) and
    the fee from the venue schedule; q_close is the power devig of the raw close; spreads and totals add point_value().

Per-selection numbers only. The mean, the bootstrap and the pass label are the analysis script's job.
"""
from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .. import sports
from ..core.clv import CLVRecord
from ..core.devig import power
from ..core.ev import kalshi_fee, polymarket_fee
from ..markets import settlement
from ..models import parse_iso
from ..signals.ledger import point_value
from .ledger_export import SCHEMA

TEST_MARKETS = ("h2h", "spreads", "totals")
CLOSE_WINDOW = timedelta(minutes=60)
SENSITIVITY_WINDOW = timedelta(minutes=180)
POSTPONED = timedelta(hours=24)
COLUMNS = (
    "key", "status", "reason", "event_id", "sport", "league", "home", "away", "commence_latest", "market", "side", "point",
    "rep_install_id", "rep_order_id", "open_ts", "venue", "venue_kind", "open_price_raw", "contracts_test", "venue_fee_recomputed",
    "d_eff", "d_eff_source", "open_decimal_effective", "stake", "n_orders", "n_installs",
    "close_fetch_ts", "close_point", "q_close", "line_adj", "clv_points", "beat_close", "clv_points_180",
    "fair_prob_at_open", "model_prob", "result", "policy_version", "app_version", "build",
)
# Added by `merge(both_rules=True)`: the result under the original rule AND under the corrected one of addendum 2 (an order at
# a venue whose settlement basis differs from the close's, or was not read, is not comparable). Neither replaces the other.
CORRECTED_COLUMNS = ("settlement_basis", "status_corrected", "reason_corrected")


def _t(s: Optional[str]) -> Optional[datetime]:
    return parse_iso(s) if s else None


def _when(r: Dict[str, Any], field: str) -> datetime:
    """A time the merge cannot work without (when the order opened, when the file was exported). A row that lacks it, or
    holds one that cannot be read, stops the merge and is named: a damaged export is found and fixed, never dropped or
    guessed at."""
    try:
        t = _t(r.get(field))
    except (ValueError, TypeError, AttributeError):
        t = None
    if t is None:
        raise ValueError(f"install {r.get('install_id')!r}, order {r.get('order_id')}: {field} is missing or unreadable ({r.get(field)!r}). "
                         "Fix or remove that export file, then merge again.")
    return t


# ------------------------------------------------------------------ input
def load(paths: Iterable[str | Path]) -> List[Dict[str, Any]]:
    """Every row of every .jsonl file given (folders are searched recursively). A line that is not one JSON object, or a
    file that is not text, stops the load and is named by file and line: a damaged export is never skipped or guessed at."""
    rows: List[Dict[str, Any]] = []
    files: List[Path] = []
    for p in map(Path, paths):
        files.extend(sorted(p.rglob("*.jsonl")) if p.is_dir() else [p])
    for f in files:
        n = 0
        try:
            with open(f, encoding="utf-8") as fh:
                for n, line in enumerate(fh, 1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        row = None
                    if not isinstance(row, dict):
                        raise ValueError(f"{f}, line {n}: not a ledger row (each line must be one JSON object). Remove or replace that export file, then merge again.")
                    rows.append(row)
        except UnicodeDecodeError:
            raise ValueError(f"{f}, after line {n}: the file is not UTF-8 text. Remove or replace that export file, then merge again.") from None
    return rows


def _latest_copies(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keep: Dict[Tuple[str, Any], Dict[str, Any]] = {}
    for r in rows:
        if r.get("schema_version") != SCHEMA:
            raise ValueError(f"row of unknown schema {r.get('schema_version')!r} (expected {SCHEMA})")
        _when(r, "open_ts")                              # every row is checked, kept or not
        exported = _when(r, "exported_at")
        k = (r["install_id"], r["order_id"])
        if k not in keep or exported > _when(keep[k], "exported_at"):
            keep[k] = r
    return list(keep.values())


# ------------------------------------------------------------------ the close
def _snapshots(rows: Sequence[Dict[str, Any]]) -> Dict[datetime, Dict[str, Dict[str, Any]]]:
    """Every Pinnacle fetch any install exported for one event and market, by fetch time."""
    out: Dict[datetime, Dict[str, Dict[str, Any]]] = {}
    for r in rows:
        for p in (r.get("pin_close_prices") or []) + (r.get("pin_open_prices") or []):
            ts = _t(p.get("captured_ts"))
            if ts is not None:
                out.setdefault(ts, {})[p["outcome"]] = p
    return out


def _outcomes_needed(market: str, sport: str, home: str, away: str) -> List[str]:
    if market == "totals":
        return ["Over", "Under"]
    three = market == "h2h" and _three_way(sport)
    return [home, away] + (["Draw"] if three else [])


def _three_way(sport: str) -> bool:
    try:
        return bool(sports.get(sport).three_way)
    except KeyError:
        return False


def _d_eff(r: Dict[str, Any]) -> Tuple[Optional[float], str, Optional[float], Optional[float]]:
    """(d_eff, source, contracts used, fee recomputed)."""
    raw = r.get("open_price_raw")
    if raw is None:
        return r.get("open_decimal_effective"), "app_decimal", None, None
    if r.get("venue_kind") != "prediction":
        return float(raw), "recomputed", None, 0.0
    p, stake = float(raw), float(r.get("stake") or 0.0)
    c = max(1, math.floor(stake / p)) if p > 0 else 1
    rate, mult = r.get("fee_rate"), r.get("fee_multiplier") or 1.0
    if r.get("venue") == "kalshi":
        fee = kalshi_fee(p, c, rate if rate is not None else 0.07, mult)
    elif r.get("venue") in ("polymarket", "polymarket_us"):
        fee = polymarket_fee(p, c, rate)
    else:
        fee = r.get("venue_fee")
    if fee is None:
        return r.get("open_decimal_effective"), "app_decimal", float(c), None
    return c / (c * p + fee), "recomputed", float(c), fee


def _clv(rep: Dict[str, Any], close: Dict[str, Dict[str, Any]], needed: List[str], d_eff: Optional[float]) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
    """(q_close, line_adj, clv_points, close_point) from a complete raw close, or Nones."""
    if d_eff is None or d_eff <= 1.0 or any(o not in close for o in needed):
        return None, None, None, None
    fair = power([1.0 / float(close[o]["decimal"]) for o in needed])
    side = rep["side"]
    if side not in needed:
        return None, None, None, None
    q = fair[needed.index(side)]
    cp = close[side].get("point")
    adj = 0.0
    if rep["market"] in ("spreads", "totals") and rep.get("point") is not None and cp is not None:
        adj = point_value(rep["sport"], rep["market"], side, float(rep["point"]), float(cp))
    return q, adj, CLVRecord(bet_decimal=d_eff, close_fair_prob=q + adj).clv_points, cp


# ------------------------------------------------------------------ merge
def _both_rules(out: List[Dict[str, Any]]) -> Dict[str, Any]:
    def block(key: str) -> Dict[str, Any]:
        graded = [s["clv_points"] for s in out if s[key] == "graded"]
        in_scope = [s for s in out if s[key] != "excluded"]
        return {"graded": len(graded), "close_coverage": (len(graded) / len(in_scope)) if in_scope else None,
                "mean_clv_points": (sum(graded) / len(graded)) if graded else None}
    moved = 0
    for s in out:
        s["settlement_basis"] = settlement.basis(s["venue"] or "", s["sport"], s["market"])
        s["status_corrected"], s["reason_corrected"] = s["status"], s["reason"]
        if s["status"] != "excluded" and not settlement.comparable(s["venue"] or "", s["sport"], s["market"]):
            s["status_corrected"] = "excluded"
            s["reason_corrected"] = "settlement rule not read" if s["settlement_basis"] == settlement.UNKNOWN else "settles on another rule than the close"
            moved += 1
    return {"original": block("status"), "corrected": block("status_corrected"), "not_comparable": moved,
            "note": "original = the pre-registration as published; corrected = addendum 2. Both are reported; neither replaces the other."}


def merge(rows: Sequence[Dict[str, Any]], since: Optional[datetime] = None, exclude_installs: Sequence[str] = (),
          both_rules: bool = False) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows = _latest_copies(rows)
    groups: Dict[str, List[Dict[str, Any]]] = {}
    by_market: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(f"{r['event_id']}|{r['market']}|{r['side']}", []).append(r)
        by_market.setdefault((r["event_id"], r["market"]), []).append(r)
    excluded = set(exclude_installs)
    out: List[Dict[str, Any]] = []
    for key, grp in groups.items():
        grp.sort(key=lambda r: (_when(r, "open_ts"), str(r["install_id"]), int(r["order_id"])))
        # the author's and company installs never represent a key a tester also took; the key is theirs only if nobody else's
        rep = next((r for r in grp if r["install_id"] not in excluded), grp[0])
        latest = max(grp, key=lambda r: _when(r, "exported_at"))         # the newest view of the game and its grade
        start = _t(latest.get("commence_latest"))
        start_open = _t(rep.get("commence_at_open"))
        opened = _when(rep, "open_ts")
        d_eff, d_src, c_used, fee = _d_eff(rep)
        needed = _outcomes_needed(rep["market"], rep["sport"], rep["home"], rep["away"])
        snaps = _snapshots(by_market[(rep["event_id"], rep["market"])])
        ts_close = max((t for t in snaps if start is not None and t <= start), default=None)
        close = snaps.get(ts_close, {}) if ts_close else {}
        q, adj, clv, cp = _clv(rep, close, needed, d_eff) if ts_close else (None, None, None, None)

        status, reason = "graded", ""
        if rep.get("market") not in TEST_MARKETS:
            status, reason = "excluded", "market not in test"
        elif rep["install_id"] in excluded:
            status, reason = "excluded", "excluded install"
        elif since is not None and opened < since:
            status, reason = "excluded", "opened before the pre-registration"
        elif start is not None and opened >= start:
            status, reason = "excluded", "opened after the start"
        elif start_open is not None and start is not None and abs(start - start_open) > POSTPONED:
            status, reason = "void", "postponed"
        elif ts_close is None or start is None or ts_close < start - CLOSE_WINDOW:
            status, reason = "ungraded", "no qualified close"
        elif ts_close < opened:
            status, reason = "ungraded", "close fetched before the open"
        elif clv is None:
            status, reason = "ungraded", "market missing at the close" if any(o not in close for o in needed) else "other"
        sens = clv if (ts_close is not None and start is not None and ts_close >= start - SENSITIVITY_WINDOW and ts_close >= opened
                       and status in ("graded", "ungraded")) else None
        graded = status == "graded"
        out.append({
            "key": key, "status": status, "reason": reason, "event_id": rep["event_id"], "sport": rep["sport"], "league": rep.get("league"),
            "home": rep["home"], "away": rep["away"], "commence_latest": latest.get("commence_latest"), "market": rep["market"], "side": rep["side"],
            "point": rep.get("point"), "rep_install_id": rep["install_id"], "rep_order_id": rep["order_id"], "open_ts": rep["open_ts"],
            "venue": rep.get("venue"), "venue_kind": rep.get("venue_kind"), "open_price_raw": rep.get("open_price_raw"), "contracts_test": c_used,
            "venue_fee_recomputed": fee, "d_eff": d_eff, "d_eff_source": d_src, "open_decimal_effective": rep.get("open_decimal_effective"),
            "stake": rep.get("stake"), "n_orders": len(grp), "n_installs": len({r["install_id"] for r in grp}),
            "close_fetch_ts": ts_close.isoformat() if ts_close else None, "close_point": cp,
            "q_close": q if graded else None, "line_adj": adj if graded else None, "clv_points": clv if graded else None,
            "beat_close": (clv > 0) if graded and clv is not None else None, "clv_points_180": sens,
            "fair_prob_at_open": rep.get("fair_prob_at_open"), "model_prob": rep.get("model_prob"),
            "result": next((r["result"] for r in grp if r.get("result")), None), "policy_version": rep.get("policy_version"),
            "app_version": rep.get("app_version"), "build": rep.get("build"),
        })
    out.sort(key=lambda s: (s["commence_latest"] or "", s["key"]))
    by_status: Dict[str, int] = {}
    by_reason: Dict[str, int] = {}
    for s in out:
        by_status[s["status"]] = by_status.get(s["status"], 0) + 1
        if s["reason"]:
            by_reason[s["reason"]] = by_reason.get(s["reason"], 0) + 1
    in_scope = [s for s in out if s["status"] != "excluded"]
    last_export: Dict[str, str] = {}
    for r in rows:
        if r["install_id"] not in last_export or _when(r, "exported_at") > parse_iso(last_export[r["install_id"]]):
            last_export[r["install_id"]] = r["exported_at"]
    summary = {"schema_version": SCHEMA, "orders": len(rows), "distinct_selections": len(out), "installs": len(last_export),
               "by_status": by_status, "by_reason": by_reason,
               "close_coverage": (by_status.get("graded", 0) / len(in_scope)) if in_scope else None,
               "last_export": dict(sorted(last_export.items())),
               "note": "Per-selection numbers only. The mean, the game-cluster bootstrap and the pass label come from the analysis script."}
    if both_rules:
        summary["both_rules"] = _both_rules(out)
    return out, summary


def write(selections: List[Dict[str, Any]], summary: Dict[str, Any], out_dir: str | Path) -> Dict[str, str]:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    paths = {"csv": d / "ledger_selections.csv", "json": d / "ledger_selections.json", "summary": d / "ledger_merge_summary.json"}
    cols = list(COLUMNS) + (list(CORRECTED_COLUMNS) if selections and "status_corrected" in selections[0] else [])
    with open(paths["csv"], "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for s in selections:
            w.writerow({k: s.get(k) for k in cols})
    paths["json"].write_text(json.dumps([{k: s.get(k) for k in cols} for s in selections], indent=1), encoding="utf-8")
    paths["summary"].write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}
