"""
Alerts to a Discord channel (your own webhook) and phone push via ntfy (free, no account), Pushover, or Telegram.

ntfy is the easiest: install the ntfy app, subscribe to a topic name you
make up (e.g. `iridium-aidan-x7q2`), put that name in `.env` as NTFY_TOPIC.
Done. Keep the topic name unguessable: anyone who knows it can read it. A Discord webhook URL is a secret of the
same kind: anyone who has it can post to your channel. Both can be typed in Settings, or set in `.env`.

Two things alert, once each: a board selection that becomes eligible with a Pinnacle movement score of ALERT_MIN_PSR or
more and a net edge at or above the user's minimum (2.0% unless they change it), and a Kalshi resting bid that would keep
MAKER_ALERT_EV after the maker fee while sitting within MAKER_NEAR_CENTS of the ask Iridium saw. An alert is a price
observation. It never places an order and promises nothing.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..data.http import Http

from ..config import Settings
from ..core.odds import fmt_american
from ..data.store import Store
from ..models import Pick, parse_iso

log = logging.getLogger("iridium.alerts")
TIER_RANK = {"A": 0, "B": 1, "C": 2}
ALERT_MIN_PSR = 75.0          # the Pinnacle movement score a selection needs before it alerts
ALERT_MIN_EDGE_PCT = 2.0      # the default net edge after fees, in percent; the user's own setting replaces it
MAKER_ALERT_EV = 0.03         # a resting bid alerts when it keeps this much after the maker fee
MAKER_NEAR_CENTS = 2          # and sits within this many cents of the ask: a bid far under the market is not news
DISCORD_WEBHOOK = re.compile(r"https://(?:discord\.com|discordapp\.com)/api/webhooks/\d{5,25}/[A-Za-z0-9_-]{20,120}")
NTFY_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
FOOTER = "Research only. Iridium never places an order and promises no result."


def discord_webhook(v: Any) -> str:
    """A Discord webhook address, or nothing. Any other address is refused, so a setting can never point the desk at another host."""
    v = str(v or "").strip()
    if v and not DISCORD_WEBHOOK.fullmatch(v):
        raise ValueError("not a Discord webhook address")
    return v


def ntfy_topic(v: Any) -> str:
    v = str(v or "").strip()
    if v and not NTFY_TOPIC.fullmatch(v):
        raise ValueError("an ntfy topic is letters, digits, dashes and underscores")
    return v


def discord_embed(title: str, fields: List[Tuple[str, str]], when: datetime) -> Dict[str, Any]:
    return {"title": title[:256], "fields": [{"name": n, "value": str(v)[:1024], "inline": True} for n, v in fields],
            "timestamp": when.isoformat(), "footer": {"text": FOOTER}}


def signal_fields(p: Pick, recipe: str, when: datetime) -> List[Tuple[str, str]]:
    v = p.best_venue
    what = p.side + (f" {p.point:+g}" if p.market == "spreads" and p.point is not None else (f" {p.point:g}" if p.market == "totals" and p.point is not None else ""))
    quote = "Unavailable" if v is None else (f"{100 * v.raw_price:.0f}c, {100 / v.decimal:.1f}% after fees" if v.raw_price is not None else f"{fmt_american(v.decimal)}, {100 / v.decimal:.1f}% implied")
    return [("Contract", what), ("Target Venue", v.venue if v else "Unavailable"), ("Current Quote", quote),
            ("Pinnacle Benchmark", f"{100 * p.fair_prob:.1f}% no-vig, movement score {p.psr:.0f}"),
            ("Action Recipe", recipe), ("Timestamp", when.isoformat())]


def taker_recipe(p: Pick) -> str:
    v = p.best_venue
    if v is None:
        return "No price to act on"
    return f"Take Ask at {100 * v.raw_price:.0f}c" if v.raw_price is not None else f"Take {fmt_american(v.decimal)}"


def maker_bid(p: Pick, taker_rate: float = 0.07) -> Optional[int]:
    """The whole-cent Kalshi bid that keeps MAKER_ALERT_EV on a series with no maker fee, when it would rest within
    MAKER_NEAR_CENTS under the Kalshi ask on this selection. None when the plan is unknown, when there is no Kalshi ask to
    compare with, or when the bid is at the ask or far below it. Whether a series charges a maker fee is not known here,
    so the alert says so."""
    from ..core.ev import maker_limit_plan
    plan = p.maker_plan or {}
    ask = next((v.raw_price for v in p.all_venues if v.venue == "kalshi" and v.raw_price is not None and v.quote_status == "fresh"), None)
    if plan.get("status") != "ok" or ask is None or p.fair_source != "pinnacle":
        return None
    bid = maker_limit_plan(float(plan["fair_prob"]), float(plan.get("contracts") or 100.0), MAKER_ALERT_EV, 0.0, taker_rate=taker_rate,
                           tie_rule=plan.get("tie_rule"), p_tie=float(plan.get("p_tie") or 0.0), p_push=float(plan.get("p_push") or 0.0)).target_maker_bid_cents
    ask_cents = round(100 * ask)
    return bid if bid is not None and ask_cents - MAKER_NEAR_CENTS <= bid < ask_cents else None


def format_pick(p: Pick, stake: Optional[float] = None) -> str:
    """One pick as a line. `stake` is the ticket's; without one the line shows the stake the entry policy gave."""
    what = p.side
    if p.market == "spreads" and p.point is not None:
        what += f" {p.point:+g}"
    elif p.market == "totals" and p.point is not None:
        what += f" {p.point:g}"
    venue = f" @ {p.best_venue.venue} {fmt_american(p.best_venue.decimal)}" if p.best_venue else ""
    amount = p.stake if stake is None else stake
    said = f" | stake ${amount:,.2f}" if amount > 0 else " | no stake"
    return (f"[{p.tier}] {p.event.sport.upper()} {p.event.away} @ {p.event.home}: {what}{venue} | fair {100*p.fair_prob:.0f}% "
            f"EV {100*p.ev:+.1f}% | confluence {p.confluence:.0f} | PSR {p.psr:.0f}{said}")


