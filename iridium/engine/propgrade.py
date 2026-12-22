"""
Grading player props after the game, from a licensed stat source, by each venue's own rule.

  prop_results   the official stat per player per game, VERSIONED: a correction is a new version, the old one is kept.
                 `participated` is yes / no / unknown: "no" needs evidence (a zero-snap row); nothing known = no row at all.
  prop_grades    one grade per proposition per venue (and per contract, for a venue's own contracts):
                 win | loss | push | void | fair_price | pending, with the value graded, its version, the rule and a note.

Rules come from markets/registry.py:
  * Kalshi grades on the stat AS OF its expiration (10:00 AM ET the day after the game) and ignores later corrections:
    the grade is kept and the note says the stat was corrected afterwards.
  * A player who was active and took no snap: Kalshi's football contracts settle at the last pre-game fair price
    (`fair_price`); a sportsbook usually voids (`void`, labelled "book rule unverified").
  * No participation record at all = pending (needs review). A missing player is never graded as a 0.
  * Everything stays pending until the source says the game's stats are final AND the venue's expiration has passed.
  * Sportsbook rows are graded on the latest final value and labelled "book rule unverified".

Stat sources (only those whose terms allow it): NFL from nflverse (weekly player stats, play by play for the first and
last touchdown, snap counts for participation); college from CollegeFootballData / CollegeBasketballData when a key is
set. NBA, WNBA and NHL have no licensed stat source and MLB has no licensed same-day source: their props stay
"pending" with that reason. `settle()` is idempotent: running it again changes nothing.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..data.store import Store
from ..markets import registry as reg
from ..models import Event, parse_iso, utcnow

NO_SOURCE = {"nba": "no licensed stat source", "wnba": "no licensed stat source", "nhl": "no licensed stat source", "soccer": "no licensed stat source", "tennis": "no licensed stat source",
             "mlb": "no licensed same-day source (Retrosheet publishes after the season)"}
GAME_OVER_H = 3.0           # a game this long past its start may have final stats
CORRECTION_DAYS = 16        # stats are re-read this long after a game, so a league correction becomes a new version
FINAL = ("win", "loss", "push", "void", "fair_price")


# ----------------------------------------------------------------------------- clocks
def _nth_sunday(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def eastern_offset(utc: datetime) -> timedelta:
    """US Eastern time's offset from UTC at this instant: -4 h from the second Sunday of March 2:00 AM to the first Sunday of November 2:00 AM, else -5 h."""
    start = datetime.combine(_nth_sunday(utc.year, 3, 2), datetime.min.time(), timezone.utc) + timedelta(hours=7)       # 2:00 AM EST = 07:00 UTC
    end = datetime.combine(_nth_sunday(utc.year, 11, 1), datetime.min.time(), timezone.utc) + timedelta(hours=6)        # 2:00 AM EDT = 06:00 UTC
    return timedelta(hours=-4) if start <= utc < end else timedelta(hours=-5)


def kalshi_expiration(event: Event) -> datetime:
    """10:00 AM Eastern on the day after the game (the game's date in the East), in UTC."""
    local_day = (event.commence + eastern_offset(event.commence)).date() + timedelta(days=1)
    naive = datetime.combine(local_day, datetime.min.time(), timezone.utc) + timedelta(hours=10)
    off = eastern_offset(naive + timedelta(hours=5))
    return naive - off


