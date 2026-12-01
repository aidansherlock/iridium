"""
Phone push alerts via ntfy (free, no account), Pushover, or Telegram.

ntfy is the easiest: install the ntfy app, subscribe to a topic name you
make up (e.g. `iridium-aidan-x7q2`), put that name in `.env` as NTFY_TOPIC.
Done. Keep the topic name unguessable: anyone who knows it can read it.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from ..data.http import Http

from ..config import Settings
from ..core.odds import fmt_american
from ..data.store import Store
from ..models import Pick, parse_iso

log = logging.getLogger("iridium.alerts")
TIER_RANK = {"A": 0, "B": 1, "C": 2}


def format_pick(p: Pick) -> str:
    what = p.side
    if p.market == "spreads" and p.point is not None:
        what += f" {p.point:+g}"
    elif p.market == "totals" and p.point is not None:
        what += f" {p.point:g}"
    venue = f" @ {p.best_venue.venue} {fmt_american(p.best_venue.decimal)}" if p.best_venue else ""
    stake = f" | stake ${p.stake:,.2f}" if p.stake > 0 else " | no stake"
    return (f"[{p.tier}] {p.event.sport.upper()} {p.event.away} @ {p.event.home}: {what}{venue} | fair {100*p.fair_prob:.0f}% "
            f"EV {100*p.ev:+.1f}% | confluence {p.confluence:.0f} | PSR {p.psr:.0f}{stake}")


class Notifier:
    def __init__(self, settings: Settings, store: Optional[Store] = None):
        self.s = settings
        self.store = store

    def channels(self) -> List[str]:
        ch = []
        if self.s.ntfy_topic:
            ch.append("ntfy")
        if self.s.pushover_user and self.s.pushover_token:
            ch.append("pushover")
        if self.s.telegram_bot_token and self.s.telegram_chat_id:
            ch.append("telegram")
        return ch

    def send(self, title: str, body: str, priority: str = "default") -> Dict[str, str]:
        results: Dict[str, str] = {}
        if self.s.ntfy_topic:
            try:
                st = Http(source="alerts").post(f"{self.s.ntfy_server.rstrip('/')}/{self.s.ntfy_topic}", raw=body.encode("utf-8"),
                                 headers={"Title": title, "Priority": priority, "Tags": "chart_with_upwards_trend"}, timeout=10)
                results["ntfy"] = f"{st}"
            except Exception as e:
                results["ntfy"] = f"error: {e}"
        if self.s.pushover_user and self.s.pushover_token:
            try:
                st = Http(source="alerts").post("https://api.pushover.net/1/messages.json", data={"token": self.s.pushover_token, "user": self.s.pushover_user, "title": title, "message": body}, timeout=10)
                results["pushover"] = f"{st}"
            except Exception as e:
                results["pushover"] = f"error: {e}"
        if self.s.telegram_bot_token and self.s.telegram_chat_id:
            try:
                st = Http(source="alerts").post(f"https://api.telegram.org/bot{self.s.telegram_bot_token}/sendMessage", json_body={"chat_id": self.s.telegram_chat_id, "text": f"{title}\n{body}"}, timeout=10)
                results["telegram"] = f"{st}"
            except Exception as e:
                results["telegram"] = f"error: {e}"
        if not results:
            results["none"] = "no alert channel configured (set NTFY_TOPIC, PUSHOVER_*, or TELEGRAM_* in .env)"
        return results

    def alert_board(self, picks: List[Pick], all_picks: Optional[List[Pick]] = None) -> Dict[str, Any]:
        """Alert on TRANSITIONS, once each: a selection becoming eligible (at or above ALERT_MIN_TIER), and a selection that was
        alerted leaving eligibility or materially changing (stake or price moved by 25% or more). Every alert key expires at
        kickoff, so a game never alerts again after it starts."""
        import json as _json
        from ..models import utcnow
        min_rank = TIER_RANK.get(self.s.alert_min_tier.upper(), 1)
        now = utcnow()
        sent: List[str] = []
        fresh: List[Pick] = []
        gone: List[str] = []
        if self.store:
            for r in self.store.query("SELECT key, value FROM meta WHERE key LIKE 'alerted:%'"):   # expire alert memory at kickoff
                try:
                    v = _json.loads(r["value"])
                    if v.get("commence") and parse_iso(v["commence"]) <= now:
                        self.store.execute("DELETE FROM meta WHERE key=?", (r["key"],))
                except (ValueError, TypeError, AttributeError):
                    self.store.execute("DELETE FROM meta WHERE key=?", (r["key"],))
        current = {p.selection: p for p in (all_picks if all_picks is not None else picks)}
        for p in picks:
            if TIER_RANK.get(p.tier, 9) > min_rank or p.eligibility != "eligible":
                continue
            key = f"alerted:{p.selection}"
            prev = None
            if self.store:
                raw = self.store.meta_get(key)
                prev = _json.loads(raw) if raw and raw.startswith("{") else None
            changed = prev is not None and (abs(p.stake - float(prev.get("stake") or 0)) > 0.25 * max(1.0, float(prev.get("stake") or 0)) or
                                            (p.best_venue and prev.get("decimal") and abs(p.best_venue.decimal - float(prev["decimal"])) > 0.25 * float(prev["decimal"])))
            if prev is not None and not changed:
                continue
            fresh.append(p)
            if self.store:
                self.store.meta_set(key, _json.dumps({"stake": p.stake, "decimal": (p.best_venue.decimal if p.best_venue else None), "commence": p.event.commence.isoformat(), "at": now.isoformat()}))
        if self.store:
            for r in self.store.query("SELECT key, value FROM meta WHERE key LIKE 'alerted:%'"):
                sel = r["key"][len("alerted:"):]
                p = current.get(sel)
                if p is not None and p.eligibility != "eligible" and not r["value"].endswith('"left"}'):
                    gone.append(f"{sel} is no longer eligible ({p.eligibility})")
                    self.store.meta_set(r["key"], r["value"][:-1] + ', "state": "left"}' if r["value"].endswith("}") else r["value"])
        if (not fresh and not gone) or not self.channels():
            return {"sent": 0, "left": len(gone), "channels": self.channels()}
        body = "\n".join(format_pick(p) for p in fresh[:12]) + ("\n" + "\n".join(gone[:8]) if gone else "")
        title = f"Iridium: {len(fresh)} new pick{'s' if len(fresh) != 1 else ''}" + (f", {len(gone)} left" if gone else "")
        res = self.send(title, body.strip(), "high" if any(p.tier == "A" for p in fresh) else "default")
        return {"sent": len(fresh), "left": len(gone), "channels": self.channels(), "results": res}
