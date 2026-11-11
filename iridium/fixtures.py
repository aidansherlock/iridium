"""
Labelled fixture samples (pilot data, never live): load a published sample folder (e.g. pilot/data/v1) into the store
so the Research flow can open it like any game.

What a load writes (nothing else is touched):
  events row            the quote event, environment "demo" (the app has no "fixture" environment; never "live")
  profile cache         the player's team and the opponent, game logs from game_log.csv (a DNP keeps no PTS value)
  props cache           props:<event_id>, source "fixture", only the CURRENT quote per book and selection
                        (latest source_time not after as_of, status open); superseded rows are listed separately
  meta fixture_events   the slate card for the event, merged into every scan's event list by the dashboard

Every saved or shown record keeps data_label "fixture" and the sample version. Ages are computed at the sample's
fixed as_of, not the wall clock, so counts and screens are reproducible.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .core.odds import decimal_to_american
from .models import Event, parse_iso

META_KEY = "fixture_events_json"
LABELS = ("fixture", "replay", "live")


class FixtureError(ValueError):
    pass


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _rows(path: str) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _bool(v: str) -> bool:
    return str(v).strip().lower() == "true"


def read_sample(folder: str) -> Dict[str, Any]:
    """Read and verify a sample folder in place (files are never copied or edited)."""
    man_path = os.path.join(folder, "MANIFEST.json")
    if not os.path.exists(man_path):
        raise FixtureError(f"no MANIFEST.json in {folder}")
    with open(man_path, encoding="utf-8") as f:
        manifest = json.load(f)
    for name in ("quotes.csv", "game_log.csv"):
        want = ((manifest.get("files") or {}).get(name) or {}).get("sha256")
        got = _sha(os.path.join(folder, name))
        if want and want != got:
            raise FixtureError(f"{name} does not match MANIFEST.json (sha256 {got[:12]} vs {want[:12]}); use a published sample")
    quotes, logs = _rows(os.path.join(folder, "quotes.csv")), _rows(os.path.join(folder, "game_log.csv"))
    labels = {r["data_label"] for r in quotes + logs}
    if labels - {"fixture"}:
        raise FixtureError(f"this loader only takes fixture rows; found {sorted(labels)}")
    return {"manifest": manifest, "quotes": quotes, "logs": logs, "folder": os.path.abspath(folder)}


def as_of(sample: Dict[str, Any]) -> str:
    v = (sample["manifest"] or {}).get("as_of")
    if not v:
        raise FixtureError("MANIFEST.json has no as_of")
    return parse_iso(v).isoformat()


def current_quotes(quotes: List[Dict[str, str]], at: str) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """(current, superseded). Current = per selection key and book, the open row with the latest source_time not after
    `at`. A row without a source_time can still be current but is never fresh (ages are unknown)."""
    cut = parse_iso(at)
    groups: Dict[Tuple, List[Dict[str, str]]] = defaultdict(list)
    for r in quotes:
        key = (r["event_id"], r["player_id"], r["market"], r["side"], float(r["line"]), r["book_key"])
        groups[key].append(r)
    current, superseded = [], []
    for rows in groups.values():
        ok = [r for r in rows if r["status"] == "open" and (not r["source_time"] or parse_iso(r["source_time"]) <= cut)]
        ok.sort(key=lambda r: parse_iso(r["source_time"]) if r["source_time"] else parse_iso(r["captured_time"]))
        cur = ok[-1] if ok else None
        if cur:
            current.append(cur)
        superseded.extend(r for r in rows if r is not cur)
    return current, superseded


def _quote(r: Dict[str, str], version: str) -> Dict[str, Any]:
    dec = float(r["decimal_price"])
    am = int(r["american_price"])
    if decimal_to_american(dec) != am:
        raise FixtureError(f"{r['quote_id']}: american {am} does not match decimal {dec}")
    return {"book": r["book_key"], "name": r["book"], "decimal": dec, "american": am, "line": float(r["line"]),
            "source_ts": parse_iso(r["source_time"]).isoformat() if r["source_time"] else None,
            "captured_ts": parse_iso(r["captured_time"]).isoformat() if r["captured_time"] else None,
            "quote_id": r["quote_id"], "data_label": r["data_label"], "sample_version": version}


def build_props(sample: Dict[str, Any]) -> Dict[str, Any]:
    from .stats import props as P
    from .stats.windows import PROP_MARKETS
    version = sample["manifest"]["sample_version"]
    at = as_of(sample)
    cur, old = current_quotes(sample["quotes"], at)
    stat_map = PROP_MARKETS.get("nba", {})
    rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for r in cur:
        mk = r["market"]
        if mk not in stat_map:
            raise FixtureError(f"{r['quote_id']}: market {mk} is not an NBA prop market in this build")
        row = rows.setdefault(mk, {}).setdefault(r["player_name"], {"player": r["player_name"], "stat": stat_map[mk], "market": mk, "line": None,
                                                                    "over": [], "under": [], "lines": {}})
        q = _quote(r, version)
        row[r["side"]].append(q)
        row["lines"][q["line"]] = row["lines"].get(q["line"], 0) + 1
    markets = {mk: sorted((P._finish(x) for x in by.values()), key=lambda x: x["player"]) for mk, by in rows.items()}
    captured = max(parse_iso(r["captured_time"]) for r in cur)
    payload = P.props_payload(markets, "fixture", 0, fetched=captured)
    payload.update({"data_label": "fixture", "sample_version": version, "as_of": at, "sample_folder": sample["folder"],
                    "superseded": [{**_quote(r, version), "side": r["side"], "player": r["player_name"], "market": r["market"], "note": "superseded: not this book's current price"} for r in old]})
    return payload


def build_profiles(sample: Dict[str, Any], event: Event):
    from .stats.profile import PlayerGame, PlayerInfo, TeamProfile
    version = sample["manifest"]["sample_version"]
    note = f"FIXTURE sample {version}: made-up player, books and prices for testing. Never live, never a performance claim."
    asof_day = date.fromisoformat(sample["quotes"][0]["game_date"])
    season_start = date(2026, 10, 20)
    team = sample["logs"][0]["team"]
    opp_team = event.away if team == event.home else event.home
    prof = TeamProfile("nba", team, asof_day, season_start, source="fixture", notes=[note], event_id=event.id)
    opp = TeamProfile("nba", opp_team, asof_day, season_start, source="fixture", notes=[note, "No fixture game logs for this team."], event_id=event.id)
    for r in sample["logs"]:
        played = _bool(r["played"])
        stats: Dict[str, float] = {"MIN": float(r["minutes"] or 0)}
        if played:
            if r["points"] == "":
                raise FixtureError(f"{r['log_id']}: played with no points (data error)")
            stats["PTS"] = float(r["points"])
        meta = {"log_id": r["log_id"], "status": r["status"], "status_reason": r["status_reason"] or None, "data_label": r["data_label"],
                "sample_version": version, "commence": r["commence_time"]}
        if not played:
            meta["excluded_reason"] = f"{r['status']}" + (f" ({r['status_reason']})" if r["status_reason"] else "")
        prof.add_player_game(r["player_name"], PlayerGame(date.fromisoformat(r["game_date"]), r["opponent"], _bool(r["home"]), stats, meta),
                             PlayerInfo(r["player_name"], "", "player", 1, {"player_id": r["player_id"], "data_label": "fixture"}))
    return (prof, opp) if team == event.home else (opp, prof)


def load_sample(store, folder: str) -> Dict[str, Any]:
    """Write one fixture sample into `store`. Idempotent: loading again replaces the same keys."""
    from .stats import props as P
    from .stats.windows import cache_key, event_windows_summary
    sample = read_sample(folder)
    version = sample["manifest"]["sample_version"]
    q0 = sample["quotes"][0]
    team, opp = q0["team"], q0["opponent"]
    # quotes.csv carries no home flag; v1's DICTIONARY.md names the player's team (Boston Celtics) as home for the quote event
    home, away = team, opp
    ev = Event(q0["event_id"], "nba", "basketball_nba", home, away, parse_iso(q0["commence_time"]), environment="demo")
    store.upsert_event(ev)
    hp, ap = build_profiles(sample, ev)
    for prof, other in ((hp, ap), (ap, hp)):
        payload = {"profile": prof.to_dict(), "opponent": other.team, "event_id": ev.id, "label": ev.label(), "commence": ev.commence.isoformat(),
                   "observed": prof.asof.isoformat(), "data_label": "fixture", "sample_version": version}
        store.cache_put(cache_key("nba", prof.team, ev.id), payload, observed=prof.asof.isoformat(), source_version=f"fixture-{version}")
        if store.cache_get(cache_key("nba", prof.team)) is None:       # never repoint a demo team at the fixture game
            store.cache_put(cache_key("nba", prof.team), {"event_id": ev.id, "label": ev.label(), "commence": ev.commence.isoformat()}, observed=prof.asof.isoformat())
    props = build_props(sample)
    store.cache_put(f"props:{ev.id}", props, observed=props["fetched"], expiry_seconds=12 * 3600, source_version=f"fixture-{version}")
    summ = {k: props.get(k) for k in ("source", "fetched", "rows", "market_keys", "source_oldest", "source_newest", "quotes_without_source")}
    card = {"event": {"id": ev.id, "sport": ev.sport, "league": ev.league, "home": ev.home, "away": ev.away, "commence": ev.commence.isoformat(),
                      "environment": ev.environment, "provider_ids": {}, "game_number": None},
            "data_label": "fixture", "sample_version": version, "as_of": props["as_of"],
            "snapshot_count": 0, "markets": {}, "signals": [], "confluence": [], "trend_table": {}, "matchup_info": {}, "model": None,
            "pinnacle_history": {}, "windows": event_windows_summary(hp, ap), "props": summ, "freshness": {},
            "coverage": {"profiles": {"home": "fixture", "away": "fixture"}, "player_logs": {"home": len(hp.player_logs), "away": len(ap.player_logs)},
                         "starters": {"home": None, "away": None}, "model_inputs_missing": [], "notes": [hp.notes[0]]}}
    others = [c for c in fixture_events(store) if c["event"]["id"] != ev.id]
    store.meta_set(META_KEY, json.dumps(others + [card], default=str))
    shown = [q["quote_id"] for rows in props["markets"].values() for r in rows
             for q in (r["over"] + r["under"] + [x for a in r.get("alts") or [] for x in (a.get("over") or []) + (a.get("under") or [])])]
    return {"event_id": ev.id, "sample_version": version, "as_of": props["as_of"], "current_quotes": sorted(shown),
            "superseded": [q["quote_id"] for q in props["superseded"]], "players": sorted(set(hp.player_logs) | set(ap.player_logs)), "home": home, "away": away}


def fixture_events(store) -> List[Dict[str, Any]]:
    raw = store.meta_get(META_KEY)
    if not raw:
        return []
    try:
        return list(json.loads(raw))
    except (json.JSONDecodeError, TypeError):
        return []


def merge_into(last: Optional[Dict[str, Any]], store) -> Optional[Dict[str, Any]]:
    """The scan's events plus the loaded fixture events (by id, never duplicated). The scan record itself is not changed."""
    if not last:
        return last
    fx = fixture_events(store)
    if not fx:
        return last
    ids = {e["event"]["id"] for e in last.get("events") or []}
    add = [e for e in fx if e["event"]["id"] not in ids]
    if not add:
        return last
    return {**last, "events": list(last.get("events") or []) + add}
