"""Dev-only: record raw Odds API player-prop payloads as test fixtures. Never shipped (tests/ is not in the release zip).

    python iridium/tests/fixtures/record_fixtures.py          prints the plan and the credit estimate; no network call
    python iridium/tests/fixtures/record_fixtures.py --yes    records (spends about the estimate)

Each response is saved unmodified as recorded_<name>.json with a sidecar recorded_<name>.meta.json holding the request
(never the key), the x-requests-* headers and captured_ts. The key is read from the environment / .env only and is
never written or printed. Only api.the-odds-api.com is called; no venue and no stats host.
"""
import json
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from iridium.config import settings                      # noqa: E402
from iridium.data.http import Http                       # noqa: E402
from iridium.data.odds_api import BASE                   # noqa: E402
from iridium.engine.diagnostics import redact            # noqa: E402
from iridium.models import parse_iso, utcnow             # noqa: E402

OUT = Path(__file__).parent
REGIONS = "us,us_ex"
PLAN = [   # (name, league key, markets)
    ("nfl_event_props", "americanfootball_nfl", "player_anytime_td,player_1st_td,player_last_td,player_tds_over,player_pass_yds,player_pass_yds_alternate,player_receptions"),
    ("nba_event_props", "basketball_nba", "player_points,player_points_alternate,player_points_rebounds_assists,player_double_double,player_first_basket"),
    ("nhl_event_props", "icehockey_nhl", "player_goal_scorer_anytime,player_points,player_shots_on_goal"),
]
MARKETS_ENDPOINT_COST = 1      # /events/{id}/markets, per the provider's guide (read 2026-11-20); the header delta is recorded
BUDGET = 40                    # hard stop: never spend more than this in one run


def estimate() -> int:
    return sum(len(m.split(",")) * len(REGIONS.split(",")) for _n, _l, m in PLAN) + MARKETS_ENDPOINT_COST


def known_event_ids() -> set:
    """Event ids already in the local store (read-only), so a recorded game is one whose player logs are cached."""
    try:
        con = sqlite3.connect(f"file:{settings.db_path.as_posix()}?mode=ro", uri=True)
        try:
            return {r[0] for r in con.execute("SELECT id FROM events WHERE environment='live'")}
        finally:
            con.close()
    except sqlite3.Error:
        return set()


def save(name: str, data, path: str, params: dict, headers: dict, key: str) -> None:
    text = json.dumps(data, indent=1, ensure_ascii=False)
    meta = {"synthetic": False, "captured_ts": utcnow().isoformat(), "request": {"method": "GET", "path": path, "params": params},
            "headers": {k: v for k, v in headers.items() if k.startswith("x-requests-")}}
    meta_text = json.dumps(meta, indent=1)
    if key in text or key in meta_text:
        raise SystemExit("refusing to write: the API key appears in the payload")
    (OUT / f"recorded_{name}.json").write_text(text + "\n", encoding="utf-8")
    (OUT / f"recorded_{name}.meta.json").write_text(meta_text + "\n", encoding="utf-8")
    print(f"  saved recorded_{name}.json  (x-requests-last={meta['headers'].get('x-requests-last')}, remaining={meta['headers'].get('x-requests-remaining')})")


def main() -> None:
    print(f"Plan: {len(PLAN)} event-odds calls, regions {REGIONS}, plus the event-markets endpoint for the NFL event.")
    for name, league, markets in PLAN:
        print(f"  {name}: {len(markets.split(','))} markets x {len(REGIONS.split(','))} regions = {len(markets.split(',')) * len(REGIONS.split(','))} credits")
    print(f"Estimate: about {estimate()} credits (hard stop at {BUDGET}).")
    if "--yes" not in sys.argv:
        print("Nothing was fetched. Re-run with --yes to record.")
        return
    key = settings.odds_api_key
    if not key:
        raise SystemExit("ODDS_API_KEY is not set")
    http, spent, known = Http(retries=0), 0, known_event_ids()
    try:
        for name, league, markets in PLAN:
            events = http.get_json(f"{BASE}/sports/{league}/events", {"apiKey": key, "dateFormat": "iso"}) or []      # free call
            soon = sorted((e for e in events if parse_iso(e["commence_time"]) > utcnow() + timedelta(minutes=30)), key=lambda e: (e["id"] not in known, e["commence_time"]))
            if not soon:
                print(f"  {name}: no upcoming event; skipped")
                continue
            ev = soon[0]
            params = {"regions": REGIONS, "markets": markets, "oddsFormat": "decimal", "dateFormat": "iso"}
            path = f"/v4/sports/{league}/events/{ev['id']}/odds"
            if spent + len(markets.split(",")) * len(REGIONS.split(",")) > BUDGET:
                raise SystemExit(f"budget of {BUDGET} credits would be crossed; stopped at {spent}")
            data = http.get_json(f"{BASE}/sports/{league}/events/{ev['id']}/odds", {"apiKey": key, **params})
            spent += int(float(http.last_headers.get("x-requests-last") or len(markets.split(",")) * len(REGIONS.split(","))))
            save(name, data, path, params, http.last_headers, key)
            if name == "nfl_event_props":
                try:
                    mdata = http.get_json(f"{BASE}/sports/{league}/events/{ev['id']}/markets", {"apiKey": key, "regions": REGIONS, "dateFormat": "iso"})
                    spent += int(float(http.last_headers.get("x-requests-last") or MARKETS_ENDPOINT_COST))
                    save("nfl_event_markets", mdata, f"/v4/sports/{league}/events/{ev['id']}/markets", {"regions": REGIONS, "dateFormat": "iso"}, http.last_headers, key)
                except Exception as e:      # noqa: BLE001  the endpoint is optional: absent is an answer
                    print("  event-markets endpoint not recorded:", redact(str(e)))
    except SystemExit:
        raise
    except Exception as e:                  # noqa: BLE001  never print a URL that carries the key
        raise SystemExit("failed: " + redact(str(e)))
    print(f"Credits spent this run (from x-requests-last): {spent}; estimate was {estimate()}.")


if __name__ == "__main__":
    main()