class Notifier:
    def __init__(self, settings: Settings, store: Optional[Store] = None):
        self.s = settings
        self.store = store

    def _user(self) -> Dict[str, Any]:
        """What the user typed in Settings (their webhook, topic and minimum edge). `.env` is the fallback."""
        if self.store is None:
            return {}
        from ..journal import Journal
        return Journal(self.store).settings()

    @property
    def discord(self) -> str:
        return self._user().get("discord_webhook") or self.s.discord_webhook

    @property
    def topic(self) -> str:
        return self._user().get("ntfy_topic") or self.s.ntfy_topic

    @property
    def min_edge(self) -> float:
        return float(self._user().get("alert_min_edge", ALERT_MIN_EDGE_PCT)) / 100.0

    def channels(self) -> List[str]:
        ch = []
        if self.discord:
            ch.append("discord")
        if self.topic:
            ch.append("ntfy")
        if self.s.pushover_user and self.s.pushover_token:
            ch.append("pushover")
        if self.s.telegram_bot_token and self.s.telegram_chat_id:
            ch.append("telegram")
        return ch

    def send(self, title: str, body: str, priority: str = "default", embeds: Optional[List[Dict[str, Any]]] = None) -> Dict[str, str]:
        results: Dict[str, str] = {}
        if self.discord:
            try:
                payload: Dict[str, Any] = {"username": "Iridium", "embeds": embeds[:10]} if embeds else {"username": "Iridium", "content": f"**{title}**\n{body}\n{FOOTER}"[:2000]}
                results["discord"] = f"{Http(source='alerts').post(discord_webhook(self.discord), json_body=payload, timeout=10)}"
            except Exception as e:
                results["discord"] = f"error: {e}"
        if self.topic:
            try:
                st = Http(source="alerts").post(f"{self.s.ntfy_server.rstrip('/')}/{self.topic}", raw=body.encode("utf-8"),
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
            results["none"] = "no alert channel configured (add a Discord webhook or an ntfy topic in Settings)"
        return results

    def alert_board(self, picks: List[Pick], all_picks: Optional[List[Pick]] = None, stakes: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        """Alert on TRANSITIONS, once each: a selection becoming eligible (at or above ALERT_MIN_TIER, with a movement score of
        ALERT_MIN_PSR or more and a net edge at or above the user's minimum), a Kalshi resting bid worth posting (maker_bid), and a selection that was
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
        min_edge = self.min_edge
        makers: List[Tuple[Pick, int]] = []
        for p in current.values():
            bid = maker_bid(p, self.s.kalshi_fee_rate) if p.event.commence > now else None
            if bid is None or (self.store and self.store.meta_get(f"alerted:maker:{p.selection}")):
                continue
            makers.append((p, bid))
            if self.store:
                self.store.meta_set(f"alerted:maker:{p.selection}", _json.dumps({"bid": bid, "commence": p.event.commence.isoformat(), "at": now.isoformat()}))
        for p in picks:
            if TIER_RANK.get(p.tier, 9) > min_rank or p.eligibility != "eligible" or p.psr < ALERT_MIN_PSR or p.ev < min_edge:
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
        if (not fresh and not gone and not makers) or not self.channels():
            return {"sent": 0, "makers": 0, "left": len(gone), "channels": self.channels()}
        game = lambda p: f"{p.event.away} @ {p.event.home}"
        maker_line = lambda p, bid: f"Post Limit <= {bid}c on Kalshi, {p.side}: keeps {100 * MAKER_ALERT_EV:.0f}% if this series charges no maker fee (not known here)"
        body = "\n".join([format_pick(p, None if stakes is None else stakes.get(p.selection, 0.0)) for p in fresh[:12]] + [f"{game(p)}: {maker_line(p, bid)}" for p, bid in makers[:8]] + gone[:8])
        title = f"Iridium: {len(fresh)} new signal{'s' if len(fresh) != 1 else ''}" + (f", {len(makers)} resting bid{'s' if len(makers) != 1 else ''}" if makers else "") + (f", {len(gone)} left" if gone else "")
        embeds = ([discord_embed(f"[IRIDIUM] Benchmark Signal: {game(p)}", signal_fields(p, taker_recipe(p), now), now) for p in fresh] +
                  [discord_embed(f"[IRIDIUM] Resting Maker Alert: {game(p)}", signal_fields(p, maker_line(p, bid), now), now) for p, bid in makers])
        res = self.send(title, body.strip(), "high" if any(p.tier == "A" for p in fresh) else "default", embeds=embeds or None)
        return {"sent": len(fresh), "makers": len(makers), "left": len(gone), "channels": self.channels(), "results": res}
