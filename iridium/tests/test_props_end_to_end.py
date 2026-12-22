"""The end-to-end acceptance check for the props build (section 13 of the build brief). One NFL game goes through the
REAL code paths, with the network replaced by a recorder that serves recorded-shape payloads:

    sweep x 3 -> bind -> store -> freshness -> history -> close -> journal CLV -> settle with stat versions -> grade -> health

and a nine-line scorecard is asserted and printed (run with `-s` to see it). The Odds API answers are the synthetic
sweeps of test_props_pipeline; the stat source is nflverse's real file layout (gzipped CSV) served over the same fake
network, so the licence gate, the HTTP client, the planner, the parser, the crosswalk and the grader all run for real.
"""
import csv
import gzip
import io
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data import players as pl
from iridium.data.http import Http
from iridium.data.nflverse import NFLVerse
from iridium.data.odds_api import OddsAPI
from iridium.data.store import Store
from iridium.engine import feedpresence as fp
from iridium.engine import propboard as pb
from iridium.engine import propcredits as pc
from iridium.engine import propgrade as pg
from iridium.engine import proppipe as pp
from iridium.engine import research
from iridium.engine.settle import settle_all
from iridium.journal import Journal
from iridium.markets import registry as reg
from iridium.models import Event
from iridium.tests import test_matching_determinism as det
from iridium.tests.test_props_pipeline import BASE, COMMENCE, S1, S2, S3, T2, T5, T24

UTC = timezone.utc
FIX = Path(__file__).parent / "fixtures"
GAME = "2026_12_BUF_KC"
ASKED = "player_anytime_td,player_1st_td,player_last_td,player_tds_over,player_pass_yds,player_pass_yds_alternate,player_receptions"
ROSTER = [("00-11", "Marcus Hale", "KC", "QB", "HaleMa00"), ("00-12", "Devon Ruiz", "KC", "RB", "RuizDe00"), ("00-13", "Andrés Peña", "KC", "WR", "PenaAn00"), ("00-14", "Will Smith Jr.", "KC", "TE", "SmitWi01"),
          ("00-21", "Tyrell Boone", "BUF", "QB", "BoonTy00"), ("00-22", "Jamal Okafor", "BUF", "RB", "OkafJa00"), ("00-23", "Will Smith", "BUF", "WR", "SmitWi00")]
T_EVENING = COMMENCE + timedelta(hours=5)
T_EXPIRED = datetime(2026, 11, 23, 16, 0, tzinfo=UTC)
T_CORRECTED = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


def gz(rows):
    cols = sorted({k for r in rows for k in r})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return gzip.compress(buf.getvalue().encode("utf-8"))


def nfl_files(version):
    def stat(pid, name, team, **kw):
        base = {"player_id": pid, "player_display_name": name, "position": "", "position_group": "", "season": "2026", "week": "12", "season_type": "REG", "game_id": GAME, "team": team,
                "opponent_team": "BUF" if team == "KC" else "KC"}
        return {**base, **{k: str(v) for k, v in kw.items()}}
    week = [stat("00-11", "Marcus Hale", "KC", completions=24, attempts=33, passing_yards=262, passing_tds=2), stat("00-21", "Tyrell Boone", "BUF", completions=20, attempts=34, passing_yards=240),
            stat("00-12", "Devon Ruiz", "KC", carries=18, rushing_yards=91, rushing_tds=2), stat("00-22", "Jamal Okafor", "BUF", carries=15, rushing_yards=64, rushing_tds=1),
            stat("00-13", "Andrés Peña", "KC", receptions=6 if version == 1 else 5, receiving_yards=71, targets=9), stat("00-23", "Will Smith", "BUF", receptions=4, receiving_yards=38),
            stat("00-14", "Will Smith Jr.", "KC", receptions=2, receiving_yards=17)]
    tds = [("00-12", 3000), ("00-22", 2100), ("00-12", 400)]                    # Ruiz first, Okafor, Ruiz last
    return {
        "games.csv.gz": gz([{"game_id": GAME, "season": "2026", "game_type": "REG", "week": "12", "gameday": "2026-11-22", "away_team": "BUF", "home_team": "KC", "away_score": "17", "home_score": "28",
                             "spread_line": "3", "total_line": "46.5"}]),
        "stats_player_week_2026.csv.gz": gz(week),
        "play_by_play_2026.csv.gz": gz([{"game_id": GAME, "play_id": str(10 + i), "qtr": "1", "game_seconds_remaining": str(sec), "touchdown": "1", "td_player_id": pid} for i, (pid, sec) in enumerate(tds)]),
        "snap_counts_2026.csv.gz": gz([{"game_id": GAME, "pfr_player_id": pfr, "offense_snaps": "40", "defense_snaps": "0", "st_snaps": "0"} for _g, _n, _t, _p, pfr in ROSTER]),
        "players.csv.gz": gz([{"gsis_id": g, "display_name": n, "latest_team": t, "position": p, "pfr_id": pfr, "last_season": "2026"} for g, n, t, p, pfr in ROSTER]),
    }


