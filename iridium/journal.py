"""
The Journal: where a bettor writes down what they actually bet, and finds
out, honestly, how they are doing.

Every entry records the EXACT contract (event, market, side, signed line,
player and stat for props), the price actually taken and where, the stake in
dollars and in units AT PLACEMENT TIME (so changing the unit size later never
rewrites history), the environment the game belongs to, and how strong
Iridium's signal was at the time (tier, movement score, confluence).

Entries are never silently edited: every change after the fact is written to
`journal_corrections` (append-only) with the old and new value. Results come
from an explicit settlement job or from the user, never from reading a page.

From all entries the journal computes, for ONE cohort at a time (environment,
sport, date range):
  accuracy   win rate, overall and by tier / rating band / sport / market
  ROI        profit per dollar staked
  units      profit measured in placement-time units
  P&L curve  cumulative profit, day by day (the chart)
  calendar   profit per day (the month grid)
  drawdown   worst peak-to-trough fall of the cumulative curve
  exposure   money at risk in open bets
The same cohort feeds the summary, the curve, the calendar, the table and the
CSV export, so they always agree.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from .core.odds import american_to_decimal, decimal_to_american
from .data.store import Store
from .models import parse_iso, selection_key, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created TEXT, placed_on TEXT, sport TEXT, event_id TEXT, event_label TEXT, commence TEXT,
  market TEXT, side TEXT, point REAL, odds_decimal REAL, stake REAL, units REAL, venue TEXT,
  tier TEXT, psr REAL, confluence REAL, flags TEXT, fair_prob REAL,
  result TEXT, profit REAL, settled_at TEXT, notes TEXT,
  environment TEXT NOT NULL DEFAULT 'live', selection_key TEXT, placed_at TEXT, unit_size_at_placement REAL,
  price_source TEXT, prop_player TEXT, prop_stat TEXT, decision_id INTEGER, settled_by TEXT, currency TEXT NOT NULL DEFAULT 'USD'
);
CREATE TABLE IF NOT EXISTS journal_corrections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, journal_id INTEGER, at TEXT, field TEXT, old_value TEXT, new_value TEXT, note TEXT
);
"""
JOURNAL_MIGRATIONS = [
    ("environment", "TEXT NOT NULL DEFAULT 'legacy_unverified'"), ("selection_key", "TEXT"), ("placed_at", "TEXT"), ("unit_size_at_placement", "REAL"),
    ("price_source", "TEXT"), ("prop_player", "TEXT"), ("prop_stat", "TEXT"), ("decision_id", "INTEGER"), ("settled_by", "TEXT"), ("currency", "TEXT NOT NULL DEFAULT 'USD'"),
    ("suggested_stake", "REAL"), ("suggested_odds_decimal", "REAL"), ("result_version", "INTEGER"),
    # the quote as it was when saved (IRI-7): the book's own clock, our capture time, the data label and the full quote
    ("quote_source_ts", "TEXT"), ("quote_captured_ts", "TEXT"), ("data_label", "TEXT"), ("sample_version", "TEXT"), ("quote_id", "TEXT"), ("quote_json", "TEXT"),
    ("entry_kind", "TEXT"),
]
DATA_LABELS = ("live", "replay", "fixture", "demo")
ENTRY_KINDS = ("bet", "saved_selection")