# ----------------------------------------------------------------------------- stat sources
def _f(v: Any) -> float:
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def nfl_results(event: Event, adapter: Any) -> Optional[Dict[str, Any]]:
    """The game's official player stats from nflverse, keyed by our player IDs ("nfl:<gsis_id>"). None while the game is not in the schedule file with a final score."""
    from ..data import nflverse
    home, away = nflverse.ABBR.get(event.home), nflverse.ABBR.get(event.away)
    if not home or not away:
        return None
    game = None
    for g in adapter.games():
        if g.get("home_team") == home and g.get("away_team") == away and g.get("home_score") not in (None, "") and g.get("away_score") not in (None, ""):
            try:
                if abs((date.fromisoformat(g["gameday"]) - (event.commence + eastern_offset(event.commence)).date()).days) <= 1:
                    game = g
            except (KeyError, ValueError):
                continue
    if game is None:
        return None
    gid, season = game["game_id"], int(game["season"])
    rows = [r for r in adapter.week_stats(season) if r.get("game_id") == gid]
    pfr_to_gsis = {p.get("pfr_id"): p.get("gsis_id") for p in adapter.players() if p.get("pfr_id") and p.get("gsis_id")}
    snaps: Dict[str, float] = {}
    for r in (adapter.snap_counts(season) if hasattr(adapter, "snap_counts") else []):
        if r.get("game_id") == gid and pfr_to_gsis.get(r.get("pfr_player_id")):
            snaps[pfr_to_gsis[r["pfr_player_id"]]] = _f(r.get("offense_snaps")) + _f(r.get("defense_snaps")) + _f(r.get("st_snaps"))
    tds = sorted((r for r in adapter.pbp(season) if r.get("game_id") == gid and str(r.get("touchdown")) in ("1", "1.0") and r.get("td_player_id")),
                 key=lambda r: (-_f(r.get("game_seconds_remaining")), _f(r.get("play_id"))))
    first, last = (tds[0]["td_player_id"], tds[-1]["td_player_id"]) if tds else (None, None)
    players: Dict[str, Dict[str, Any]] = {}
    by_id = {r["player_id"]: r for r in rows}
    for gsis in sorted(set(by_id) | set(snaps)):
        r = by_id.get(gsis)
        if gsis in snaps and snaps[gsis] <= 0 and r is None:
            players[f"nfl:{gsis}"] = {"participated": "no", "stats": {}}                    # dressed, zero snaps: no stat value at all
            continue
        g = r or {}
        st = {k: _f(g.get(c)) for c, k in nflverse.STAT_COLS.items()}
        st["TD"] = sum(_f(g.get(c)) for c in nflverse.TD_COLS)
        st["RUSH_REC_YDS"] = st["RUSH_YDS"] + st["REC_YDS"]
        st.update({"FG": _f(g.get("fg_made")), "KICK_PTS": 3 * _f(g.get("fg_made")) + _f(g.get("pat_made")), "SACKS": _f(g.get("def_sacks")), "SOLO_TKL": _f(g.get("def_tackles_solo")),
                   "TKL_AST": _f(g.get("def_tackles_solo")) + _f(g.get("def_tackle_assists")), "DEF_INT": _f(g.get("def_interceptions"))})
        st["FIRST_TD"], st["LAST_TD"] = (1.0 if gsis == first else 0.0), (1.0 if gsis == last else 0.0)
        players[f"nfl:{gsis}"] = {"participated": "yes", "stats": st}
    version = hashlib.sha1(json.dumps([sorted(by_id.items()), sorted(snaps.items()), [(t["td_player_id"], t.get("play_id")) for t in tds]], sort_keys=True, default=str).encode()).hexdigest()[:12]
    return {"source": "nflverse", "source_version": version, "is_final": True, "players": players,
            "entities": {"no_scorer": {"FIRST_TD": 0.0 if tds else 1.0, "LAST_TD": 0.0 if tds else 1.0}}}


def college_results(event: Event, adapter: Any, store: Store) -> Optional[Dict[str, Any]]:
    """College stats from CollegeFootballData / CollegeBasketballData through the adapter's own player-log reader. A player
    with a line in the game's box score participated; anyone else is unknown. Field names were not checked against a live response."""
    from ..data.players import Crosswalk
    from ..stats.profile import TeamProfile
    if not getattr(adapter, "key", ""):
        return None
    day = event.commence.date()
    home, away = (TeamProfile(event.sport, t, day, date(day.year - 1, 7, 1), source="live") for t in (event.home, event.away))
    adapter.enrich(event, home, away)
    cw = Crosswalk(store)
    players: Dict[str, Dict[str, Any]] = {}
    found = False
    for prof in (home, away):
        for name, logs in prof.player_logs.items():
            for g in logs:
                if abs((g.when - (event.commence + eastern_offset(event.commence)).date()).days) <= 1:
                    found = True
                    res = cw.resolve(name, event.sport, adapter.source, [event.home, event.away], event.id, create=False)
                    if res.player_id:
                        players[res.player_id] = {"participated": "yes", "stats": dict(g.stats)}
    if not found:
        return None
    version = hashlib.sha1(json.dumps(sorted((k, sorted(v["stats"].items())) for k, v in players.items()), default=str).encode()).hexdigest()[:12]
    return {"source": adapter.source, "source_version": version, "is_final": True, "players": players, "entities": {}}


