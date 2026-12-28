"""
Execution autopsy: what a trader's own Kalshi export says about their fills. Everything here runs on this machine, on a file
the user chose; no request is made to Kalshi or anyone else, and no number comes from a language model.

parse_kalshi_export()   reads the four layouts below into one list of fills. A value whose unit or meaning is not plain is
                        kept as None (unknown), never guessed: an unlabelled price column, a missing fee, a time with no zone.
save_batch()            stores a parsed file in import_batches / imported_fills (the user's own records: not sealed).
analyze_batch()         one payload for the API and the screen, in four parts:
                          fees                  taker / maker split from the fee charged, what resting would have saved, early exits
                          combos                combo (KXMVE) against straight markets, and win rate by entry-price bucket
                          settlement_anomalies  contracts that settled between 1c and 99c
                          pinnacle              each entry against the Pinnacle no-vig path Iridium recorded for that game
seed_demo_autopsy()     a labelled sample batch (is_demo = 1) that carries its own made-up reference paths. It writes no game
                        and no price, so it can never be mistaken for, or grade, a real record.

Layouts (header names are matched without regard to case, spaces or underscores):
  activity_csv         Kalshi's "Recent Activity" file as it downloads (_recent_activity), or the older layout: Type, Ticker | Market_Ticker, Direction, Action, Contracts | Quantity, Price_In_Cents, Fee_In_Dollars,
                       Profit_In_Dollars, Created. Trade rows are fills; a settlement row's price is read as what one contract of
                       its Direction paid; deposits, withdrawals and credits are counted as skipped.
  positions_2026_csv   market_ticker, side, quantity_fp, entry_price_dollars, open_fees_dollars, open_timestamp (+ closing columns)
  positions_2025_csv   quantity, entry_price_cents, open_fees_cents; or Average_Price + Contracts + Created (unit inferred per column)
  fills_json           {"fills": [...]} or a list, as GET /portfolio/fills returns it and the user saved it
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..core import ev as ev_mod
from ..journal import _wilson
from ..models import parse_iso, utcnow

SERIES = ("KXMVE", "KXNCAAF", "KXNCAAMB", "KXWNBA", "KXNBA", "KXNFL", "KXNHL", "KXMLB")
SERIES_SPORT = {"KXNBA": "nba", "KXNFL": "nfl", "KXNHL": "nhl", "KXMLB": "mlb", "KXNCAAF": "ncaaf", "KXNCAAMB": "ncaamb", "KXWNBA": "wnba"}
COMBO_MARKS = ("MULTIGAME", "PARLAY", "COMBO")        # ponytail: the markers seen so far; add one when a new multi-leg series appears
BUCKETS = ((9, "Under 10c"), (19, "10-19c"), (29, "20-29c"), (49, "30-49c"), (69, "50-69c"), (99, "70c+"))
PICK_OFF_PTS = 0.015                                  # 1.5 points of probability
ENTRY_WINDOW, POST_FROM, POST_TO = timedelta(minutes=60), timedelta(minutes=1), timedelta(minutes=15)
DEMO_LABEL = "DEMO DATA"
UNKNOWN_NOTE = ("Unknown (not recorded): a fill can only be graded against Pinnacle prices Iridium captured itself, at the time, for that game. "
                "Nothing is reconstructed afterwards. Keep Iridium scanning and fills from then on are matched to its timestamped record.")
ANOMALY_NOTE = ("A settlement between $0.01 and $0.99 usually means a tie split, a postponement or a player who did not take part, settled under the "
                "exchange's own rules. General information, not legal or tax advice: read the contract's full terms.")
FILL_COLS = "fill_uid, fill_ts, ticker, series, market_kind, side, action, contracts, price_dollars, fee_dollars, fee_role, settled_payout, realized_pnl, raw_json"


# ------------------------------------------------------------------ small readers
def series_of(ticker: str) -> str:
    t = (ticker or "").upper()
    return next((s for s in SERIES if t.startswith(s)), "OTHER")


def market_kind(ticker: str) -> str:
    t = (ticker or "").upper()
    return "combo" if t.startswith("KXMVE") or any(m in t for m in COMBO_MARKS) else "straight"


def _norm(h: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_")


def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None
    return x if x == x and abs(x) != float("inf") else None


def _price(v: Optional[float]) -> Optional[float]:
    return round(v, 6) if v is not None and 0.0 < v < 1.0 else None


def _ts(v: Any) -> Optional[str]:
    """ISO text of a timestamp: in UTC when the export gave a zone, without one when it did not (no zone is invented)."""
    s = str(v or "").strip()
    if not s:
        return None
    s = re.sub(r"\s*(UTC|Z)$", "+00:00", s)
    dt: Optional[datetime] = None
    try:
        dt = datetime.fromisoformat(s.replace(" ", "T", 1) if re.match(r"^\d{4}-\d{2}-\d{2} ", s) else s)
    except ValueError:
        for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p", "%b %d, %Y %I:%M %p", "%m/%d/%Y"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat() if dt.tzinfo else dt.isoformat()


def _role(price: Optional[float], contracts: Optional[float], fee: Optional[float], is_taker: Optional[bool] = None) -> str:
    if is_taker is True:
        return "taker"
    if is_taker is False:
        return "unknown" if fee is None else ("maker_zero" if fee <= 1e-9 else "maker_fee")
    if price is None or contracts is None:
        return "unknown"
    return ev_mod.classify_kalshi_fill_fee(price, contracts, fee)


def _pnl(f: Dict[str, Any]) -> Optional[float]:
    """What a bought position made once it settled: contracts x (payout - price) - fee. None while any part is unknown."""
    if f.get("action") != "buy" or any(f.get(k) is None for k in ("settled_payout", "price_dollars", "contracts", "fee_dollars")):
        return None
    return round(f["contracts"] * (f["settled_payout"] - f["price_dollars"]) - f["fee_dollars"], 4)


def _fill(uid: str, ts: Optional[str], ticker: str, side: str, action: str, contracts: Optional[float], price: Optional[float], fee: Optional[float],
          raw: Dict[str, Any], is_taker: Optional[bool] = None, payout: Optional[float] = None) -> Dict[str, Any]:
    contracts = contracts if contracts is not None and contracts > 0 else None
    fee = fee if fee is None or fee >= 0 else None
    f: Dict[str, Any] = {"fill_uid": uid, "fill_ts": ts, "ticker": ticker.strip(), "series": series_of(ticker), "market_kind": market_kind(ticker),
                         "side": side if side in ("yes", "no") else None, "action": action if action in ("buy", "sell") else None, "contracts": contracts,
                         "price_dollars": price, "fee_dollars": fee, "fee_role": _role(price, contracts, fee, is_taker),
                         "settled_payout": payout if payout is not None and 0.0 <= payout <= 1.0 else None, "realized_pnl": None, "raw": raw}
    f["realized_pnl"] = _pnl(f)
    return f


def _pick(row: Dict[str, str], *names: str) -> str:
    return next((row[n] for n in names if row.get(n)), "")


def _uid(i: int, row: Dict[str, Any]) -> str:
    return f"{i}-{hashlib.sha1(json.dumps(row, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:10]}"


# ------------------------------------------------------------------ the parser
def parse_kalshi_export(content: str, filename: str = "") -> Dict[str, Any]:
    """One exported file as fills: {source_format, fills, row_count, skipped_count, unknown_unit_rows, warnings}."""
    out: Dict[str, Any] = {"source_format": "unknown", "fills": [], "row_count": 0, "skipped_count": 0, "unknown_unit_rows": 0, "warnings": []}
    text = (content or "").lstrip("﻿").strip()
    try:
        if text[:1] in ("{", "["):
            _parse_json(text, out)
        elif text:
            _parse_csv(text, out)
    except (csv.Error, RecursionError):                      # a field past the CSV reader's limit, a NUL, brackets nested past the JSON reader's depth
        out.update(source_format="unknown", fills=[], skipped_count=0, unknown_unit_rows=0)
    if out["source_format"] == "unknown":
        out["fills"] = []
        out["warnings"].append(f"{filename or 'This file'} is not a Kalshi export Iridium can read. It reads the Activity CSV, the Documents positions CSV "
                               "(2025 or 2026 layout) and a saved fills JSON.")
    out["row_count"] = len(out["fills"])
    return out


def _parse_json(text: str, out: Dict[str, Any]) -> None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return
    items = data.get("fills") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return
    out["source_format"] = "fills_json"
    for i, it in enumerate(items):
        ticker = str((it.get("ticker") or it.get("market_ticker") or "") if isinstance(it, dict) else "")
        if not ticker:
            out["skipped_count"] += 1
            continue
        side = str(it.get("side") or "").lower()
        price = _num(it.get(f"{side}_price_dollars"))
        if price is None and _num(it.get(f"{side}_price")) is not None:
            price = float(_num(it.get(f"{side}_price")) or 0.0) / 100.0             # the older API fields are whole cents
        taker = it.get("is_taker") if isinstance(it.get("is_taker"), bool) else None
        contracts = _num(it.get("count_fp"))
        out["fills"].append(_fill(str(it.get("fill_id") or _uid(i, it)), _ts(it.get("created_time")), ticker, side, str(it.get("action") or "").lower(),
                                  contracts if contracts is not None else _num(it.get("count")), _price(price), _num(it.get("fee_cost")), it, taker))
    if not out["fills"] and not out["skipped_count"]:
        out["source_format"] = "unknown"


def _unit(values: Sequence[Optional[float]]) -> Optional[float]:
    """What an unlabelled price column is in: 1.0 (dollars), 100.0 (cents), or None when its values do not settle it."""
    vals = [v for v in values if v is not None]
    if vals and all(0.0 < v < 1.0 for v in vals):
        return 1.0
    if vals and all(1.0 <= v <= 99.0 for v in vals):
        return 100.0
    return None


def _parse_csv(text: str, out: Dict[str, Any]) -> None:
    reader = csv.DictReader(io.StringIO(text))
    heads = {_norm(h) for h in (reader.fieldnames or [])}
    rows = [{_norm(k): str(v or "").strip() for k, v in r.items() if k} for r in reader]
    if not heads & {"ticker", "market_ticker"}:
        return
    if "type" in heads and heads & {"price_in_cents", "fee_in_dollars", "profit_in_dollars"}:
        out["source_format"] = "activity_csv"
        (_recent_activity if {"order_type", "amount_in_dollars"} <= heads else _activity)(rows, out)
    elif heads & {"entry_price_dollars", "quantity_fp", "open_fees_dollars"}:
        out["source_format"] = "positions_2026_csv"
        _positions(rows, heads, out)
    elif heads & {"entry_price_cents", "open_fees_cents", "average_price", "avg_price"}:
        out["source_format"] = "positions_2025_csv"
        _positions(rows, heads, out)


def _recent_activity(rows: List[Dict[str, str]], out: Dict[str, Any]) -> None:
    """Kalshi's "Recent Activity" file. Price_In_Cents is always the Yes price; a sale is written as a buy of the other side; on a Trade row
    Amount_In_Dollars is the contract count; an Order row repeats its Trade rows."""
    paid = {r["market_ticker"]: ({"yes": 1.0, "no": 0.0}.get(r.get("result", "").lower()), _ts(r.get("original_date"))) for r in rows if r.get("type") == "Settlement" and r.get("market_ticker")}
    out["cash"] = []
    for i, r in enumerate(rows):
        kind, side = r.get("type", "").lower(), r.get("direction", "").lower()
        if kind == "trade" and r.get("market_ticker"):
            yes, (payout, settled) = _num(r.get("price_in_cents")), paid.get(r["market_ticker"], (None, None))
            price = None if yes is None or side not in ("yes", "no") else _price((yes if side == "yes" else 100.0 - yes) / 100.0)
            f = _fill(_uid(i, r), _ts(r.get("original_date")), r["market_ticker"], side, "buy", _num(r.get("amount_in_dollars")), price, _num(r.get("fee_in_dollars")), r,
                      {"taker": True, "maker": False}.get(r.get("order_type", "").lower()), payout if payout is None or side == "yes" else 1.0 - payout)
            f["settled_ts"] = settled
            out["fills"].append(f)
        elif kind != "order":
            out["skipped_count"] += 1
            if kind in ("deposit", "withdrawal", "credit") and r.get("status", "Applied") in ("", "Applied"):
                out["cash"].append({"kind": kind, "amount": _num(r.get("amount_in_dollars")), "fee": _num(r.get("fee_in_dollars")), "ts": _ts(r.get("original_date"))})


def _activity(rows: List[Dict[str, str]], out: Dict[str, Any]) -> None:
    settlements: List[Dict[str, str]] = []
    for i, row in enumerate(rows):
        kind, ticker = row.get("type", "").lower(), _pick(row, "ticker", "market_ticker")
        if "settle" in kind and ticker:
            settlements.append(row)
        elif ticker and any(k in kind for k in ("trade", "order", "fill")):
            cents = _num(row.get("price_in_cents"))
            out["fills"].append(_fill(_uid(i, row), _ts(_pick(row, "created", "created_time", "date")), ticker, row.get("direction", "").lower(), row.get("action", "").lower(),
                                      _num(_pick(row, "contracts", "quantity")), _price(cents / 100.0 if cents is not None else None), _num(row.get("fee_in_dollars")), row))
        else:
            out["skipped_count"] += 1                       # a deposit, a withdrawal, a credit: money moving, not a fill
    orphans = 0
    bought: Dict[str, List[Dict[str, Any]]] = {}
    for f in out["fills"]:
        if f["action"] == "buy":
            bought.setdefault(f["ticker"], []).append(f)
    for s in settlements:
        cents, side = _num(s.get("price_in_cents")), s.get("direction", "").lower()
        payout = cents / 100.0 if cents is not None and 0.0 <= cents <= 100.0 else None
        mine = [f for f in bought.get(_pick(s, "ticker", "market_ticker"), []) if not side or f["side"] == side]
        orphans += 0 if mine else 1
        for f in mine:
            f["settled_payout"] = payout
            f["realized_pnl"] = _pnl(f)
    if orphans:
        out["warnings"].append(f"{orphans} settlement row(s) had no matching buy in this file (the position was opened before the export begins).")


def _positions(rows: List[Dict[str, str]], heads: set, out: Dict[str, Any]) -> None:
    def money(row: Dict[str, str], stem: str) -> Optional[float]:
        """A labelled amount: `<stem>_dollars` as it is, `<stem>_cents` divided by 100."""
        d, c = _num(row.get(stem + "_dollars")), _num(row.get(stem + "_cents"))
        return d if d is not None else (c / 100.0 if c is not None else None)

    loose = next((h for h in ("average_price", "avg_price", "entry_price", "price") if h in heads), None)
    labelled = bool(heads & {"entry_price_dollars", "entry_price_cents"})
    divisor = None if labelled or not loose else _unit([_num(r.get(loose)) for r in rows])
    if not labelled and loose and divisor is None:
        out["unknown_unit_rows"] = sum(1 for r in rows if _num(r.get(loose)) is not None)
        out["warnings"].append(f"The price column '{loose}' does not say whether it is in cents or dollars, and its values do not settle it. "
                               f"Those {out['unknown_unit_rows']} prices are left unknown and take no part in the fee figures.")
    for i, row in enumerate(rows):
        ticker = _pick(row, "market_ticker", "ticker")
        if not ticker:
            out["skipped_count"] += 1
            continue
        raw_price = _num(row.get(loose)) if loose else None
        price = money(row, "entry_price") if labelled else (raw_price / divisor if raw_price is not None and divisor else None)
        side, qty = _pick(row, "side", "direction").lower(), _num(_pick(row, "quantity_fp", "quantity", "contracts"))
        payout = next((p for p in (money(row, s) for s in ("settlement_value", "settlement_price", "settled_price", "payout")) if p is not None), None)
        f = _fill(_uid(i, row), _ts(_pick(row, "open_timestamp", "open_time", "created", "created_time")), ticker, side, "buy", qty, _price(price), money(row, "open_fees"), row, payout=payout)
        stated = next((p for p in (money(row, s) for s in ("realized_pnl", "pnl")) if p is not None), None)
        if stated is not None:
            f["realized_pnl"] = stated                      # the export's own figure, when it gives one
        out["fills"].append(f)
        exit_price = next((p for p in (money(row, s) for s in ("exit_price", "close_price")) if p is not None), None)
        if exit_price is not None and _price(exit_price) is not None:    # closed by a sale before it settled: a second fill, with its own fee
            out["fills"].append(_fill(_uid(i, row) + "-x", _ts(_pick(row, "close_timestamp", "close_time")), ticker, side, "sell", qty, _price(exit_price), money(row, "close_fees"), row))


# ------------------------------------------------------------------ storage (the user's own records: editable, never sealed)
def save_batch(store: Any, parsed: Dict[str, Any], filename: str = "", is_demo: bool = False) -> int:
    name = re.split(r"[\\/]", str(filename or ""))[-1][:200] or None
    with store.tx() as c:
        cur = c.execute("INSERT INTO import_batches(imported_at, source_format, filename, row_count, skipped_count, warnings_json, is_demo) VALUES(?,?,?,?,?,?,?)",
                        (utcnow().isoformat(), str(parsed.get("source_format") or "unknown"), name, len(parsed.get("fills") or []), int(parsed.get("skipped_count") or 0),
                         json.dumps(list(parsed.get("warnings") or [])), 1 if is_demo else 0))
        bid = int(cur.lastrowid)
        c.executemany("INSERT OR IGNORE INTO imported_fills(batch_id, " + FILL_COLS + ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(bid, f["fill_uid"], f.get("fill_ts"), f["ticker"], f.get("series"), f.get("market_kind") or "straight", f.get("side"), f.get("action"), f.get("contracts"),
                        f.get("price_dollars"), f.get("fee_dollars"), f.get("fee_role") or "unknown", f.get("settled_payout"), f.get("realized_pnl"),
                        json.dumps(f.get("raw") or {}, default=str)) for f in parsed.get("fills") or []])
    return bid


def _batch(r: Any) -> Dict[str, Any]:
    d = dict(r)
    try:
        d["warnings"] = json.loads(d.pop("warnings_json") or "[]")
    except json.JSONDecodeError:
        d["warnings"] = []
    d["is_demo"] = bool(d["is_demo"])
    d["label"] = DEMO_LABEL if d["is_demo"] else None
    return d


def list_batches(store: Any) -> List[Dict[str, Any]]:
    return [_batch(r) for r in store.query("SELECT * FROM import_batches ORDER BY id DESC")]


def _fills(store: Any, batch_id: int) -> List[Dict[str, Any]]:
    out = []
    for r in store.query("SELECT " + FILL_COLS + " FROM imported_fills WHERE batch_id=? ORDER BY id", (batch_id,)):
        d = dict(r)
        try:
            d["raw"] = json.loads(d.pop("raw_json") or "{}")
        except json.JSONDecodeError:
            d["raw"] = {}
        out.append(d)
    return out


# ------------------------------------------------------------------ the report
def analyze_batch(store: Any, batch_id: int, settings: Any = None) -> Dict[str, Any]:
    """The four-part report for one stored batch. Raises KeyError for a batch that is not there."""
    rows = store.query("SELECT * FROM import_batches WHERE id=?", (int(batch_id),))
    if not rows:
        raise KeyError(batch_id)
    batch, fills = _batch(rows[0]), _fills(store, int(batch_id))
    batch["unknown_unit_rows"] = sum(1 for f in fills if f["price_dollars"] is None)
    fees, combos, pinnacle = _fee_bucket(fills), _combo_bucket(fills), _pinnacle_bucket(store, fills, settings)
    summary = {"total_fills": len(fills), "taker_fees_paid": fees["taker_fees_paid"], "maker_counterfactual_savings": fees["counterfactual_maker_zero_savings"],
               "picked_off_fills": (pinnacle["picked_off"]["count"] if pinnacle["matched_count"] else None), "matched_fills": pinnacle["matched_count"],
               "combo_fills": combos["combo"]["fills"], "combo_share": (combos["combo"]["fills"] / len(fills) if fills else None)}
    for r in pinnacle["log"]:
        r["receipt"] = fill_receipt(r, batch["is_demo"])
    return {"batch": batch, "summary": summary, "execution_summary": _shared_summary(store, settings, fills, batch["is_demo"]), "fees": fees, "combos": combos, "settlement_anomalies": _anomalies(fills), "pinnacle": pinnacle}


def _shared_summary(store: Any, settings: Any, fills: List[Dict[str, Any]], demo: bool) -> Dict[str, Any]:
    """The counts the Report card shows for the same fills (engine/execution_summary.py), so the two views cannot disagree."""
    from ..config import settings as default_settings
    from . import execution_summary, reportcard, tradehistory as th
    rows = [{**th._fill("kalshi", f["ticker"], "", f["side"], f["action"], f["price_dollars"], f["contracts"], f["fee_dollars"],
                        "maker" if f["fee_role"].startswith("maker") else f["fee_role"], f["fill_ts"]), "is_demo": demo} for f in fills]
    ps = reportcard.positions(rows, th.markets(store))
    return execution_summary.compute_execution_summary(rows, ps, reportcard.closing(store, settings or default_settings, ps))


_ROLE = {"taker": "crossing (taker)", "maker_zero": "resting (maker)", "maker_fee": "resting (maker)"}


def fill_receipt(r: Dict[str, Any], demo: bool = False) -> Dict[str, Any]:
    """One graded fill as a few lines a trader can paste somewhere. Prices in cents and points only: no contract count, no dollars,
    no fill or account id, and the date without the time of day. Unknown stays None in the fields and reads N/A in the text."""
    def c(v: Optional[float]) -> Optional[float]:
        return None if v is None else round(v * 100.0, 2)

    def cents(v: Optional[float]) -> str:
        return "N/A" if v is None else "%.2f¢" % v

    def pct(v: Optional[float]) -> str:
        return "N/A" if v is None else "%.2f%%" % v

    price, all_in, clv = c(r.get("price_dollars")), c(r.get("all_in")), c(r.get("clv"))
    fee = None if price is None or all_in is None else round(all_in - price, 2)
    day = datetime.fromisoformat(r["fill_ts"])
    late, payout = bool(r.get("post_tipoff_snipe")), r.get("settled_payout")
    if clv is not None:
        close = "%s%.2f points (close less all-in price)" % ("−" if clv < 0 else "+", abs(clv))
    else:
        close = "N/A (%s)" % ("filled after the start, so there is no closing line" if late else "the fee is not known" if all_in is None else "no closing price on record")
    lines = ["Iridium fill receipt"] + (["Synthetic demo data"] if demo else []) + [
        "%s · %s · %d %s · %s" % (r["ticker"], str(r.get("side") or "N/A").upper(), day.day, day.strftime("%b %Y"), _ROLE.get(str(r.get("fee_role")), "role N/A")),
        "Price %s · fee %s · all-in %s" % (cents(price), "N/A" if fee is None else cents(fee) + " per contract", cents(all_in)),
        "Pinnacle no-vig at the fill %s · at the close %s" % (pct(c(r.get("entry_fair"))), pct(c(r.get("close_fair")))),
        "Against the close: " + close]
    if payout is not None and 0.01 <= payout <= 0.99:
        lines.append("Settled at a split payout (%.2f). Venues can settle a tie or overtime differently: read the market's rules." % payout)
    lines.append("One fill says little on its own. General information, not advice.")
    return {"ticker": r["ticker"], "side": r.get("side"), "date": day.date().isoformat(), "price_cents": price, "fee_cents": fee, "all_in_cents": all_in,
            "entry_fair_pct": c(r.get("entry_fair")), "close_fair_pct": c(r.get("close_fair")), "clv_pts": clv, "gap_pts": c(r.get("gap")),
            "label": "Synthetic demo data" if demo else None, "text": "\n".join(lines)}


def _total(fills: Sequence[Dict[str, Any]], key: str) -> float:
    return round(sum(float(f[key]) for f in fills if f.get(key) is not None), 4)


def _fee_bucket(fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    by = {role: [f for f in fills if f["fee_role"] == role] for role in ("taker", "maker_zero", "maker_fee", "unknown")}
    saved = 0.0
    for f in by["taker"]:                                    # what the same fills would have cost resting on a series that charges makers
        if f["fee_dollars"] is not None and f["price_dollars"] is not None and f["contracts"]:
            saved += max(0.0, f["fee_dollars"] - ev_mod.kalshi_maker_fee(f["price_dollars"], f["contracts"], multiplier=1.0))
    positions: Dict[Tuple[str, Optional[str]], List[Dict[str, Any]]] = {}
    for f in fills:
        positions.setdefault((f["ticker"], f["side"]), []).append(f)
    # ponytail: a position closed by buying the other side of the same ticker is not counted as an exit; add it if exports show it
    exits = [g for g in positions.values() if {"buy", "sell"} <= {f["action"] for f in g}]
    exit_fills = [f for g in exits for f in g if f["action"] == "sell"]
    return {"total_fills": len(fills), "taker_fills": len(by["taker"]), "maker_zero_fills": len(by["maker_zero"]), "maker_fee_fills": len(by["maker_fee"]),
            "unknown_fee_fills": len(by["unknown"]), "total_fees_paid": _total(fills, "fee_dollars"), "fee_missing_fills": sum(1 for f in fills if f["fee_dollars"] is None),
            "taker_fees_paid": _total(by["taker"], "fee_dollars"), "counterfactual_maker_zero_savings": _total(by["taker"], "fee_dollars"),
            "counterfactual_maker_fee_savings": round(saved, 4), "early_exit_round_trips": len(exits), "early_exit_fees": _total(exit_fills, "fee_dollars"),
            "early_exit_fee_missing": sum(1 for f in exit_fills if f["fee_dollars"] is None),
            "note": "The counterfactual is the fee on the same fills had they rested instead of crossing. It says nothing about whether a resting order would have filled."}


def _combo_bucket(fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    def side(kind: str) -> Dict[str, Any]:
        fs = [f for f in fills if f["market_kind"] == kind]
        known = [f for f in fs if f["realized_pnl"] is not None]
        return {"fills": len(fs), "volume": round(sum(f["contracts"] * f["price_dollars"] for f in fs if f["contracts"] and f["price_dollars"] is not None), 4),
                "fees": _total(fs, "fee_dollars"), "realized_pnl": (_total(known, "realized_pnl") if known else None), "pnl_n": len(known)}

    # calibration: straight buys that settled all or nothing. A split settlement is neither a win nor a loss and is left out.
    settled = [f for f in fills if f["market_kind"] == "straight" and f["action"] == "buy" and f["price_dollars"] is not None and f["settled_payout"] in (0.0, 1.0)]
    table, lo = [], 0
    for hi, name in BUCKETS:
        fs = [f for f in settled if lo < round(f["price_dollars"] * 100.0, 6) <= hi]
        costed = [f for f in fs if f["fee_dollars"] is not None and f["contracts"]]
        wins = sum(1 for f in fs if f["settled_payout"] == 1.0)
        drag = sum(f["fee_dollars"] / f["contracts"] for f in costed) / len(costed) if costed else None
        paid = [f for f in fs if f["realized_pnl"] is not None]
        table.append({"bucket": name, "n": len(fs), "wins": wins, "actual_win_rate": (wins / len(fs) if fs else None), "win_interval": _wilson(wins, len(fs)),
                      "avg_entry_all_in": (sum(f["price_dollars"] + f["fee_dollars"] / f["contracts"] for f in costed) / len(costed) if costed else None),
                      "fee_drag_pts": drag, "fee_known_n": len(costed),
                      # the wins the prices called for: each fill counts its own price, so four fills at 25c call for one win
                      "expected_wins": (sum(f["price_dollars"] for f in fs) if fs else None), "fees": (_total(costed, "fee_dollars") if costed else None),
                      "realized_pnl": (_total(paid, "realized_pnl") if paid else None), "pnl_n": len(paid)})
        lo = hi
    return {"combo": side("combo"), "straight": side("straight"), "calibration": table,
            "note": "Breakeven is the average all-in entry price (price plus fee per contract): the win rate a bucket needs to pay for itself. "
                    "The interval is a 95% Wilson interval; with a small n it is wide, and a short run is not evidence of skill."}


def _anomalies(fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    items: Dict[Tuple[str, float], Dict[str, Any]] = {}
    for f in fills:
        p = f["settled_payout"]
        if p is not None and 0.01 <= p <= 0.99:
            it = items.setdefault((f["ticker"], p), {"ticker": f["ticker"], "payout": p, "fills": 0, "contracts": 0.0})
            it["fills"] += 1
            it["contracts"] += float(f["contracts"] or 0.0)
    return {"count": len(items), "items": list(items.values()), "note": ANOMALY_NOTE}


# ------------------------------------------------------------------ the Pinnacle reference for a fill
MONTHS = {m: i + 1 for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}
_GAME = re.compile(r"^(\d{2})([A-Z]{3})(\d{2})([A-Z]{4,8})$")


def _code_fits(code: str, team: str) -> bool:
    """Is `code` this team's initials (LAL) or the start of its name (BOS)? Anything looser would be a guess."""
    words = re.findall(r"[A-Z]+", team.upper())
    return bool(words) and (code == "".join(w[0] for w in words) or "".join(words).startswith(code))