def _bets(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The rows a record is counted from. A saved selection (a pick kept to watch, no money on it) is graded and listed, never counted."""
    return [r for r in rows if (r.get("entry_kind") or "bet") == "bet"]

RESULTS = ("WIN", "LOSS", "PUSH", "VOID", "FAIR_PRICE", "PENDING")
MARKETS = ("h2h", "spreads", "totals", "prop")
DEFAULT_SETTINGS: Dict[str, Any] = {
    "bankroll": 1000.0, "unit_size": 10.0, "monthly_goal": 300.0, "my_books": [], "beginner_mode": True, "setup_done": False,
    "max_exposure_pct": 0.15, "max_event_exposure_pct": 0.05, "max_team_exposure_pct": 0.05, "max_venue_exposure_pct": 0.50,
    "display_name": "",          # shown on the Home page (your desk's name); empty = "Your Desk"
    "notify_watches": True,      # send a push alert (on the configured channels) when a watch triggers
}
# Settings a feature adds (iridium/newuser): the key, its default, and the rule that cleans a value before it is stored.
SETTING_COERCE: Dict[str, Any] = {}


def register_setting(key: str, default: Any, coerce: Any) -> None:
    DEFAULT_SETTINGS[key] = default
    SETTING_COERCE[key] = coerce


# Sanity limits on what a request may store. They are far above any real desk; they exist so a slip or a hostile body cannot
# write an amount that breaks every total (or a note the size of a file).
MAX_STAKE = 1_000_000_000.0
MAX_LINE = 10_000.0
MAX_SIDE, MAX_NAME, MAX_NOTES = 120, 120, 2000
SETTING_MAX = {"bankroll": 1e9, "unit_size": 1e7, "monthly_goal": 1e9, "max_exposure_pct": 1.0, "max_event_exposure_pct": 1.0, "max_team_exposure_pct": 1.0, "max_venue_exposure_pct": 1.0}


class ValidationError(ValueError):
    pass


@dataclass
class JournalSummary:
    n: int
    settled: int
    wins: int
    losses: int
    pushes: int
    win_rate: Optional[float]
    profit: float
    staked: float
    roi: Optional[float]
    units: float
    avg_odds_american: Optional[float]
    streak: int                    # +n wins in a row / -n losses in a row
    best_day: Optional[float]
    worst_day: Optional[float]
    pending: int = 0
    exposure: float = 0.0          # stake in open bets
    max_drawdown: float = 0.0      # worst peak-to-trough fall of cumulative profit
    win_interval: Optional[Dict[str, float]] = None
    first_date: Optional[str] = None    # earliest and latest basis dates in the cohort (placement or settlement, as chosen)
    last_date: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return self.__dict__.copy()


class Journal:
    def __init__(self, store: Store):
        self.store = store
        with self.store.tx() as c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(journal)").fetchall()}
            for col, ddl in JOURNAL_MIGRATIONS:
                if col not in cols:
                    c.execute(f"ALTER TABLE journal ADD COLUMN {col} {ddl}")
            c.execute("UPDATE journal SET unit_size_at_placement=COALESCE(unit_size_at_placement, CASE WHEN units>0 THEN stake/units ELSE NULL END)")

    # ------------------------------------------------------------------ settings
    def settings(self) -> Dict[str, Any]:
        raw = self.store.meta_get("user_settings")
        out = dict(DEFAULT_SETTINGS)
        if raw:
            try:
                out.update(json.loads(raw))
            except json.JSONDecodeError:
                pass
        return out

    def save_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        cur = self.settings()
        before = dict(cur)
        for k, v in patch.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k in SETTING_COERCE:                                 # a setting registered by a feature: its own rule decides what is stored
                try:
                    v = SETTING_COERCE[k](v)
                except (TypeError, ValueError):
                    continue
            if k in ("bankroll", "unit_size", "monthly_goal", "max_exposure_pct", "max_event_exposure_pct", "max_team_exposure_pct", "max_venue_exposure_pct"):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(v):                              # NaN or Infinity: not a setting; what was there stays
                    continue
                v = min(max(0.0, v), SETTING_MAX[k])
            if k == "my_books" and v is not None and not isinstance(v, (list, tuple)):
                continue                                    # one piece of text or a number is not a list of books: what was there stays
            if k == "my_books":
                listed: Any = v or []
                v = [x for x in (x.strip().lower() for x in listed if isinstance(x, str)) if re.fullmatch(r"[a-z0-9_]{1,40}", x)][:80]      # book keys, never free text
            if k in ("beginner_mode", "setup_done", "notify_watches"):
                v = bool(v)
            if k == "display_name":
                v = str(v or "").strip()[:40]
            cur[k] = v
        if "bankroll" in patch and (cur["bankroll"] != before["bankroll"] or not before["setup_done"]):
            self.store.meta_set("bankroll_set_at", utcnow().isoformat())      # bets settled after this move it (engine/ticket.day_bankroll)
        self.store.meta_set("user_settings", json.dumps(cur))
        return cur

    # ------------------------------------------------------------------ entries
    def validate(self, entry: Dict[str, Any], unit: float) -> Dict[str, Any]:
        """ONE validation for create and edit: the exact contract, a real price, the stake the user actually risked.
        Returns the clean fields plus the rebuilt identity (selection_key) and derived numbers (units, profit)."""
        market = str(entry.get("market") or "").lower()
        if market not in MARKETS:
            raise ValidationError(f"market must be one of {MARKETS}")
        side = str(entry.get("side") or "").strip()
        if not side:
            raise ValidationError("side is required")
        if len(side) > MAX_SIDE:
            raise ValidationError(f"side must be {MAX_SIDE} characters or fewer")
        odds_dec = _f(entry.get("odds_decimal"))
        if odds_dec is None and entry.get("odds_american") not in (None, ""):
            try:
                odds_dec = american_to_decimal(float(entry["odds_american"]))
            except (TypeError, ValueError):
                raise ValidationError("odds must be a number such as -110 or +140")
        if odds_dec is None:
            raise ValidationError("odds are required: enter the price you actually took")
        if not (1.0 < odds_dec < 1000.0):
            raise ValidationError("odds must be a valid price (decimal above 1.0)")
        point = _f(entry.get("point"))
        if market in ("spreads", "totals", "prop") and point is None:
            raise ValidationError("a line is required for spreads, totals and props")
        if point is not None and abs(point) > MAX_LINE:
            raise ValidationError("the line is not a plausible number")
        stake = _f(entry.get("stake"))
        units = _f(entry.get("units"))
        if stake is None and units is not None:
            stake = units * unit
        if stake is None or stake < 0:
            raise ValidationError("stake must be zero or more")
        if stake > MAX_STAKE:
            raise ValidationError(f"stake must be under {MAX_STAKE:,.0f}")
        units = units if units is not None else (stake / unit if unit else 0.0)
        placed = str(entry.get("placed_on") or date.today().isoformat())      # the user's own day, as the bet form sends it (not the UTC day)
        try:
            date.fromisoformat(placed)
        except ValueError:
            raise ValidationError("placed_on must be a date (YYYY-MM-DD)")
        result = str(entry.get("result") or "PENDING").upper()
        if result not in RESULTS:
            raise ValidationError(f"result must be one of {RESULTS}")
        fair = _f(entry.get("fair_prob"))
        if fair is not None and not (0.0 < fair < 1.0):
            raise ValidationError("fair_prob must be between 0 and 1")
        event_id = entry.get("event_id") or None
        if market == "prop":
            skey = f"{event_id or 'manual'}|prop|{entry.get('prop_player') or side}|{entry.get('prop_stat') or ''}|{side}|{point:g}"
        else:
            skey = selection_key(event_id or "manual", market, side, point)
        return {"market": market, "side": side, "odds_decimal": odds_dec, "point": point, "stake": stake, "units": units, "placed_on": placed, "result": result,
                "fair_prob": fair, "event_id": event_id, "selection_key": skey, "profit": _profit(result, stake, odds_dec),
                "venue": (str(entry.get("venue") or "").strip().lower()[:MAX_NAME] or None), "notes": _text(entry.get("notes"), MAX_NOTES), "prop_player": _text(entry.get("prop_player"), MAX_NAME), "prop_stat": _text(entry.get("prop_stat"), MAX_NAME)}

    def add(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and write one bet. Odds are REQUIRED (no invented -110); the price source is recorded. The stake is
        what the user entered; Iridium's suggestion, if any, is kept separately and never replaces it."""
        s = self.settings()
        unit = float(s.get("unit_size") or 0) or 1.0
        v = self.validate(entry, unit)
        flags = entry.get("flags") or []
        environment = str(entry.get("environment") or "").lower()
        ev = self.store.get_event(v["event_id"]) if v["event_id"] else None
        if ev is not None:
            environment = ev.environment
        elif not environment:
            environment = "live"
        price_source = str(entry.get("price_source") or ("book_quote" if entry.get("venue") and entry.get("odds_decimal") else "user"))
        q = self._saved_quote(entry, environment)
        if q["data_label"] == "fixture" and environment == "live":
            raise ValidationError("a fixture quote can never be saved as a live entry")
        self.store.execute(
            "INSERT INTO journal(created,placed_on,sport,event_id,event_label,commence,market,side,point,odds_decimal,stake,units,venue,tier,psr,confluence,flags,fair_prob,result,profit,settled_at,notes,"
            "environment,selection_key,placed_at,unit_size_at_placement,price_source,prop_player,prop_stat,decision_id,settled_by,suggested_stake,suggested_odds_decimal,"
            "quote_source_ts,quote_captured_ts,data_label,sample_version,quote_id,quote_json,entry_kind) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (utcnow().isoformat(), v["placed_on"], entry.get("sport"), v["event_id"], entry.get("event_label"), entry.get("commence"),
             v["market"], v["side"], v["point"], v["odds_decimal"], v["stake"], v["units"], v["venue"], entry.get("tier") or None, _f(entry.get("psr")), _f(entry.get("confluence")), json.dumps(flags), v["fair_prob"],
             v["result"], v["profit"], utcnow().isoformat() if v["result"] != "PENDING" else None, v["notes"],
             environment, v["selection_key"], utcnow().isoformat(), unit, price_source, v["prop_player"], v["prop_stat"], entry.get("decision_id"),
             "user" if v["result"] != "PENDING" else None, _f(entry.get("suggested_stake")), _f(entry.get("suggested_odds_decimal")),
             q["source_ts"], q["captured_ts"], q["data_label"], q["sample_version"], q["quote_id"], q["json"], q["kind"]),
        )
        rid = self.store.query("SELECT last_insert_rowid()")[0][0]
        return self.get(int(rid))

    @staticmethod
    def _saved_quote(entry: Dict[str, Any], environment: str) -> Dict[str, Any]:
        """The quote snapshot kept with an entry. The data label is explicit when given; otherwise it follows the
        environment (demo rows are synthetic, never live). The full quote is stored as JSON so reopening shows it as saved."""
        quote = entry.get("quote") if isinstance(entry.get("quote"), dict) else None
        label = str(entry.get("data_label") or (quote or {}).get("data_label") or "").lower()
        if not label:
            label = {"live": "live", "replay": "replay", "paper": "replay"}.get(environment, "demo")
        if label not in DATA_LABELS:
            raise ValidationError(f"data_label must be one of {DATA_LABELS}")
        kind = str(entry.get("entry_kind") or "bet")
        if kind not in ENTRY_KINDS:
            raise ValidationError(f"entry_kind must be one of {ENTRY_KINDS}")
        src = entry.get("quote_source_ts") or (quote or {}).get("source_ts")
        cap = entry.get("quote_captured_ts") or (quote or {}).get("captured_ts")
        for name, v in (("quote source time", src), ("quote capture time", cap)):
            if v:
                try:
                    parse_iso(str(v))
                except ValueError:
                    raise ValidationError(f"{name} must be an ISO time")
        keep = {k: quote.get(k) for k in ("book", "name", "decimal", "american", "line", "side", "source_ts", "captured_ts", "quote_id", "data_label", "sample_version", "freshness", "clock", "tie_rule", "contract_id", "protected")} if quote else None
        return {"source_ts": src or None, "captured_ts": cap or None, "data_label": label, "sample_version": entry.get("sample_version") or (quote or {}).get("sample_version"),
                "quote_id": entry.get("quote_id") or (quote or {}).get("quote_id"), "json": json.dumps(keep, default=str) if keep else None, "kind": kind}

    def get(self, rid: int) -> Dict[str, Any]:
        r = self.store.query("SELECT * FROM journal WHERE id=?", (rid,))
        return _row(r[0]) if r else {}

    def settle(self, rid: int, result: str, profit: Optional[float] = None, by: str = "user", note: str = "") -> Dict[str, Any]:
        result = result.upper()
        if result not in RESULTS:
            raise ValidationError(f"result must be one of {RESULTS}")
        row = self.get(rid)
        if not row:
            raise KeyError(rid)
        p = _f(profit) if profit is not None else _profit(result, row["stake"], row["odds_decimal"])
        if profit is not None and p is None:
            raise ValidationError("profit must be a number")
        if row["result"] == result and not _differs(row.get("profit"), p):
            return row                                                    # nothing new: a repeated settle is not an event (time, author and log stay)
        first = row.get("settled_at") if row["result"] != "PENDING" else None       # a correction keeps the time the bet was first settled
        with self.store.tx() as c:                                        # the audit rows and the change land together or not at all
            if row["result"] != result:
                c.execute("INSERT INTO journal_corrections(journal_id,at,field,old_value,new_value,note) VALUES(?,?,?,?,?,?)", (rid, utcnow().isoformat(), "result", row["result"], result, note or f"settled by {by}"))
            if (row.get("profit") is None) != (p is None) or (p is not None and row.get("profit") is not None and abs(float(row["profit"]) - p) > 1e-9):
                c.execute("INSERT INTO journal_corrections(journal_id,at,field,old_value,new_value,note) VALUES(?,?,?,?,?,?)", (rid, utcnow().isoformat(), "profit", row.get("profit"), p, note or f"settled by {by}"))
            c.execute("UPDATE journal SET result=?, profit=?, settled_at=?, settled_by=? WHERE id=?",
                      (result, p, (first or utcnow().isoformat()) if result != "PENDING" else None, by if result != "PENDING" else None, rid))
        return self.get(rid)

    def update(self, rid: int, patch: Dict[str, Any], note: str = "") -> Dict[str, Any]:
        """Edit an entry through the same validation as create. The identity (selection_key) and the derived numbers (units,
        profit) are rebuilt from the merged row; every changed field, including a changed profit, is written to the
        corrections log in the same transaction as the change."""
        row = self.get(rid)
        if not row:
            raise KeyError(rid)
        allowed = {"notes", "stake", "units", "odds_decimal", "venue", "placed_on", "side", "point", "market", "prop_player", "prop_stat"}
        merged = {k: row.get(k) for k in ("market", "side", "odds_decimal", "point", "stake", "placed_on", "result", "fair_prob", "event_id", "venue", "notes", "prop_player", "prop_stat")}
        touched = {k: v for k, v in patch.items() if k in allowed}
        # the edit form shows the price as whole American odds and sends that back: 1.91 returns as -110 = 1.9091. The same
        # whole American price as the stored one is the stored price, not a change.
        try:
            if "odds_decimal" in touched and decimal_to_american(float(touched["odds_decimal"])) == decimal_to_american(float(row["odds_decimal"])) \
                    and abs(float(touched["odds_decimal"]) - american_to_decimal(decimal_to_american(float(row["odds_decimal"])))) < 1e-6:
                del touched["odds_decimal"]
        except (TypeError, ValueError):
            pass
        if "stake" in touched or "units" in touched:
            merged["units"] = None                                       # units follow the stake at the placement-time unit size
        merged.update(touched)
        unit = float(row.get("unit_size_at_placement") or 0) or float(self.settings().get("unit_size") or 0) or 1.0
        v = self.validate(merged, unit)
        fields = {"market": v["market"], "side": v["side"], "odds_decimal": v["odds_decimal"], "point": v["point"], "stake": v["stake"], "units": v["units"],
                  "placed_on": v["placed_on"], "venue": v["venue"], "notes": v["notes"], "prop_player": v["prop_player"], "prop_stat": v["prop_stat"],
                  "selection_key": v["selection_key"]}
        # the amount is rebuilt only when the stake or the price really changed; a note or venue edit leaves a settled amount as it is
        if row["result"] != "PENDING" and (_differs(row.get("stake"), v["stake"]) or _differs(row.get("odds_decimal"), v["odds_decimal"])):
            fields["profit"] = v["profit"]
        changes = [(k, row.get(k), val) for k, val in fields.items() if _differs(row.get(k), val)]
        if not changes:
            return row
        with self.store.tx() as c:
            for k, old, new in changes:
                c.execute("INSERT INTO journal_corrections(journal_id,at,field,old_value,new_value,note) VALUES(?,?,?,?,?,?)",
                          (rid, utcnow().isoformat(), k, None if old is None else str(old), None if new is None else str(new), note))
            c.execute("UPDATE journal SET " + ", ".join(f"{k}=?" for k, _o, _n in changes) + " WHERE id=?", [new for _k, _o, new in changes] + [rid])
        return self.get(rid)

    def delete(self, rid: int, note: str = "") -> None:
        row = self.get(rid)
        if row:
            self._correct(rid, "deleted", json.dumps(row, default=str), None, note or "deleted by user")
        self.store.execute("DELETE FROM journal WHERE id=?", (rid,))

    def corrections(self, rid: Optional[int] = None, limit: int = 200) -> List[Dict[str, Any]]:
        q, args = "SELECT * FROM journal_corrections", []
        if rid is not None:
            q += " WHERE journal_id=?"
            args.append(rid)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.store.query(q, args)]

    def _correct(self, rid: int, field: str, old: Any, new: Any, note: str) -> None:
        self.store.execute("INSERT INTO journal_corrections(journal_id,at,field,old_value,new_value,note) VALUES(?,?,?,?,?,?)",
                           (rid, utcnow().isoformat(), field, None if old is None else str(old), None if new is None else str(new), note))

    # ------------------------------------------------------------------ cohorts
    # A cohort is ONE set of rows chosen by environment, sport, market and a date range on an explicit date BASIS:
    #   placed   the day the bet was placed (placed_on)
    #   settled  the day it settled (settled_at); a pending bet keeps its placement day so it is still listed
    # Every number on the Journal page (tiles, chart, calendar, accuracy, table, CSV) comes from that one set, ordered the same way.
    BASES = ("placed", "settled")

    @staticmethod
    def basis_date(r: Dict[str, Any], basis: str) -> Optional[str]:
        if basis == "settled" and r.get("settled_at"):
            return str(r["settled_at"])[:10]
        return r.get("placed_on")

    TABLE_ROWS = 5000        # ponytail: the newest rows a screen is sent; every total is computed over all rows. Page the table if anyone scrolls this far.

    def entries(self, limit: Optional[int] = 500, sport: Optional[str] = None, environment: Optional[str] = None,
                since: Optional[str] = None, until: Optional[str] = None, market: Optional[str] = None, basis: str = "placed") -> List[Dict[str, Any]]:
        """ONE cohort query used by every summary, chart, calendar, table and export. `limit=None` reads every row: totals and
        settlement must, or the oldest bets drop out of the record and an old pending bet is never settled."""
        basis = basis if basis in self.BASES else "placed"
        col = "COALESCE(substr(settled_at,1,10), placed_on)" if basis == "settled" else "placed_on"
        q, args = "SELECT * FROM journal WHERE 1=1", []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        if environment:
            q += " AND environment=?"
            args.append(environment)
        if market:
            q += " AND market=?"
            args.append(market)
        if since:
            q += f" AND {col}>=?"
            args.append(since)
        if until:
            q += f" AND {col}<=?"
            args.append(until)
        q += f" ORDER BY {col} DESC, id DESC LIMIT ?"
        args.append(-1 if limit is None else limit)
        rows = [_row(r) for r in self.store.query(q, args)]
        for r in rows:
            r["basis_date"] = self.basis_date(r, basis)
        return rows

    def cohort(self, sport: Optional[str] = None, environment: Optional[str] = None, since: Optional[str] = None, until: Optional[str] = None,
               market: Optional[str] = None, year: Optional[int] = None, month: Optional[int] = None, basis: str = "placed", all_rows: bool = False) -> Dict[str, Any]:
        basis = basis if basis in self.BASES else "placed"
        rows = self.entries(limit=None, sport=sport, environment=environment, since=since, until=until, market=market, basis=basis)
        today = date.today()
        y, m = (year or today.year), (month or today.month)
        return {
            "filters": {"sport": sport, "environment": environment, "since": since, "until": until, "market": market, "basis": basis},
            "settings": self.settings(), "entries": rows if all_rows else rows[:self.TABLE_ROWS], "entries_shown": len(rows) if all_rows else min(len(rows), self.TABLE_ROWS), "summary": self.summary(rows, basis).to_dict(), "daily": self.daily(rows, basis),
            "curve": self.curve(rows, basis), "breakdown": self.breakdown(rows), "month": self.month(y, m, rows, basis),
            "corrections": self.corrections(limit=50), "n": len(rows),
        }

    def settle_from_results(self, environment: Optional[str] = None) -> int:
        """Settle pending entries whose game has a final score in the store (explicit job; never runs on read)."""
        from .signals.ledger import grade_side
        from .engine.settle import by_tie_rule
        from . import sports
        n = 0
        for row in self.entries(limit=None, environment=environment):
            if row["result"] != "PENDING" or not row.get("event_id") or row["market"] == "prop":
                continue
            res = self.store.get_result(row["event_id"])
            ev = self.store.get_event(row["event_id"])
            if not res or not ev:
                continue
            raw = grade_side(row["market"], row["side"], row.get("point"), ev.home, ev.away, res[0], res[1], sports.get(ev.sport).three_way)
            rule = self.tie_rule(row)
            g = by_tie_rule(raw, rule, row.get("venue"))          # None on a tie at a contract venue whose rule is not on record: left pending
            if g:
                half = round(float(row["stake"] or 0) * (0.5 * float(row["odds_decimal"]) - 1.0), 2) if raw == "PUSH" and rule == "half" else None
                self.settle(row["id"], g, profit=half, by="result_feed", note=f"final score {res[0]:g}-{res[1]:g}" + (f" (tie, venue rule: {rule})" if raw == "PUSH" and rule else ""))
                n += 1
        return n

    def tie_rule(self, row: Dict[str, Any]) -> Optional[str]:
        """The venue contract's declared tie rule for a row: from the quote saved with it, else from the decision it was logged from."""
        from .engine.settle import _payload_tie_rule
        try:
            rule = (json.loads(row.get("quote_json") or "null") or {}).get("tie_rule")
        except ValueError:
            rule = None
        if not rule and row.get("decision_id"):
            d = self.store.query("SELECT payload FROM decisions WHERE id=?", (row["decision_id"],))
            rule = _payload_tie_rule(d[0]["payload"], row.get("venue")) if d else None
        return rule

    def auto_settle(self) -> int:   # older name
        return self.settle_from_results()

    # ------------------------------------------------------------------ analysis
    def summary(self, rows: Optional[List[Dict[str, Any]]] = None, basis: str = "placed") -> JournalSummary:
        rows = _bets(rows if rows is not None else self.entries(limit=None))
        settled = [r for r in rows if r["result"] in ("WIN", "LOSS", "PUSH")]
        wins = sum(1 for r in settled if r["result"] == "WIN")
        losses = sum(1 for r in settled if r["result"] == "LOSS")
        pushes = sum(1 for r in settled if r["result"] == "PUSH")
        decided = wins + losses
        profit = sum(float(r["profit"] or 0) for r in settled)
        staked = sum(float(r["stake"] or 0) for r in settled)
        units = sum(_units_of(r) for r in settled)
        odds = [float(r["odds_decimal"]) for r in settled if r.get("odds_decimal")]
        avg_odds = None
        if odds:
            mean_dec = sum(odds) / len(odds)
            avg_odds = float(decimal_to_american(mean_dec)) if mean_dec > 1 else None
        streak = 0
        for r in sorted(settled, key=lambda x: (self.basis_date(x, basis) or "", x["id"]), reverse=True):
            if r["result"] == "PUSH":
                continue
            sgn = 1 if r["result"] == "WIN" else -1
            if streak == 0 or (streak > 0) == (sgn > 0):
                streak += sgn
            else:
                break
        daily = self.daily(rows, basis)
        days = [d["profit"] for d in daily if d["settled"]]
        curve = self.curve(rows, basis)
        peak, dd = 0.0, 0.0
        for c in curve:
            peak = max(peak, c["cumulative"])
            dd = max(dd, peak - c["cumulative"])
        pending = [r for r in rows if r["result"] == "PENDING"]
        dates = sorted(d for d in (self.basis_date(r, basis) for r in rows) if d)
        return JournalSummary(len(rows), len(settled), wins, losses, pushes, (wins / decided) if decided else None,
                              round(profit, 2), round(staked, 2), (profit / staked) if staked else None, round(units, 4), avg_odds, streak,
                              max(days) if days else None, min(days) if days else None, len(pending), round(sum(float(r["stake"] or 0) for r in pending), 2), round(dd, 2),
                              _wilson(wins, decided), (dates[0] if dates else None), (dates[-1] if dates else None))

    def daily(self, rows: Optional[List[Dict[str, Any]]] = None, basis: str = "placed") -> List[Dict[str, Any]]:
        rows = _bets(rows if rows is not None else self.entries(limit=None))
        by: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            day = self.basis_date(r, basis) or ""
            d = by.setdefault(day, {"date": day, "profit": 0.0, "bets": 0, "settled": 0, "wins": 0, "units": 0.0})
            d["bets"] += 1
            if r["result"] in ("WIN", "LOSS", "PUSH"):
                d["settled"] += 1
                d["profit"] += float(r["profit"] or 0)
                d["units"] += _units_of(r)
                d["wins"] += 1 if r["result"] == "WIN" else 0
        for d in by.values():
            d["profit"], d["units"] = round(d["profit"], 2), round(d["units"], 2)
        return sorted(by.values(), key=lambda x: x["date"])

    def curve(self, rows: Optional[List[Dict[str, Any]]] = None, basis: str = "placed") -> List[Dict[str, Any]]:
        total = 0.0
        out = []
        for d in self.daily(rows, basis):
            if not d["settled"]:
                continue
            total += d["profit"]
            out.append({"date": d["date"], "cumulative": round(total, 2), "profit": round(d["profit"], 2)})
        return out

    def breakdown(self, rows: Optional[List[Dict[str, Any]]] = None) -> Dict[str, List[Dict[str, Any]]]:
        rows = _bets(rows if rows is not None else self.entries(limit=None))
        settled = [r for r in rows if r["result"] in ("WIN", "LOSS", "PUSH")]

        def bucket_psr(v):
            if v is None:
                return "no signal"
            v = float(v)
            return "86+" if v >= 86 else ("84-85" if v >= 84 else ("80-83" if v >= 80 else ("70-79" if v >= 70 else "under 70")))

        def agg(keyfn, label):
            g: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"n": 0, "wins": 0, "losses": 0, "profit": 0.0, "staked": 0.0, "odds": []})
            for r in settled:
                k = keyfn(r) or "n/a"
                g[k]["n"] += 1
                g[k]["wins"] += 1 if r["result"] == "WIN" else 0
                g[k]["losses"] += 1 if r["result"] == "LOSS" else 0
                g[k]["profit"] += float(r["profit"] or 0)
                g[k]["staked"] += float(r["stake"] or 0)
                if r.get("odds_decimal"):
                    g[k]["odds"].append(float(r["odds_decimal"]))
            out = []
            for k, v in g.items():
                dec = v["wins"] + v["losses"]
                mean_dec = (sum(v["odds"]) / len(v["odds"])) if v["odds"] else None
                out.append({label: k, "n": v["n"], "wins": v["wins"], "losses": v["losses"], "win_rate": (v["wins"] / dec) if dec else None,
                            "win_interval": _wilson(v["wins"], dec), "profit": round(v["profit"], 2), "roi": (v["profit"] / v["staked"]) if v["staked"] else None,
                            "avg_odds_american": (decimal_to_american(mean_dec) if mean_dec and mean_dec > 1 else None)})
            return sorted(out, key=lambda x: -x["n"])

        def cumulative(thresholds=(86, 85, 84, 80, 75, 70)):
            out = []
            for t in thresholds:
                sub = [r for r in settled if r.get("psr") is not None and float(r["psr"]) >= t]
                dec = [r for r in sub if r["result"] in ("WIN", "LOSS")]
                wins = sum(1 for r in dec if r["result"] == "WIN")
                pending = sum(1 for r in rows if r["result"] == "PENDING" and r.get("psr") is not None and float(r["psr"]) >= t)
                staked = sum(float(r["stake"] or 0) for r in sub)
                out.append({"threshold": t, "label": f"{t}+", "n": len(sub), "wins": wins, "losses": len(dec) - wins, "pending": pending,
                            "win_rate": (wins / len(dec)) if dec else None, "win_interval": _wilson(wins, len(dec)), "profit": round(sum(float(r["profit"] or 0) for r in sub), 2),
                            "roi": (sum(float(r["profit"] or 0) for r in sub) / staked) if staked else None})
            return out

        return {
            "by_tier": agg(lambda r: r.get("tier"), "key"),
            "by_psr": agg(lambda r: bucket_psr(r.get("psr")), "key"),
            "by_rating": cumulative(),
            "by_sport": agg(lambda r: r.get("sport"), "key"),
            "by_market": agg(lambda r: r.get("market"), "key"),
            "by_book": agg(lambda r: r.get("venue"), "key"),
        }

    def month(self, year: int, month: int, rows: Optional[List[Dict[str, Any]]] = None, basis: str = "placed") -> Dict[str, Any]:
        base = rows if rows is not None else self.entries(limit=None)
        rows = [r for r in base if (self.basis_date(r, basis) or "").startswith(f"{year:04d}-{month:02d}")]
        daily = {d["date"]: d for d in self.daily(rows, basis)}
        s = self.summary(rows, basis)
        goal = float(self.settings().get("monthly_goal") or 0)
        return {"year": year, "month": month, "days": daily, "summary": s.to_dict(), "goal": goal, "progress": (s.profit / goal) if goal else None}

    def export_csv(self, rows: List[Dict[str, Any]]) -> str:
        cols = ["id", "basis_date", "placed_on", "placed_at", "environment", "sport", "event_label", "event_id", "market", "side", "point", "prop_player", "prop_stat",
                "selection_key", "odds_american", "odds_decimal", "venue", "price_source", "stake", "units", "unit_size_at_placement", "suggested_stake", "suggested_odds_decimal", "tier", "psr", "confluence",
                "fair_prob", "result", "profit", "settled_at", "settled_by", "notes",
                "entry_kind", "data_label", "sample_version", "quote_id", "quote_source_ts", "quote_captured_ts"]
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: csv_cell(r.get(k)) for k in cols})
        return buf.getvalue()