class Net:
    """The whole network. Every request that reaches the wire is recorded; nothing leaves the machine."""

    def __init__(self):
        self.hosts, self.sweeps, self.version, self.remaining, self.used, self.billed = [], [], 1, 1000, 0, []

    class Resp:
        def __init__(self, body, status=200, headers=None):
            self.body, self.status, self.headers = body, status, {"Content-Type": "application/json", **(headers or {})}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.body

    def urlopen(self, req, timeout=0, context=None):
        parts = urllib.request.urlparse(req.full_url)
        self.hosts.append(parts.hostname)
        if parts.hostname == "api.the-odds-api.com" and "/events/" in parts.path:
            q = dict(x.split("=", 1) for x in parts.query.split("&"))
            asked, regions = urllib.request.unquote(q["markets"]).split(","), urllib.request.unquote(q["regions"]).split(",")
            payload = self.sweeps.pop(0)
            books = [dict(b, markets=[m for m in b["markets"] if m["key"] in asked]) for b in payload["bookmakers"]]
            cost = len({m["key"] for b in books for m in b["markets"]}) * len(regions)
            self.remaining, self.used = self.remaining - cost, self.used + cost
            self.billed.append(cost)
            return Net.Resp(json.dumps(dict(payload, bookmakers=[b for b in books if b["markets"]])).encode(),
                            headers={"x-requests-remaining": str(self.remaining), "x-requests-used": str(self.used), "x-requests-last": str(cost)})
        if parts.hostname == "github.com" and "/nflverse/" in parts.path:
            body = nfl_files(self.version).get(parts.path.rsplit("/", 1)[1])
            return Net.Resp(body, headers={"Content-Type": "application/gzip"}) if body else Net.Resp(b"", status=404)
        return Net.Resp(b"[]")


