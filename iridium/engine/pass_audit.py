"""Passed against taken: the desk's calls split by whether the user logged a bet on them. Read-only: it reads the sealed
decisions (through audit_ledger.calls, so a call is the first look at a contract before its game) and the journal, and
writes nothing. It answers one question: did the user's own choosing do better or worse than the calls they let go.

A call is "taken" when a journal entry in the same environment carries its decision id or its selection key. Both cohorts are
graded the same way, against the Pinnacle close; a small cohort says little, so each figure carries its count."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..data.store import Store
from . import audit_ledger

NOTE = ("Taken: calls with a bet in your journal. Passed: calls the desk made that you did not log. Both are graded against the Pinnacle close. "
        "A small count says little, and neither row is a record of profit.")


def cohorts(store: Store, environment: str, sport: Optional[str] = None) -> Dict[str, Any]:
    calls = audit_ledger.calls(store, environment, sport)
    keys = {r["id"]: r["selection_key"] for r in store.query("SELECT id, selection_key FROM decisions WHERE environment=?", (environment,))}
    has_journal = store.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='journal'")
    bets = store.query("SELECT decision_id, selection_key FROM journal WHERE environment=?", (environment,)) if has_journal else []
    by_id, by_key = {b["decision_id"] for b in bets if b["decision_id"] is not None}, {b["selection_key"] for b in bets if b["selection_key"]}
    taken = [c for c in calls if c["id"] in by_id or keys.get(c["id"]) in by_key]
    took = {c["id"] for c in taken}

    def row(name: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        s = audit_ledger.summarize(rows)
        return {"cohort": name, "n": len(rows), "graded_close": s["graded_close"], "beat_rate": s["beat_rate"], "avg_clv_points": s["avg_clv_points"],
                "clv_t": s["clv_t"], "price_wins": s["price_wins"]}

    return {"environment": environment, "sport": sport, "cohorts": [row("Taken", taken), row("Passed", [c for c in calls if c["id"] not in took])], "note": NOTE}