def csv_cell(v: Any) -> Any:
    """A value for an exported CSV. Text that a spreadsheet would run as a formula (it starts with = + - @, a tab or a return) is
    prefixed with an apostrophe so it opens as text; numbers are left alone, so -110 stays a number."""
    return ("'" + v) if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _differs(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return (a is None) != (b is None)
    try:
        return abs(float(a) - float(b)) > 1e-9
    except (TypeError, ValueError):
        return str(a) != str(b)


def _units_of(r: Dict[str, Any]) -> float:
    """Profit in placement-time units (never re-priced by a later unit-size change)."""
    u = r.get("unit_size_at_placement") or (r["stake"] / r["units"] if r.get("units") else None)
    return (float(r["profit"] or 0) / float(u)) if u else 0.0


def _wilson(k: int, n: int, z: float = 1.96) -> Optional[Dict[str, float]]:
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return {"lo": round(max(0.0, centre - half), 4), "hi": round(min(1.0, centre + half), 4)}


def _profit(result: str, stake: float, odds_decimal: float) -> Optional[float]:
    if result == "WIN":
        return round(stake * (odds_decimal - 1.0), 2)
    if result == "LOSS":
        return round(-stake, 2)
    if result in ("PUSH", "VOID", "FAIR_PRICE"):
        return 0.0
    return None


def _f(v: Any) -> Optional[float]:
    """A number from the request, or None. NaN and Infinity are not amounts: a JSON body may carry them, and one stored
    in a stake would poison every total after it."""
    try:
        x = float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return x if x is None or math.isfinite(x) else None


def _text(v: Any, limit: int) -> Optional[str]:
    """Free text from the request, cut to a sane length (a note is a note, not a file)."""
    return None if v is None else str(v)[:limit]


def _recheck_quote_clock(q: Dict[str, Any], d: Dict[str, Any]) -> None:
    """Read-time re-check of a saved quote's clocks (IRI-15 / IRI-17). The stored row is untouched; when the book or
    capture time is later than the time the quote was measured at (its saved `clock.at`, else the entry's creation
    time), the returned freshness reads "unknown" with the clock error, and the saved value is kept in `freshness_saved`."""
    from .markets.view import clock_error

    def ts(v):
        try:
            return parse_iso(str(v)) if v else None
        except ValueError:
            return None
    at = ts((q.get("clock") or {}).get("at")) or ts(d.get("created"))
    if at is None:
        return
    err = clock_error(ts(d.get("quote_source_ts") or q.get("source_ts")), ts(d.get("quote_captured_ts") or q.get("captured_ts")), at)
    f = q.get("freshness") or {}
    if err and f.get("clock_error") != err:
        q["freshness_saved"] = f or None
        q["freshness"] = {**f, "status": "unknown", "clock_error": err, "rechecked_on_read": True,
                          "price_age_min": None if (f.get("price_age_min") or 0) < 0 else f.get("price_age_min"),
                          "verified_age_min": None if (f.get("verified_age_min") or 0) < 0 else f.get("verified_age_min")}


def _row(r) -> Dict[str, Any]:
    d = dict(r)
    try:
        d["flags"] = json.loads(d.get("flags") or "[]")
    except json.JSONDecodeError:
        d["flags"] = []
    if d.get("odds_decimal"):
        d["odds_american"] = decimal_to_american(float(d["odds_decimal"]))
    try:
        d["quote"] = json.loads(d["quote_json"]) if d.get("quote_json") else None
    except (json.JSONDecodeError, TypeError):
        d["quote"] = None
    q = d["quote"]
    if q:
        _recheck_quote_clock(q, d)
    if q and q.get("american") is not None and d.get("odds_decimal") and q.get("decimal") and abs(float(q["decimal"]) - float(d["odds_decimal"])) < 1e-9:
        d["odds_american"] = int(q["american"])      # the book's own American price, exactly as saved (unless the price was edited later)
    d["units_profit"] = round(_units_of(d), 2) if d.get("profit") is not None else None
    return d


# ------------------------------------------------------------------ the maker desk's settings
def _flag(v: Any) -> bool:
    return v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "yes", "on")