def _ticker_games(store: Any, ticker: str) -> List[Tuple[str, str]]:
    """(event id, team) for every recorded live game a game ticker could mean: SERIES-YYMONDD<TEAM><TEAM>-<TEAM>, with BOTH team codes
    fitting the game's two teams. More than one answer is ambiguous and the caller matches nothing."""
    # ponytail: codes are read as initials or a name prefix only (KC for Kansas City matches nothing); a reviewed code table would widen it
    parts = (ticker or "").upper().split("-")
    sport = SERIES_SPORT.get(series_of(ticker))
    m = _GAME.match(parts[1]) if len(parts) == 3 and sport else None
    if not m or not sport:
        return []
    try:
        day = datetime(2000 + int(m.group(1)), MONTHS[m.group(2)], int(m.group(3)), tzinfo=timezone.utc)
    except (KeyError, ValueError):
        return []
    teams, side, found = m.group(4), parts[2], set()
    for e in store.events(sport=sport, since=day, until=day + timedelta(hours=36), environment="live"):      # an evening game is the next day in UTC
        for k in range(2, len(teams) - 1):
            a, b = teams[:k], teams[k:]
            for x, y in ((e.home, e.away), (e.away, e.home)):
                if side in (a, b) and a != b and _code_fits(a, x) and _code_fits(b, y):
                    found.add((e.id, x if side == a else y))
    return sorted(found)