@pytest.mark.parametrize("mode", ["commercial"])
def test_props_end_to_end_scorecard(tmp_path, monkeypatch, mode):
    net = Net()
    monkeypatch.setattr(urllib.request, "urlopen", net.urlopen)
    s = Settings(db_path=tmp_path / "e2e.sqlite", odds_api_key="test-key-not-real", license_mode=mode, prop_pricing="display", prop_daily_credits=40, credits_reserve=50,
                 devig_method="multiplicative", sports=["nfl"])
    store = Store(s.db_path)
    ev = Event(BASE["id"], "nfl", "americanfootball_nfl", BASE["home_team"], BASE["away_team"], COMMENCE, "live")
    store.upsert_event(ev)
    store.meta_set("odds_api_remaining", "1000")
    j = Journal(store)
    score = {}

    def nfl(cache):
        return NFLVerse(store=store, http=Http(store, timeout=60, retries=0, settings=s), cache_dir=tmp_path / cache)

    # ---- licensed player IDs, then three budgeted sweeps through the planner, the real HTTP client and the parser
    assert pp.seed_licensed(store, s, "nfl", adapter=nfl("seed")) == len(ROSTER)
    api = OddsAPI(s.odds_api_key, ",".join(pc.regions(s)), ASKED, store=store, http=Http(store, settings=s))
    ingests, estimated, actual = [], 0, 0
    for payload, at in ((S1, T24), (S2, T2), (S3, T5)):
        net.sweeps.append(payload)
        out = pc.sweep(store, s, [ev], api, markets={"nfl": ASKED.split(",")}, now=at, ingest=lambda e, data, captured, sid: ingests.append(pp.ingest(store, s, e, data, captured, sid)))
        assert out["plan"]["allowed"], out["plan"]["reason"]
        estimated, actual = estimated + out["plan"]["estimate"], actual + out["actual"]
    assert len(ingests) == 3 and all(i["dropped"] == {} for i in ingests)

    # (1) binding: every player row of the synthetic set has a player_id; the recorded sets bind at 98% or better; no wrong bind
    rows = [dict(r) for r in store.query("SELECT participant, player_id, entity FROM prop_quotes WHERE event_id=?", (ev.id,))]
    players = [r for r in rows if r["entity"] == "player"]
    assert players and all(r["player_id"] for r in players)
    ids = {r["participant"]: r["player_id"] for r in players}
    assert ids["Will Smith"] == "nfl:00-23" and ids["Will Smith Jr."] == "nfl:00-14" and ids["Andrés Peña"] == "nfl:00-13" and len(set(ids.values())) == len(ids) == 7     # the suffix pair and the accent bind to the right licensed IDs
    assert not any(r["player_id"] for r in rows if r["entity"] != "player")
    rec_total = rec_bound = 0
    rec_store = Store(tmp_path / "recorded.sqlite")
    for sport, league in (("nfl", "americanfootball_nfl"), ("nba", "basketball_nba"), ("nhl", "icehockey_nhl")):
        d = json.loads((FIX / f"recorded_{sport}_event_props.json").read_text(encoding="utf-8"))
        rev = Event(d["id"], sport, league, d["home_team"], d["away_team"], datetime.fromisoformat(d["commence_time"].replace("Z", "+00:00")), "live")
        rec_store.upsert_event(rev)
        pp.ingest(rec_store, s, rev, d, rev.commence - timedelta(hours=15), "rec")
    for r in rec_store.query("SELECT COUNT(DISTINCT participant) AS n, COUNT(DISTINCT CASE WHEN player_id IS NOT NULL THEN participant END) AS b FROM prop_quotes WHERE entity='player'"):
        rec_total, rec_bound = r["n"], r["b"]
    assert rec_total >= 80 and rec_bound / rec_total >= 0.98
    score["1 binding"] = f"synthetic {len(ids)}/{len(ids)} players bound (100%); recorded {rec_bound}/{rec_total} ({100 * rec_bound / rec_total:.0f}%); 0 wrong binds; unmatched queue {len(pl.Crosswalk(rec_store).unmatched())}"

    # (2) every displayed price has two clocks and a freshness status; no stale or expired price is the best price
    board = pb.board(store, s, None, ev.id, now=T5)
    quotes, best = [], []
    for m in board["ou"]:
        for r in m["rows"]:
            quotes += [q for k in r["books"] for q in (k["over"], k["under"]) if q]
            best += [q for q in (r["best_over"], r["best_under"]) if q]
    for m in board["yesno"]:
        for r in m["rows"]:
            quotes += [q for k in r["books"] for q in (k["yes"], k["no"]) if q]
            best += [q for q in (r["best_yes"], r["best_no"]) if q]
    assert len(quotes) >= 40 and all(q["captured_ts"] and "source_ts" in q and q["freshness"]["status"] in ("fresh", "stale", "expired", "unknown", "unverified", "suspended") for q in quotes)
    assert all(q["source_ts"] for q in quotes)                                    # this feed gave a book clock on every market
    assert best and all(q["freshness"]["status"] == "fresh" for q in best)
    late = pb.board(store, s, None, ev.id, now=T5 + timedelta(hours=3))            # three hours on, the same prices are old: none is fresh and none is offered as a best price
    late_q = [q for m in late["ou"] for r in m["rows"] for k in r["books"] for q in (k["over"], k["under"]) if q]
    assert late_q and all(q["freshness"]["status"] == "expired" for q in late_q)
    assert all(r["best_over"] is None and r["best_under"] is None for m in late["ou"] for r in m["rows"]) and all(r["best_yes"] is None and r["best_no"] is None for m in late["yesno"] for r in m["rows"])
    score["2 clocks and freshness"] = f"{len(quotes)} prices, each with a book clock, a capture clock and a status; {len(best)} best prices, all fresh; 3 h later {len(late_q)} prices read expired and 0 are a best price"

    # (3) every Yes/No proposition shows both sides or "not offered"
    yn = [(r, k) for m in board["yesno"] for r in m["rows"] for k in r["books"]]
    assert yn and all(k["yes"] and (k["no"] or (k["no_note"] or "").startswith("No side not offered at ")) for _r, k in yn)
    score["3 both sides"] = f"{len(yn)} Yes/No entries: {sum(1 for _r, k in yn if k['no'])} two-sided, {sum(1 for _r, k in yn if not k['no'])} say the No side is not offered"

    # (4) every venue row has a fee (or "unknown") and a registry rule
    venues = [k for _r, k in yn if k["class"] == "prediction"]
    assert venues and all(isinstance(k["yes"].get("fee_known"), bool) and (k["yes"]["fee"] is not None) == k["yes"]["fee_known"] and reg.by_id(k["rule_id"]) for k in venues)
    assert all(reg.by_id(k["rule_id"]) for _r, k in yn)
    score["4 fee and rule"] = f"{len(venues)} venue rows, each with a fee and a rule ({sorted({k['rule_id'] for k in venues})}); every other entry has a rule id too"

    # history and the close
    hale = ids["Marcus Hale"]
    h = pp.history(store, ev.id, hale, "player_pass_yds")
    assert [(x["point"], x["change"]) for x in h["books"]["draftkings"] if x["outcome"] == "over"] == [(247.5, "open"), (249.5, "line"), (249.5, "price")] and h["latest_ts"] == T5.isoformat()

    # (5) the close and CLV exist for the journal prop bet, or carry a reason code
    bet = j.add({"market": "prop", "side": "Over", "point": 249.5, "odds_decimal": 2.05, "stake": 10, "event_id": ev.id, "prop_player": "Marcus Hale", "prop_stat": "PASS_YDS", "venue": "draftkings", "environment": "live"})
    off = j.add({"market": "prop", "side": "Over", "point": 251.5, "odds_decimal": 2.2, "stake": 10, "event_id": ev.id, "prop_player": "Marcus Hale", "prop_stat": "PASS_YDS", "venue": "draftkings", "environment": "live"})
    jr = {r["id"]: {**r, "placed_at": (ev.commence - timedelta(days=1)).isoformat()} for r in j.entries(limit=10)}      # both bets were made the day before; the close came after
    clv = research.qualified_close(store, jr[bet["id"]], s.close_window_min, s.devig_method)
    miss = research.qualified_close(store, jr[off["id"]], s.close_window_min, s.devig_method)
    fair = sum((1 / o) / (1 / o + 1 / u) for o, u in ((1.80, 2.02), (1.83, 2.00), (1.85, 1.97))) / 3
    assert clv["status"] == "qualified" and clv["clv_raw"] == pytest.approx(fair - 1 / 2.05, abs=1e-9) and clv["close_ts"] == T5.isoformat()
    assert miss["status"] == "unavailable" and miss["reasons"] == ["no_close_at_line"]
    score["5 close and CLV"] = f"bet at the closing line: CLV {100 * clv['clv_raw']:+.2f} pts ({clv['reference_source']}); bet at another line: {miss['reasons'][0]}"

    # (6) settlement with stat versions: every finished proposition has a grade with source, version and rule, or "pending" with a reason
    src = lambda cache: {"nfl": lambda event: pg.nfl_results(event, nfl(cache))}      # noqa: E731
    settle_all(store, s, "live", now=T_EVENING, prop_sources=src("v1a"))
    early = [dict(r) for r in store.query("SELECT venue, grade, note FROM prop_grades WHERE event_id=? AND grade='pending'", (ev.id,))]
    assert len(early) == 3 and all(g["venue"] == "kalshi" and g["note"].startswith("pending: before Kalshi's expiration") for g in early)      # the game is over, the venue has not expired yet
    first = settle_all(store, s, "live", now=T_EXPIRED, prop_sources=src("v1b"))
    net.version = 2                                                                    # the league corrects Peña from 6 receptions to 5
    second = settle_all(store, s, "live", now=T_CORRECTED, prop_sources=src("v2"))
    again = settle_all(store, s, "live", now=T_CORRECTED + timedelta(hours=1), prop_sources=src("v2b"))
    grades = [dict(r) for r in store.query("SELECT * FROM prop_grades WHERE event_id=?", (ev.id,))]
    assert grades and second["prop_results"] == 1 and again["prop_results"] == 0 and again["props_changed"] == 0
    for g in grades:
        assert g["rule_id"] and reg.by_id(g["rule_id"]) and g["note"]
        if g["grade"] == "pending":
            assert g["note"].startswith("pending: ")
        else:
            assert g["grade"] in ("win", "loss", "push", "void", "fair_price") and g["value_version"] and "nflverse v" in g["note"]
    k_td = store.query("SELECT grade, note FROM prop_grades WHERE prop_key=? AND venue='kalshi'", (f"prop|{ev.id}|nfl:00-12|TD|full_game|>=|1",))[0]
    assert k_td["grade"] == "win" and "as of Kalshi's expiration" in k_td["note"]
    pena_book = store.query("SELECT grade, graded_value, value_version FROM prop_grades WHERE prop_key=? AND venue='sportsbook'", (f"prop|{ev.id}|nfl:00-13|REC|full_game|>=|6",))[0]
    assert tuple(pena_book) == ("loss", 5.0, 2)                                        # the book row follows the corrected stat (book rule unverified)
    assert {r["id"]: r for r in j.entries(limit=10)}[bet["id"]]["result"] == "WIN"     # 262 passing yards: the journal bet settles through the same grade
    n_final, n_pending = sum(1 for g in grades if g["grade"] != "pending"), sum(1 for g in grades if g["grade"] == "pending")
    score["6 grading"] = f"{n_final} propositions graded (source nflverse, with version and rule), {n_pending} pending now ({len(early)} Kalshi rows read pending, with the reason, until the venue expires at 10:00 AM ET the next day); a correction made a new stat version and re-running changed nothing"

    # (7) credits: spent inside the budget, and the estimate equals the actual on the replay
    assert estimated == actual == sum(net.billed) == 42 and all(b == 14 for b in net.billed)
    assert pc.spent_today(store, T5) == 28 <= s.prop_daily_credits and pc.spent_today(store, T24) == 14 <= s.prop_daily_credits
    assert all(r["estimated"] == r["actual"] for r in pc.log(store)) and store.meta_get("odds_api_remaining") == str(1000 - 42)
    score["7 credits"] = f"estimated {estimated}, actual {actual} over 3 sweeps; {pc.spent_today(store, T5)} of a {s.prop_daily_credits:g}-credit daily budget on the busiest day"

    # (8) matching is identical on every hash seed
    outs = {det.run(seed) for seed in range(21)}
    assert len(outs) == 1 and json.loads(outs.pop()) == det.EXPECTED
    score["8 hash seeds"] = "the adversarial matching set is identical and correct for PYTHONHASHSEED 0 to 20"

    # (9) commercial mode reached no Kalshi or Polymarket host; demo mode reached no host at all
    assert "api.the-odds-api.com" in net.hosts and "github.com" in net.hosts
    venue_hosts = [h for h in net.hosts if "kalshi" in h or "polymarket" in h]
    assert venue_hosts == [] and all(h in ("api.the-odds-api.com", "github.com") for h in net.hosts)
    assert pp.fetch_kalshi_props(store, s, ev, T5, "x")["ran"] is False and not [h for h in net.hosts if "kalshi" in h]
    before = len(net.hosts)
    from iridium.engine.scan import run_scan
    demo = Settings(db_path=tmp_path / "demo.sqlite", odds_api_key="", sports=["nfl"], prop_daily_credits=300)
    dstore = Store(demo.db_path)
    dres = run_scan(demo, dstore, mode="demo")
    assert pb.board(dstore, demo, None, dres.events[0].event.id)["counts"]["yesno_rows"] > 0 and pp.auto_sweep(dstore, demo)["ran"] is False
    assert len(net.hosts) == before
    score["9 network"] = f"commercial mode: {len(net.hosts)} requests, all to {sorted(set(net.hosts))}, none to Kalshi or Polymarket; demo mode: 0 requests"

    # health sees all of it
    st, presence = pp.staleness(store, now=T5), fp.summary(store, now=T5 + timedelta(minutes=20))
    assert st["n"] > 0 and st["p50_s"] <= st["p90_s"] and presence["leagues"]["nfl"]["events"] == 1 and "draftkings" in presence["leagues"]["nfl"]["books"]
    score["health"] = f"staleness p50 {st['p50_s']} s, p90 {st['p90_s']} s over {st['n']} prices; {len(presence['leagues']['nfl']['books'])} books and {len(presence['leagues']['nfl']['markets'])} markets present"

    print("\nPROPS END-TO-END SCORECARD (synthetic set, " + mode + " mode)")
    for k, v in score.items():
        print(f"  ({k}) {v}")
    assert len(score) == 10