def _between(lo: float, hi: float, hi_open: bool = False, lo_open: bool = False) -> Any:
    """A number inside the range, or ValueError: the save then keeps what was there."""
    def f(v: Any) -> float:
        x = float(v)
        if isinstance(v, bool) or not math.isfinite(x) or x < lo or x > hi or (hi_open and x == hi) or (lo_open and x == lo):
            raise ValueError(v)
        return x
    return f


register_setting("show_tax_breakeven", False, _flag)                          # the 90% loss-cap reference line: off unless asked for
register_setting("tax_marginal_rate", 0.24, _between(0.0, 1.0, hi_open=True))


def _alert_rule(name: str) -> Any:
    def rule(v: Any) -> str:
        from .alerts import push                      # imported when a value arrives: alerts.push imports this module's Store neighbours
        return getattr(push, name)(v)
    return rule


register_setting("discord_webhook", "", _alert_rule("discord_webhook"))       # where alerts go: the user's own Discord channel
register_setting("ntfy_topic", "", _alert_rule("ntfy_topic"))                 # and their ntfy topic
register_setting("alert_min_edge", 2.0, _between(0.0, 50.0))                  # the net edge a selection needs before it alerts, in percent
register_setting("maker_default_contracts", 100.0, _between(0.0, 1e6, lo_open=True))    # the order size a maker plan and a new guard start from
register_setting("maker_min_ev_pct", 1.5, _between(0.0, 50.0))                # the edge a resting bid must keep, in percent
register_setting("maker_pre_tipoff_cancel_min", 10.0, _between(0.0, 1440.0))  # how long before the start a guard says to cancel