def _reference(store: Any, settings: Any, f: Dict[str, Any], cache: Dict[Any, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    """({event_id, commence, path [(time, fair of the YES side)], complement_ok}, "") for a fill, or (None, why not)."""
    if f["market_kind"] == "combo":
        return None, "combo"
    if not f["fill_ts"]:
        return None, "no_fill_time"
    if datetime.fromisoformat(f["fill_ts"]).tzinfo is None:
        return None, "no_timezone"
    demo = (f.get("raw") or {}).get("demo_reference")
    if demo:                                                 # the labelled sample carries its own made-up path
        return {"event_id": "demo", "commence": parse_iso(demo["commence"]), "path": [(parse_iso(t), float(v)) for t, v in demo["path"]], "complement_ok": True}, ""
    key = f["ticker"]
    if key not in cache:
        stored = store.query("SELECT DISTINCT q.event_id, q.market, q.outcome FROM quotes q JOIN events e ON e.id = q.event_id "
                             "WHERE q.contract_id = ? AND e.environment = 'live'", (key,))
        games = [(r["event_id"], r["market"], r["outcome"]) for r in stored] or [(eid, "h2h", team) for eid, team in _ticker_games(store, key)]
        cache[key] = _path(store, settings, games[0]) if len(games) == 1 else (None, "ambiguous" if games else "no_event")
    return cache[key]


def _path(store: Any, settings: Any, game: Tuple[str, str, str]) -> Tuple[Optional[Dict[str, Any]], str]:
    from .. import sports
    from ..config import settings as default_settings
    from .scan import _pinnacle_history
    event_id, market, outcome = game
    if market != "h2h":
        return None, "not_moneyline"                         # a spread or total contract has its own line; Pinnacle's main line may not be it
    snaps = store.snapshots(event_id)
    if not snaps:
        return None, "no_pinnacle_quotes"
    three_way = bool(sports.get(snaps[0].event.sport).three_way)
    hist = _pinnacle_history(snaps, (settings or default_settings).devig_method, three_way).get(market, [])
    path = [(parse_iso(r["ts"]), float(r[outcome])) for r in hist if r.get(outcome) is not None]
    if not path:
        return None, "no_pinnacle_quotes"
    # ponytail: the NO side is read as 1 - YES. In a league that can tie (NFL, about 0.3%) NO also wins the tie; exact when ties are priced
    return {"event_id": event_id, "commence": snaps[0].event.commence, "path": path, "complement_ok": not three_way}, ""


def _grade(f: Dict[str, Any], ref: Dict[str, Any]) -> Dict[str, Any]:
    t, commence = datetime.fromisoformat(f["fill_ts"]), ref["commence"]
    fair: Callable[[float], float] = (lambda v: v) if f["side"] == "yes" else (lambda v: 1.0 - v)
    before = [v for ts, v in ref["path"] if ts <= t and t - ts <= ENTRY_WINDOW]
    after = [v for ts, v in ref["path"] if POST_FROM <= ts - t <= POST_TO]
    pre = [v for ts, v in ref["path"] if ts < commence]
    entry, post, close = (fair(x[-1]) if x else None for x in (before, after, pre))
    price, known = f["price_dollars"], f["price_dollars"] is not None and f["fee_dollars"] is not None and f["contracts"]
    all_in = (price + f["fee_dollars"] / f["contracts"]) if known else None
    reasons = []
    if entry is not None and price is not None and entry < price - PICK_OFF_PTS:
        reasons.append("stale_at_fill")                      # Pinnacle had already moved through the resting price
    if entry is not None and post is not None and entry - post >= PICK_OFF_PTS - 1e-12:
        reasons.append("adverse_after_fill")                 # and it kept going in the minutes after
    late = t > commence
    if late:
        reasons.append("post_tipoff")                        # a resting order filled after the game began
    return {"fill_uid": f["fill_uid"], "event_id": ref["event_id"], "ticker": f["ticker"], "side": f["side"], "fill_ts": f["fill_ts"], "contracts": f["contracts"],
            "price_dollars": price, "all_in": all_in, "fee_role": f["fee_role"], "entry_fair": entry, "post_fair": post, "close_fair": close,
            # a fill after the start has no closing line: grading it against the pre-start price would flatter every late entry
            "clv": (close - all_in if close is not None and all_in is not None and not late else None), "post_tipoff_snipe": late,
            "gap": (entry - all_in if entry is not None and all_in is not None else None),          # price gap at the fill
            "drift": (close - entry if close is not None and entry is not None and not late else None),   # what the reference did afterwards, to the close
            "markout": (post - entry if post is not None and entry is not None else None),         # and in the 15 minutes after
            "picked_off": bool(reasons), "reasons": reasons, "realized_pnl": f["realized_pnl"], "settled_payout": f.get("settled_payout")}


def _pinnacle_bucket(store: Any, fills: List[Dict[str, Any]], settings: Any) -> Dict[str, Any]:
    cache: Dict[Any, Any] = {}
    log: List[Dict[str, Any]] = []
    why: Dict[str, int] = {}
    entries = [f for f in fills if f["action"] == "buy"]     # an entry is graded; a sale closes one and has no closing line of its own
    for f in entries:
        ref, reason = _reference(store, settings, f, cache)
        if ref is not None and f["side"] not in ("yes", "no"):
            ref, reason = None, "no_side"
        if ref is not None and f["side"] == "no" and not ref["complement_ok"]:
            ref, reason = None, "three_way_no_side"
        if ref is None:
            why[reason] = why.get(reason, 0) + 1
        else:
            log.append(_grade(f, ref))

    def group(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        clv, pnl = [r["clv"] for r in rows if r["clv"] is not None], [r["realized_pnl"] for r in rows if r["realized_pnl"] is not None]
        return {"count": len(rows), "avg_clv": (sum(clv) / len(clv) if clv else None), "clv_n": len(clv), "realized_pnl": (round(sum(pnl), 4) if pnl else None), "pnl_n": len(pnl)}

    def avg(rows: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
        v = [r[key] for r in rows if r[key] is not None]
        return {"avg": (round(sum(v) / len(v), 6) if v else None), "n": len(v)}     # rounded: float dust must not read as a gain

    # CLV = gap + drift. A resting order that is being picked off shows a gap that looks good and a drift that takes it back.
    roles = (("Resting (Maker)", ("maker_zero", "maker_fee")), ("Crossing (Taker)", ("taker",)), ("Role Unknown", ("unknown",)))
    by_role = [{"role": name, "count": len(rows), "gap": avg(rows, "gap"), "drift": avg(rows, "drift"), "markout": avg(rows, "markout")}
               for name, rows in ((name, [r for r in log if r["fee_role"] in keys]) for name, keys in roles) if rows]
    picked = [r for r in log if r["picked_off"]]
    # the cost bridge, in dollars, over the fills whose reference, price and fee are all known. The venue's own spread at the fill
    # is not recorded, so it sits inside the price paid and is not shown as a stage of its own.
    known = [r for r in log if r["entry_fair"] is not None and r["all_in"] is not None and r["contracts"]]
    ref, cost = sum(r["entry_fair"] * r["contracts"] for r in known), sum(r["price_dollars"] * r["contracts"] for r in known)
    fee = sum((r["all_in"] - r["price_dollars"]) * r["contracts"] for r in known)
    bridge = {"n": len(known), "entries": len(entries), "reference_value": (round(ref, 2) if known else None), "price_paid": (round(cost, 2) if known else None),
              "edge_before_fees": (round(ref - cost, 2) if known else None), "fees": (round(fee, 2) if known else None), "net_after_fees": (round(ref - cost - fee, 2) if known else None),
              "note": "What Pinnacle's no-vig price said the contracts were worth at each fill, less what was paid, less the fees. It is the expected value at the fill, "
                      "not the result. The venue's own spread at the fill is not recorded: it is inside the price paid."}
    out = {"graded_fills": len(entries), "matched_count": len(log), "unmatched_count": len(entries) - len(log), "unmatched_reasons": why,
           "clean": group([r for r in log if not r["picked_off"]]), "picked_off": group(picked), "by_role": by_role, "bridge": bridge, "log": log[:500], "note": UNKNOWN_NOTE,
           "basis": "CLV is Pinnacle's last no-vig probability before the start, less the all-in entry price. A fill is marked picked off when Pinnacle was more than "
                    "1.5 points under the fill price at the fill, fell 1.5 points or more in the 15 minutes after it, or the fill came after the start. "
                    "A fill after the start has no closing line, so it carries no CLV. CLV splits into the gap at the fill (Pinnacle then, less the all-in price) "
                    "and the drift from there to the close; one fill's result says little, so read the averages with their counts."}
    for k in ("post_tipoff", "stale_at_fill", "adverse_after_fill"):
        out["picked_off"][k] = sum(1 for r in picked if k in r["reasons"])
    return out


# ------------------------------------------------------------------ the labelled sample
_DEMO_T0 = datetime(2026, 11, 20, 23, 0, tzinfo=timezone.utc)
# (ticker, reference at entry, reference at the close) for eight made-up games
_DEMO_GAMES = (("KXNBAGAME-DEMO1-BOS", 0.58, 0.60), ("KXNBAGAME-DEMO2-DEN", 0.44, 0.42), ("KXNHLGAME-DEMO3-NYR", 0.52, 0.53), ("KXNFLGAME-DEMO4-KC", 0.63, 0.60),
               ("KXMLBGAME-DEMO5-LAD", 0.35, 0.36), ("KXNBAGAME-DEMO6-MIA", 0.71, 0.73), ("KXNHLGAME-DEMO7-TOR", 0.25, 0.23), ("KXNFLGAME-DEMO8-BUF", 0.86, 0.86))
# (game, contracts, price in cents, "t" taker | "z" resting, no fee | "m" resting, maker fee, minutes before the start (negative = after it),
#  payout, reference at entry if not the game's, fall in the 10 minutes after the fill, action)
_DEMO_FILLS: Tuple[Tuple[Any, ...], ...] = (
    (0, 100, 59, "t", 180, 1.0), (0, 50, 58, "t", 120, 1.0), (0, 200, 57, "z", 300, 1.0),
    (1, 100, 45, "t", 90, 0.0), (1, 100, 44, "t", 60, 0.0), (1, 80, 43, "z", 240, 0.0, None, 0.03),
    (2, 150, 53, "t", 200, 1.0), (2, 100, 52, "m", 150, 1.0), (2, 100, 51, "z", -6, 1.0),
    (3, 100, 64, "t", 100, 0.0), (3, 60, 63, "t", 45, 0.0), (3, 100, 62, "z", 30, 0.0, 0.59),
    (4, 200, 36, "t", 400, 1.0), (4, 100, 35, "t", 20, 1.0), (4, 100, 34, "z", 500, 0.5),
    (5, 100, 72, "t", 75, 1.0), (5, 40, 71, "t", 30, None), (5, 40, 75, "t", 10, None, None, 0.0, "sell"),
    (6, 100, 26, "t", 60, 0.0), (6, 100, 24, "z", -12, 0.0), (7, 50, 87, "t", 120, 1.0),
)
_DEMO_COMBOS = (("KXMVESPORTSMULTIGAME-DEMO-A", 20, 18), ("KXMVESPORTSMULTIGAME-DEMO-B", 30, 12), ("KXMVESPORTSMULTIGAME-DEMO-C", 10, 25))


def demo_fills() -> List[Dict[str, Any]]:
    """24 made-up fills that show every part of the report: taker fees, three losing combos, one 50c settlement, four pick-offs."""
    out: List[Dict[str, Any]] = []
    for i, row in enumerate(_DEMO_FILLS):
        g, contracts, cents, how, mins, payout = row[:6]
        entry_at, fall, action = (row[6] if len(row) > 6 else None), (row[7] if len(row) > 7 else 0.0), (row[8] if len(row) > 8 else "buy")
        ticker, fair0, close = _DEMO_GAMES[g]
        commence = _DEMO_T0 + timedelta(days=g)
        t, px = commence - timedelta(minutes=mins), cents / 100.0
        entry = entry_at if entry_at is not None else fair0
        # one game has one close: a fall after one fill moves the path, never the closing price the game's other fills are graded against
        path = [(t - timedelta(minutes=20), entry), (t + timedelta(minutes=10), entry - fall), (commence - timedelta(minutes=5), close)] if mins > 0 \
            else [(commence - timedelta(minutes=60), fair0), (commence - timedelta(minutes=5), close)]
        fee = ev_mod.kalshi_fee(px, contracts) if how == "t" else ev_mod.kalshi_maker_fee(px, contracts, multiplier=1.0 if how == "m" else 0.0)
        raw = {"demo": True, "demo_reference": {"commence": commence.isoformat(), "path": [[ts.isoformat(), round(v, 4)] for ts, v in sorted(path)]}}
        out.append(_fill(f"demo-{i + 1}", t.isoformat(), ticker, "yes", action, float(contracts), px, fee, raw, payout=payout))
    for j, (ticker, contracts, cents) in enumerate(_DEMO_COMBOS):
        px = cents / 100.0
        out.append(_fill(f"demo-combo-{j + 1}", (_DEMO_T0 + timedelta(days=j, hours=-3)).isoformat(), ticker, "yes", "buy", float(contracts), px, ev_mod.kalshi_fee(px, contracts), {"demo": True}, payout=0.0))
    return out


def seed_demo_autopsy(store: Any) -> int:
    """The id of the labelled sample batch, creating it the first time. It is the only batch with is_demo = 1."""
    have = store.query("SELECT id FROM import_batches WHERE is_demo=1 ORDER BY id LIMIT 1")
    fills = demo_fills()
    if have:
        bid = int(have[0]["id"])
        stored = {r["fill_uid"]: r["raw_json"] for r in store.query("SELECT fill_uid, raw_json FROM imported_fills WHERE batch_id=?", (bid,))}
        if stored == {f["fill_uid"]: json.dumps(f["raw"], default=str) for f in fills}:
            return bid
        with store.tx() as c:                                # a sample stored by an earlier version: replaced, so it reads as the code now makes it
            c.execute("DELETE FROM imported_fills WHERE batch_id IN (SELECT id FROM import_batches WHERE is_demo=1)")
            c.execute("DELETE FROM import_batches WHERE is_demo=1")
    return save_batch(store, {"source_format": "demo", "fills": fills, "skipped_count": 0, "warnings": ["Sample data made up for the demo. No fill here was ever placed."]},
                      "Demo autopsy (sample data)", is_demo=True)