def default_sources(store: Store, settings: Any) -> Dict[str, Callable[[Event], Optional[Dict[str, Any]]]]:
    """Stat sources this build may use, built lazily: nothing is constructed (and nothing is fetched) for a league with no finished game to grade."""
    from ..data import sources as lic
    out: Dict[str, Callable[[Event], Optional[Dict[str, Any]]]] = {}
    if lic.allowed("nflverse", settings):
        def nfl(event: Event, _cache: Dict[str, Any] = {}) -> Optional[Dict[str, Any]]:      # noqa: B006  one adapter per settle run
            from ..data.http import Http
            from ..data.nflverse import NFLVerse
            if "a" not in _cache:
                _cache["a"] = NFLVerse(store=store, http=Http(store, timeout=60, retries=1, settings=settings))
            return nfl_results(event, _cache["a"])
        out["nfl"] = nfl
    for sport, mod, cls, key_attr in (("ncaaf", "cfbd", "CollegeData", "cfbd_api_key"), ("ncaamb", "cbbd", "CollegeBasketballData", "cbbd_api_key")):
        if getattr(settings, key_attr, "") and lic.allowed(mod, settings):
            def college(event: Event, _m: str = mod, _c: str = cls, _k: str = key_attr) -> Optional[Dict[str, Any]]:
                import importlib
                from ..data.http import Http
                adapter = getattr(importlib.import_module(f"iridium.data.{_m}"), _c)(getattr(settings, _k), store=store, http=Http(store, settings=settings))
                return college_results(event, adapter, store)
            out[sport] = college
    return out


# ----------------------------------------------------------------------------- results (versioned)
def latest_result(store: Store, event_id: str, player_id: str, stat: str, period: str = "full_game", as_of: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    rows = store.query("SELECT * FROM prop_results WHERE event_id=? AND player_id=? AND stat=? AND period=? ORDER BY version", (event_id, player_id, stat, period))
    rows = [dict(r) for r in rows if as_of is None or parse_iso(r["observed_at"]) <= as_of]
    return rows[-1] if rows else None


def record(store: Store, event_id: str, player_id: str, stat: str, value: Optional[float], participated: str, source: str, source_version: str, observed_at: datetime,
           is_final: bool, period: str = "full_game") -> bool:
    """Store a stat value. Unchanged = nothing written; a changed value, participation or final flag = a NEW version (the old row stays)."""
    cur = latest_result(store, event_id, player_id, stat, period)
    if cur is not None and cur["value"] == value and cur["participated"] == participated and bool(cur["is_final"]) == bool(is_final):
        return False
    store.execute("INSERT INTO prop_results(event_id, player_id, stat, period, value, participated, source, source_version, observed_at, is_final, version) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (event_id, player_id, stat, period, value, participated, source, source_version, observed_at.isoformat(), 1 if is_final else 0, (cur["version"] + 1) if cur else 1))
    return True


# ----------------------------------------------------------------------------- grading
def parse_key(prop_key: str) -> Optional[Dict[str, Any]]:
    parts = str(prop_key).split("|")
    if len(parts) != 7 or parts[0] != "prop":
        return None
    try:
        return {"event_id": parts[1], "player_id": parts[2], "stat": parts[3], "period": parts[4], "op": parts[5], "k": float(parts[6])}
    except ValueError:
        return None


def outcome(op: str, k: float, value: float) -> Optional[str]:
    if op == ">=":
        return "win" if value >= k else "loss"
    if op == "<=":
        return "win" if value <= k else "loss"
    if op == ">":
        return "win" if value > k else "loss"
    if op == "<":
        return "win" if value < k else "loss"
    if op == "over_push":
        return "push" if value == k else ("win" if value > k else "loss")
    if op == "under_push":
        return "push" if value == k else ("win" if value < k else "loss")
    return None


def _fmt(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:g}"


def grade_one(store: Store, event: Event, prop: Dict[str, Any], venue: str, rule: Dict[str, Any], now: datetime, protected: bool = False) -> Dict[str, Any]:
    """The grade of one proposition at one venue right now: {grade, graded_value, value_version, note}."""
    def pending(why: str) -> Dict[str, Any]:
        return {"grade": "pending", "graded_value": None, "value_version": None, "note": f"pending: {why}"}
    if event.sport in NO_SOURCE:
        return pending(NO_SOURCE[event.sport])
    versions = [dict(r) for r in store.query("SELECT * FROM prop_results WHERE event_id=? AND player_id=? AND stat=? AND period=? ORDER BY version",
                                             (event.id, prop["player_id"], prop["stat"], prop["period"]))]
    if not versions:
        if not store.query("SELECT 1 FROM prop_results WHERE event_id=? LIMIT 1", (event.id,)):
            return pending("the game's statistics are not in the stat source yet")
        return pending("no participation record for this player in the stat source (needs review); a missing player is never graded as 0")
    finals = [v for v in versions if v["is_final"]]
    if not finals:
        return pending("the stat source has not marked this game's statistics final")
    src = f"{finals[-1]['source']} v{{v}}"
    if venue == "kalshi":
        if rule["expiration_rule"] == reg.UNKNOWN:
            use = finals[-1]
            basis = "Kalshi's rule for this contract was not read: graded on the final official value, unverified"
        else:
            exp = kalshi_expiration(event)
            if now < exp:
                return pending(f"before Kalshi's expiration ({exp.strftime('%Y-%m-%d %H:%M')} UTC, 10:00 AM ET the day after the game)")
            before = [v for v in finals if parse_iso(v["observed_at"]) <= exp]
            use = before[-1] if before else finals[0]
            basis = "the stat as of Kalshi's expiration" + ("" if before else " (first read after the expiration)")
        if use["participated"] == "no":
            if rule["dnp_rule"] == reg.UNKNOWN:
                return pending("the player did not play and Kalshi's rule for that was not read for this contract")
            return {"grade": "fair_price", "graded_value": None, "value_version": use["version"],
                    "note": f"The player was active and took no snap: this contract settles at Kalshi's last pre-game fair price, never void ({src.format(v=use['version'])})."}
        res = outcome(prop["op"], prop["k"], use["value"])
        if res is None:
            return pending("this contract type is not graded here")
        if protected and res == "loss":
            return pending("Protected contract not reached: a first-half-only exit would settle at the fair price, and exit data is not in the stat source (needs review)")
        note = f"{_fmt(use['value'])} {prop['stat']}, {basis} ({src.format(v=use['version'])})."
        last = versions[-1]
        if last["version"] != use["version"] and last["value"] != use["value"]:
            note += f" Stat corrected to {_fmt(last['value'])} after settlement; Kalshi's rule ignores corrections."
        return {"grade": res, "graded_value": use["value"], "value_version": use["version"], "note": note}
    use = finals[-1]
    label = "book rule unverified" if venue == "sportsbook" else "venue rule unknown, unverified"
    if use["participated"] == "no":
        return {"grade": "void", "graded_value": None, "value_version": use["version"], "note": f"The player did not play: usually void ({label}; {src.format(v=use['version'])})."}
    res = outcome(prop["op"], prop["k"], use["value"])
    if res is None:
        return pending("this contract type is not graded here")
    note = f"{_fmt(use['value'])} {prop['stat']}, the final official value ({label}; {src.format(v=use['version'])})."
    if use["version"] > 1:
        note += f" Regraded after a stat correction (was {_fmt(versions[-2]['value'])})."
    return {"grade": res, "graded_value": use["value"], "value_version": use["version"], "note": note}


def _upsert_grade(store: Store, prop_key: str, event_id: str, venue: str, contract_id: str, rule_id: str, g: Dict[str, Any], now: datetime) -> bool:
    cur = store.query("SELECT grade, graded_value, value_version, note, rule_id FROM prop_grades WHERE prop_key=? AND venue=? AND contract_id=?", (prop_key, venue, contract_id))
    if cur:
        c = dict(cur[0])
        if (c["grade"], c["graded_value"], c["value_version"], c["note"], c["rule_id"]) == (g["grade"], g["graded_value"], g["value_version"], g["note"], rule_id):
            return False
        if venue == "kalshi" and c["grade"] in FINAL and g["grade"] in FINAL and (c["grade"], c["graded_value"]) != (g["grade"], g["graded_value"]):
            return False                                # a settled Kalshi contract is never re-graded
        store.execute("UPDATE prop_grades SET grade=?, graded_value=?, value_version=?, note=?, rule_id=?, graded_at=? WHERE prop_key=? AND venue=? AND contract_id=?",
                      (g["grade"], g["graded_value"], g["value_version"], g["note"], rule_id, now.isoformat(), prop_key, venue, contract_id))
        return True
    store.execute("INSERT INTO prop_grades(prop_key, event_id, venue, rule_id, grade, graded_value, value_version, graded_at, note, contract_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (prop_key, event_id, venue, rule_id, g["grade"], g["graded_value"], g["value_version"], now.isoformat(), g["note"], contract_id))
    return True


def _journal_props(store: Store, environment: str) -> List[Dict[str, Any]]:
    return [dict(r) for r in store.query("SELECT * FROM journal WHERE market='prop' AND environment=? AND event_id IS NOT NULL", (environment,))]


def _journal_prop(store: Store, ev: Event, row: Dict[str, Any]) -> Optional[Tuple[str, Any]]:
    """(prop_key, parsed) for a journal prop bet, bound through the crosswalk; None when the player, stat, side or line cannot be read."""
    from ..data.players import Crosswalk
    from ..markets.propositions import from_quote
    side = str(row.get("side") or "").strip().lower().split(" ")[0]
    if not row.get("prop_player") or not row.get("prop_stat") or side not in ("over", "under", "yes", "no"):
        return None
    res = Crosswalk(store).resolve(str(row["prop_player"]), ev.sport, "journal", [ev.home, ev.away], ev.id, create=False)
    if not res.player_id:
        return None
    p = from_quote(ev.id, res.player_id, str(row["prop_stat"]).strip().upper(), "full_game", side, row.get("point"))
    return (p.key, parse_key(p.key)) if p else None


def bet_protected(bet: Dict[str, Any], key: str, rows: List[Dict[str, Any]]) -> Optional[bool]:
    """Whether a journal prop bet bought the venue's Protected contract (it pays differently when the player does not score or
    play). True/False when the quote saved with the bet says so; None when it was typed by hand at a venue that offered both,
    so which one was bought is not on record."""
    import json
    try:
        q = json.loads(bet.get("quote_json") or "null") or {}
    except ValueError:
        q = {}
    if q.get("protected") is not None:
        return bool(q["protected"])
    offered = [r for r in rows if r["prop_key"] == key and r["book"] == (bet.get("venue") or "").lower()]
    mine = [r for r in offered if q.get("contract_id") and r["contract_id"] == q["contract_id"]]
    if mine:
        return any("protected" in (r["flags"] or "") for r in mine)
    return None if any("protected" in (r["flags"] or "") for r in offered) else False


def protected_review(store: Store, environment: str) -> List[Dict[str, Any]]:
    """Journal prop bets where it is not on record whether the Protected contract was bought: the ones held pending, and the ones
    settled before this rule (listed, never rewritten).  # ponytail: reads every prop bet on each run; add a date floor if the journal grows large"""
    out = []
    for b in _journal_props(store, environment):
        ev = store.get_event(b["event_id"])
        kp = _journal_prop(store, ev, b) if ev else None
        if kp and bet_protected(b, kp[0], [dict(r) for r in store.query("SELECT DISTINCT prop_key, book, contract_id, flags FROM prop_quotes WHERE event_id=? AND prop_key=?", (ev.id, kp[0]))]) is None:
            out.append({"id": b["id"], "event_id": b["event_id"], "label": b.get("event_label"), "venue": b.get("venue"), "result": b["result"], "profit": b.get("profit"), "settled_at": b.get("settled_at"),
                        "state": "protected_unknown" if b["result"] == "PENDING" else "settled_before_rule"})
    return out


def settle(store: Store, settings: Any, environment: str, now: Optional[datetime] = None, sources: Optional[Dict[str, Callable]] = None) -> Dict[str, int]:
    """Read stats for finished games, store new versions, grade every proposition seen in prop_quotes and every journal
    prop bet. Idempotent. Counts: prop_results (new stat versions), props_changed (grades written), props_graded, props_pending."""
    now = now or utcnow()
    out = {"prop_results": 0, "props_changed": 0, "props_graded": 0, "props_pending": 0, "journal_props_settled": 0}
    lo, hi = (now - timedelta(days=CORRECTION_DAYS)).isoformat(), (now - timedelta(hours=GAME_OVER_H)).isoformat()
    journal = _journal_props(store, environment)
    ids = {r["event_id"] for r in store.query("SELECT DISTINCT event_id FROM prop_quotes WHERE environment=?", (environment,))} | {r["event_id"] for r in journal}
    events = [e for e in (store.get_event(i) for i in sorted(ids)) if e and lo <= e.commence.isoformat() <= hi and (e.environment or "live") == environment]
    if not events:
        return out
    from ..journal import Journal
    for ev in events:
        rows = [dict(r) for r in store.query("SELECT DISTINCT prop_key, book, contract_id, flags, market_key, entity FROM prop_quotes WHERE event_id=? AND prop_key IS NOT NULL", (ev.id,))]
        bets = [(b, _journal_prop(store, ev, b)) for b in journal if b["event_id"] == ev.id]
        props: Dict[str, Any] = {r["prop_key"]: parse_key(r["prop_key"]) for r in rows}      # a key that cannot be parsed is dropped two lines down
        props.update({k: p for _b, kp in bets if kp for k, p in [kp]})
        props = {k: p for k, p in props.items() if p}
        # ---- 1. the official stats, when a source this build may use covers the league
        if ev.sport not in NO_SOURCE:
            if sources is None:
                sources = default_sources(store, settings)
            src = sources.get(ev.sport)
            try:
                got = src(ev) if src else None
            except Exception:                           # noqa: BLE001  a stat source failing never stops settlement; the props stay pending
                got = None
            if got:
                for p in props.values():
                    if p["player_id"].startswith(("no_scorer:", "team:", "entity:")):
                        kind = p["player_id"].split(":")[0]
                        val = (got.get("entities") or {}).get(kind, {}).get(p["stat"])
                        if val is not None and record(store, ev.id, p["player_id"], p["stat"], val, "yes", got["source"], got["source_version"], now, got["is_final"], p["period"]):
                            out["prop_results"] += 1
                        continue
                    pl = got["players"].get(p["player_id"])
                    if pl is None:
                        continue                         # nothing known about this player: no row, so the grade stays pending
                    if pl["participated"] == "no":
                        val = None
                    elif p["stat"] in pl["stats"]:
                        val = pl["stats"][p["stat"]]
                    else:
                        continue                         # the source has no such stat: pending, not zero
                    if record(store, ev.id, p["player_id"], p["stat"], val, pl["participated"], got["source"], got["source_version"], now, got["is_final"], p["period"]):
                        out["prop_results"] += 1
        # ---- 2. one grade per proposition per venue (and per venue contract)
        seen = set()
        for r in rows:
            p = props.get(r["prop_key"])
            if not p:
                continue
            venue = reg.venue_class(r["book"])
            contract = r["contract_id"] or ""
            if (r["prop_key"], venue, contract) in seen:
                continue
            seen.add((r["prop_key"], venue, contract))
            protected = "protected" in (r["flags"] or "")
            mk = r["market_key"].split(":", 1)[1] if r["market_key"].startswith("kalshi:") else r["market_key"]
            rule = reg.rule_for(r["book"], ev.sport, p["stat"], market_key=None if r["market_key"].startswith("kalshi:") else mk, protected=protected)
            g = grade_one(store, ev, p, venue, rule, now, protected)
            if _upsert_grade(store, r["prop_key"], ev.id, venue, contract, reg.rule_id(rule), g, now):
                out["props_changed"] += 1
        # ---- 3. the user's own prop bets, through the same grades
        for bet, kp in bets:
            if not kp:
                continue
            key, p = kp
            venue = reg.venue_class(bet.get("venue") or "sportsbook")
            protected = bet_protected(bet, key, rows)
            if protected is None:
                continue                                 # which contract was bought is not on record: left pending for the user
            rule = reg.rule_for(bet.get("venue") or "sportsbook", ev.sport, p["stat"], protected=protected)
            g = grade_one(store, ev, p, venue, rule, now, protected)
            if not protected and (key, venue, "") not in seen:
                seen.add((key, venue, ""))
                if _upsert_grade(store, key, ev.id, venue, "", reg.rule_id(rule), g, now):
                    out["props_changed"] += 1
            # fair_price is a Kalshi settlement (last pre-game fair), not a sportsbook void: journal shows FAIR_PRICE
            # with profit 0 until a fair settlement price is stored for P&L. Never leave those rows PENDING forever.
            want = {"win": "WIN", "loss": "LOSS", "push": "PUSH", "void": "VOID", "fair_price": "FAIR_PRICE"}.get(g["grade"])
            if want and bet["result"] == "PENDING":
                Journal(store).settle(bet["id"], want, by="prop_stats", note=g["note"])
                out["journal_props_settled"] += 1
    counts = store.query("SELECT SUM(grade<>'pending') AS graded, SUM(grade='pending') AS pending FROM prop_grades g JOIN events e ON e.id=g.event_id WHERE e.environment=?", (environment,))[0]
    out["props_graded"], out["props_pending"] = int(counts["graded"] or 0), int(counts["pending"] or 0)
    return out


def grades_for_event(store: Store, event_id: str) -> List[Dict[str, Any]]:
    """Every grade for a game, with the stat versions behind it, for the Research screen."""
    out = []
    for r in store.query("SELECT * FROM prop_grades WHERE event_id=? ORDER BY prop_key, venue, contract_id", (event_id,)):
        g = dict(r)
        p = parse_key(g["prop_key"]) or {}
        g["versions"] = [dict(v) for v in store.query("SELECT version, value, participated, source, source_version, observed_at, is_final FROM prop_results WHERE event_id=? AND player_id=? AND stat=? AND period=? ORDER BY version",
                                                      (event_id, p.get("player_id"), p.get("stat"), p.get("period")))]
        g.update({k: p.get(k) for k in ("player_id", "stat", "period", "op", "k")})
        out.append(g)
    return out


def check_against_kalshi(store: Store, results: Dict[str, str]) -> Dict[str, Any]:
    """Personal mode, the owner's own record: Kalshi's settled result per ticker against the stat-derived grade of the YES
    side. A second opinion, never the stat. Every mismatch is listed, none is hidden."""
    out: Dict[str, Any] = {"checked": 0, "agree": 0, "mismatches": []}
    for ticker in sorted(results):
        res = str(results[ticker]).lower()
        rows = [dict(r) for r in store.query("SELECT prop_key, grade, graded_value FROM prop_grades WHERE contract_id=? AND venue='kalshi'", (ticker,))]
        yes = next((r for r in rows if (parse_key(r["prop_key"]) or {}).get("op") == ">=" and r["grade"] in ("win", "loss")), None)
        if yes is None or res not in ("yes", "no"):
            continue
        out["checked"] += 1
        if (res == "yes") == (yes["grade"] == "win"):
            out["agree"] += 1
        else:
            stat = (parse_key(yes["prop_key"]) or {}).get("stat")
            out["mismatches"].append({"ticker": ticker, "kalshi_result": res, "our_grade": yes["grade"], "graded_value": yes["graded_value"],
                                      "note": f"Kalshi settled {res.capitalize()}; the licensed stat ({_fmt(yes['graded_value'])} {stat}) grades this contract a {yes['grade']}"})
    return out
