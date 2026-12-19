"""
Iridium command line.

  python -m iridium scan            run a scan (demo automatically if no API key)
  python -m iridium board           show the latest Bet Board
  python -m iridium signals         ranked Pinnacle signals from the latest scan
  python -m iridium ledger          signal reliability report (the self-audit)
  python -m iridium backtest        replay stored history and grade the signals
  python -m iridium serve --open    start the dashboard and open it in your browser
  python -m iridium settle          grade signals / decisions / journal from final scores
  python -m iridium close-capture   fetch Pinnacle within 60 min of start and close-grade open decisions
  python -m iridium backup          copy the database to data/backups/
  python -m iridium demo-seed       load demo history so the ledger/backtest have data
  python -m iridium stats mlb       print the stat catalog for a sport
  python -m iridium doctor          check configuration and connectivity
  python -m iridium alert-test      send a test push alert
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __product__, __version__
from .config import ALL_SPORTS, Settings, settings as default_settings
from .data.store import Store


BANNER = r"""
        o
       //
      //     {product}  v{version}
     //      find the edge
"""


def banner() -> str:
    return BANNER.format(product=__product__, version=__version__)


def _sports_arg(v: Optional[str], s: Settings) -> List[str]:
    if not v:
        return s.sports
    return [x.strip().lower() for x in v.split(",") if x.strip()]


def _mode_arg(args, s: Settings) -> str:
    if getattr(args, "demo", False):
        return "demo"
    if getattr(args, "live", False):
        if not s.odds_api_key:
            raise SystemExit("No ODDS_API_KEY in .env, so a live scan cannot run. Use --demo to run on synthetic data explicitly.")
        return "live"
    return s.mode()


def cmd_scan(args, s: Settings) -> int:
    from .engine import scan as scan_mod
    from .alerts.push import Notifier
    store = Store(s.db_path)
    mode = _mode_arg(args, s)
    sports_ = _sports_arg(args.sports, s)
    say = (lambda *a, **k: None) if args.json else print
    say(banner())
    say(f"{__product__} scan · mode={mode} · sports={','.join(sports_)}")
    if mode == "demo":
        prov = scan_mod.make_provider("demo", store, s)
        if not store.events(environment="demo"):
            n = prov.seed_history(sports_, per_sport=6)
            from .engine import backtest
            bt = backtest.run(store, s, hours_before=2.0, environment="demo", run_id="demo")
            say(f"  seeded {n} past demo games and graded {bt.graded_close} signals so the ledger has a track record")
        res = scan_mod.run_scan(s, store, sports_, mode, provider=prov)
    else:
        res = scan_mod.run_scan(s, store, sports_, mode)
    store.meta_set("last_scan_json", json.dumps(res.to_dict(), default=str))
    if args.json:
        print(json.dumps(res.to_dict(), indent=2, default=str))
        return 0
    _print_scan(res)
    if args.alert:
        out = Notifier(s, store).alert_board(res.board.eligible, res.board.picks, res.ticket_stakes)
        print("alerts:", out)
    return 0


def _print_scan(res) -> None:
    from .alerts.push import format_pick
    print(f"  {len(res.events)} games · {len(res.signals)} signals · graded {res.graded_close} closes / {res.graded_results} results" + (f" · API credits left {res.credits_remaining}" if res.credits_remaining is not None else ""))
    if res.errors:
        print(f"  {len(res.errors)} warning(s): " + "; ".join(res.errors[:3]))
    b = res.board
    print(f"\nBET BOARD  A:{b.tier_counts.get('A',0)}  B:{b.tier_counts.get('B',0)}  C:{b.tier_counts.get('C',0)}" + (f"   ({b.note})" if b.note else ""))
    for p in b.picks:
        print("  " + format_pick(p, res.ticket_stakes.get(p.selection, 0.0)))
    pins = sorted([x for x in res.signals if x.family == "pinnacle"], key=lambda x: -x.score)[:10]
    print("\nTOP PINNACLE MOVES (movement score, descriptive)")
    for x in pins:
        ev = next((e.event for e in res.events if e.event.id == x.event_id), None)
        lab = ev.label() if ev else x.event_id
        pt = f" {x.point:+g}" if (x.point is not None and x.market == "spreads") else (f" {x.point:g}" if x.point is not None else "")
        print(f"  {x.score:5.1f} {x.tier:8s} {x.sport:6s} {x.market:7s} {x.side}{pt}  [{lab}]  flags={','.join(x.evidence.get('flags', []))}")
    arbs = [x for x in res.signals if x.type == "arbitrage"]
    if arbs:
        print("\nARBITRAGE")
        for x in arbs:
            print("  " + x.explanation[0])


def cmd_board(args, s: Settings) -> int:
    store = Store(s.db_path)
    raw = store.meta_get("last_scan_json")
    if not raw:
        print("No scan yet. Run: python -m iridium scan")
        return 1
    d = json.loads(raw)
    b = d["board"]
    print(f"Bet Board from {d['finished']} ({d['mode']}): A:{b['tier_counts'].get('A',0)} B:{b['tier_counts'].get('B',0)} C:{b['tier_counts'].get('C',0)}")
    for p in b["picks"]:
        v = p.get("best_venue") or {}
        print(f"  [{p['tier']}] {p['event']['sport'].upper():6s} {p['event']['away']} @ {p['event']['home']}: {p['side']} {p['market']} {p['point'] if p['point'] is not None else ''} | {v.get('venue','-')} {v.get('decimal',0):.3f} | fair {100*p['fair_prob']:.1f}% EV {100*p['ev']:+.1f}% | conf {p['confluence']:.0f} move {p['psr']:.0f} | ${p['stake']:.0f}")
        if args.explain:
            for line in p["explanation"]:
                print("      " + line)
    return 0


def cmd_signals(args, s: Settings) -> int:
    store = Store(s.db_path)
    raw = store.meta_get("last_scan_json")
    if not raw:
        print("No scan yet. Run: python -m iridium scan")
        return 1
    d = json.loads(raw)
    rows = d["pinnacle_signals"]
    if args.sport:
        rows = [r for r in rows if r["sport"] == args.sport]
    print(f"Ranked Pinnacle signals ({len(rows)}), latest scan {d['finished']}")
    for r in rows[: args.limit]:
        pt = f" {r['point']:+g}" if (r["point"] is not None and r["market"] == "spreads") else (f" {r['point']:g}" if r["point"] is not None else "")
        print(f"  {r['score']:5.1f} {r['tier']:8s} {r['sport']:6s} {r['market']:7s} {r['side']}{pt}   flags={','.join(r['evidence'].get('flags', []))}  mult={r['evidence'].get('reliability_multiplier')}")
        if args.explain:
            for line in r["explanation"]:
                print("      " + line)
    return 0


def cmd_ledger(args, s: Settings) -> int:
    from .signals.ledger import Ledger
    store = Store(s.db_path)
    env = store.meta_get("last_mode") or s.mode()      # same rule as settle: report the environment that was last scanned
    led = Ledger(store, env)
    o = led.overall()
    print(f"Signal Ledger ({env}): {o['fired']} signals fired, {o['graded_close']} close-graded, {o['results']} result-graded")
    if o["beat_close_rate"] is not None:
        print(f"  beat the close {100*o['beat_close_rate']:.1f}% · avg CLV {100*o['avg_clv_points']:+.2f} pts · win rate {('%.1f%%' % (100*o['win_rate'])) if o['win_rate'] is not None else 'n/a'}")
    for r in led.report(args.sport):
        beat = f"{100*r['beat_rate']:.0f}%" if r["beat_rate"] is not None else "n/a"
        clv = f"{100*r['avg_clv_points']:+.2f}" if r["avg_clv_points"] is not None else "n/a"
        win = f"{100*r['win_rate']:.0f}%" if r["win_rate"] is not None else "n/a"
        print(f"  {r['sport']:6s} {r['family']:11s} {r['type']:22s} fired {r['n_fired']:4d}  beat close {beat:>4}  avg CLV {clv:>6}  win {win:>4}  → x{r['multiplier']:.2f}")
    return 0


def cmd_ledger_export(args, s: Settings) -> int:
    """Opt-in export of the live paper orders for the public Ledger (docs/LEDGER_EXPORT.md). Off until the tester agrees."""
    from .engine import ledger_export as lx
    store = Store(s.db_path)
    if args.consent:
        st = lx.set_consent(store, args.consent == "on")
        if st["consent"]:
            print(lx.CONSENT_TEXT)
            print(f"\nLedger export is ON (install id {st['install_id']}). Run `iridium ledger-export` to write a file now.")
        else:
            print("Ledger export is OFF. Nothing more will be exported; files already sent stay in the aggregate.")
        return 0
    if args.status:
        print(json.dumps(lx.consent_status(store), indent=1))
        return 0
    r = lx.export(store, s)
    if r["status"] == "consent_off":
        print("Ledger export is off, so nothing was written. To share your paper orders: iridium ledger-export --consent on")
        return 2
    to = f" to {s.contact_email}" if s.contact_email else " (Feedback in Settings, or the beta Discord)"
    print(f"wrote {r['rows']} paper orders to {r['path']}\nNothing was uploaded. Send this file{to}.")
    return 0


def cmd_ledger_hash(args, s: Settings) -> int:
    """The daily ledger hash (iridium/engine/ledger_hash.py): checks every line already recorded, adds the day's line. Publishes nothing."""
    from datetime import date
    from .engine import ledger_hash as lh
    env = s.mode()
    day = date.fromisoformat(args.date) if args.date else lh.yesterday()
    if day > lh.yesterday():
        print(f"{day} is not over yet (UTC), so its hash would still change as records open. The last finished day is {lh.yesterday()}.")
        return 2
    r = lh.record(Store(s.db_path), env, args.file or (s.db_path.parent / "ledger-hashes.csv"), day)
    print(f"{r['date']},{env},{lh.SCHEME},{r['rows']},{r['sha256']}")
    if r["mismatches"]:
        print(f"DOES NOT MATCH the recorded hash for: {', '.join(r['mismatches'])}. Opening records were changed, removed or backdated after those lines were written.")
        return 1
    print(f"{r['status']}: {r['checked']} earlier line(s) re-checked and matching. File: {r['path']}")
    print("Nothing was published. To publish, commit that file somewhere public.")
    return 0


def cmd_record_publish(args, s: Settings) -> int:
    """The live record as a CSV and its fingerprint (iridium/engine/audit_ledger.py), written to local files. Publishes nothing."""
    from pathlib import Path
    from .engine import audit_ledger
    from .models import utcnow
    try:
        snap = audit_ledger.snapshot(Store(s.db_path), s.mode(), clv_only=args.clv_only)
    except ValueError as e:
        print(e)
        return 2
    out = Path(args.out) if args.out else s.db_path.parent / "record-publish"
    out.mkdir(parents=True, exist_ok=True)
    (out / "iridium-record.csv").write_bytes(snap["csv"].encode("utf-8"))                 # bytes: the fingerprint is of exactly this file
    meta = {k: snap[k] for k in ("environment", "rows", "clv_only", "sha256", "summary")}
    meta["generated"] = utcnow().isoformat()
    (out / "iridium-record.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    m = snap["summary"]
    if not snap["rows"]:
        print("No call has been made yet, so the record is a header and nothing else.")
    else:
        print(f"{snap['rows']} calls, {m['graded_close']} graded against a qualified close, {m['beat_close']} of those beat it. A small sample is not proof of skill.")
    print(f"sha256 {snap['sha256']}\nFiles: {out}")
    print("Nothing was published. Before you post the file, read your odds feed's terms on reposting its prices; --clv-only leaves them out.")
    return 0


def cmd_props_seed(args, s: Settings) -> int:
    """Fetch the licensed player table (nflverse, for NFL player IDs) now. The app never does this by itself when it starts
    or on a prop click: a person asks here, or switches on the prop sweep, which refreshes it once a day."""
    from .engine import proppipe
    store = Store(s.db_path)
    for sport in s.sports:
        n = proppipe.seed_licensed(store, s, sport, max_age_h=0.0)
        print(f"{sport}: {n} players added or updated" if n else f"{sport}: nothing to fetch (no licensed player table for this league, or the source is not allowed in this mode)")
    return 0


def cmd_import_trades(args, s: Settings) -> int:
    """Read the user's own Kalshi or Polymarket US export into this computer's database. Prints counts and totals, never a trade."""
    from .engine import reportcard, tradehistory
    path = Path(args.file)
    if not path.is_file():
        print(f"No such file: {path}")
        return 2
    trades = tradehistory.parse(path.read_text(encoding="utf-8-sig", errors="replace"), path.name)
    for w in trades["warnings"]:
        print(w)
    if not trades["fills"]:
        return 2
    store = Store(s.db_path)
    n = tradehistory.save(store, trades, path.name)
    print(f"{reportcard.VENUE[trades['venue']]}: {n['new_fills']} new fills, {n['known_fills']} already here.")
    if args.fetch:
        got = tradehistory.fetch_markets(store, s, progress=lambda done, total: print(f"\r{done} of {total} markets", end="", flush=True))
        print(f"\n{got['refused'] or str(got['fetched']) + ' markets read, ' + str(got['failed']) + ' to ask again.'}")
    c = reportcard.card(store, s, args.balance)
    t, cash = c["totals"], c["cash"]
    print(f"{t['known']} of {t['bets']} bets have a known result" + (f", together {t['pnl']:,.2f} dollars." if t["known"] else "."))
    if cash and cash["unsettled"]:
        print(f"Cash record: {cash['unsettled']} Kalshi bets have no result yet, so the balance cannot be worked out.")
    elif cash:
        print(f"Cash record: your trades imply a Kalshi balance of {cash['implied_balance']:,.2f} dollars" + (f"; the gap to yours is {cash['gap']:,.2f}." if cash["gap"] is not None else ". Compare it with your account."))
    return 0


def cmd_names(args, s: Settings) -> int:
    """Team names a stats source spells differently (iridium/data/names.py): list the near misses, settle each by its number.
    Nothing is matched until a person accepts it."""
    from .data import names as nm
    store = Store(s.db_path)
    rows = nm.pending(store)
    picks = [(n, True) for n in args.accept] + [(n, False) for n in args.reject]
    nums = [n for n, _ in picks]
    bad = sorted({n for n in nums if not 1 <= n <= len(rows) or nums.count(n) > 1})
    if bad:
        print(f"Not on the list, or given twice: {', '.join(map(str, bad))}. Run `python -m iridium names` to see the numbers.")
        return 2
    for n, ok in picks:
        r = rows[n - 1]
        nm.review(store, r["source"], r["name"], accept=ok)
        print(f"{'Accepted' if ok else 'Rejected'}: {r['source']} \"{r['name']}\" {'is' if ok else 'is not'} \"{r['suggestion']}\".")
    if not picks:
        for i, r in enumerate(rows, 1):
            print(f"{i}. {r['source']} does not list \"{r['name']}\". Closest: \"{r['suggestion']}\".")
        print("Accept with --accept N, reject with --reject N. Until then these teams show no stats from that source."
              if rows else "No team names are waiting for review.")
    return 0


def cmd_ledger_merge(args, s: Settings) -> int:
    """Merge testers' export files into distinct selections: the table the Ledger page reads."""
    from .engine import ledger_merge as lm
    from .models import parse_iso
    since = parse_iso(args.since) if args.since else None
    try:
        rows = lm.load(args.paths)
        sel, summary = lm.merge(rows, since=since, exclude_installs=[x for x in (args.exclude_installs or "").split(",") if x], both_rules=args.both_rules)
    except ValueError as e:                             # a line or a row the merge cannot use: name it and write nothing
        print(f"Ledger merge stopped. {e}")
        return 2
    paths = lm.write(sel, summary, args.out)
    print(f"{summary['orders']} orders from {summary['installs']} installs -> {summary['distinct_selections']} distinct selections {summary['by_status']}")
    if args.both_rules:
        b = summary["both_rules"]
        for name in ("original", "corrected"):
            r = b[name]
            mean = "no graded selection" if r["mean_clv_points"] is None else f"mean CLV {100 * r['mean_clv_points']:+.2f} points"
            print(f"  {name} rule: {r['graded']} graded, coverage {'unknown' if r['close_coverage'] is None else format(r['close_coverage'], '.0%')}, {mean}")
        print(f"  not comparable under the corrected rule: {b['not_comparable']}")
    for k, v in paths.items():
        print(f"  {k}: {v}")
    return 0


def cmd_backtest(args, s: Settings) -> int:
    from .engine import backtest
    store = Store(s.db_path)
    if s.mode() == "demo" and not store.events(environment="demo"):
        from .engine import scan as scan_mod
        prov = scan_mod.make_provider("demo", store, s)
        n = prov.seed_history(s.sports, per_sport=6)
        print(f"seeded {n} demo games with results")
    r = backtest.run(store, s, hours_before=args.hours, sport=args.sport, run_id=getattr(args, "run", None))
    print(r.describe())
    return 0


def cmd_simulate(args, s: Settings) -> int:
    """Chronological paper-trading replay of the whole price-evidence policy, in its own run id."""
    from .engine import paper, scan as scan_mod
    from .models import utcnow
    store = Store(s.db_path)
    env = "demo" if s.mode() == "demo" else "replay"
    if env == "demo" and not store.events(environment="demo"):
        scan_mod.make_provider("demo", store, s).seed_history(s.sports, per_sport=6)
    run_id = getattr(args, "run", None) or f"sim-{utcnow().strftime('%Y%m%dT%H%M%S')}"
    r = paper.simulate(store, scan_mod.apply_user_settings(s, store), env, run_id, hours_before=args.hours, sport=args.sport)
    print(f"Paper simulation {run_id} ({env}): {r['events']} games, {r['orders']} orders on {r['games']} games, record {r['wins']}-{r['losses']}-{r['pushes']}, "
          f"ROI {('%.1f%%' % (100 * r['roi'])) if r['roi'] is not None else 'n/a'}, max drawdown {r['max_drawdown']:.2f}. Scope: {r['scope']}")
    if r["excluded"]:
        print("  excluded: " + ", ".join(f"{k} {v}" for k, v in r["excluded"].items()))
    return 0


def cmd_serve(args, s: Settings) -> int:
    from .dashboard.server import create_app
    app = create_app(s)
    port = args.port or s.port
    srv = app.serve(s.host, port)
    url = f"http://{s.host}:{port}"
    print(banner())
    print(f"  dashboard: {url}   (Ctrl+C to stop)")
    if args.open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def cmd_orderbook_logger(args, s: Settings) -> int:
    """Log Kalshi order books and public trades for the games Iridium tracks. Public market data only; it places nothing."""
    from .engine import orderbook as ob
    ok, why = ob.allowed(s)
    if not ok:
        print(f"The order-book logger is off: {why}.")
        return 1
    logging.getLogger("iridium.orderbook").setLevel(logging.INFO)
    print(f"Kalshi order-book logger -> {ob.db_path(s)}")
    print(f"  snapshots every {s.kalshi_snap_far_sec:g} s, every {s.kalshi_snap_near_sec:g} s inside {s.kalshi_near_window_hours:g} h of the start; stops at the start. Ctrl+C to stop.")
    try:
        why = ob.Logger(s).run(max_seconds=args.seconds, standby=True)        # if `serve` is already logging, wait for it rather than write twice
    except KeyboardInterrupt:
        why = "stopped"
    st = ob.status(s)
    print(f"{why}: {st['markets_tracked']} matched markets, {st['unmatched']} unmatched games, today {st['snapshots_today']} snapshots, {st['trades_today']} trades, "
          f"{st['gaps_today']} gaps, file {st['db_bytes'] / 1e6:.1f} MB")
    return 0


def cmd_settle(args, s: Settings) -> int:
    from .engine.settle import settle_all
    store = Store(s.db_path)
    env = args.environment or (store.meta_get("last_mode") or s.mode())
    r = settle_all(store, s, env, note="cli")
    print(f"settled ({env}): {r}")
    return 0


def cmd_close_capture(args, s: Settings) -> int:
    from .engine import close_capture as cc
    from .engine.scan import apply_user_settings
    store = Store(s.db_path)
    s = apply_user_settings(s, store)
    # demo only when asked for (--demo or demo mode set explicitly). Without an ODDS_API_KEY the pass still runs on
    # the live record: it fetches nothing but grades started decisions from the quotes already stored.
    env = "demo" if getattr(args, "demo", False) or getattr(s, "demo", False) else "live"
    api = None
    if env == "live" and not s.live_possible:
        print("close-capture: no ODDS_API_KEY, so nothing is fetched" + ("" if args.dry_run else "; started live decisions are graded from stored quotes"))
    elif env == "live" and not args.dry_run:
        from .data.odds_api import OddsAPI
        api = OddsAPI(s.odds_api_key, s.odds_regions, s.odds_markets, store=store)
    kw: Dict[str, Any] = dict(window_min=args.window_min, dry_run=args.dry_run, max_credits=args.max_credits, environment=env)
    if args.every and not args.dry_run:
        try:
            cc.loop(store, s, api, args.every, **kw)
        except KeyboardInterrupt:
            return 0
    r = cc.run_pass(store, s, api, **kw)
    print(json.dumps(r, indent=2, default=str) if args.json else cc.format_pass(r))
    return 0


def cmd_presentation(args, s: Settings) -> int:
    """Seed or reset the deterministic investor demo dataset (demo environment only)."""
    from .engine import presentation
    from .journal import Journal
    store = Store(s.db_path)
    if args.action == "reset":
        print(f"removed: {presentation.reset(store)}")
        return 0
    info = presentation.seed(store, s, Journal(store))
    print(f"presentation seeded at {info['seeded_at']}: {info['features']}")
    return 0


def cmd_backup(args, s: Settings) -> int:
    from datetime import datetime
    from .data.store import backup_file, file_schema_version
    if not s.db_path.exists():
        print(f"no database at {s.db_path}")
        return 1
    dest = getattr(args, "file", None) or args.dest or str(s.db_path.parent / "backups" / f"iridium-{datetime.now().strftime('%Y%m%d-%H%M%S')}.sqlite")
    out = backup_file(s.db_path, dest)            # copies the file as it is: no schema write, no migration
    print(f"backup written: {out} (schema v{file_schema_version(out)})")
    return 0


def cmd_migrate(args, s: Settings) -> int:
    store = Store(s.db_path)
    print(f"schema version {store.schema_version()}; applied: {store.migrate() or 'nothing to do'}")
    return 0


def cmd_demo_seed(args, s: Settings) -> int:
    from .engine import scan as scan_mod
    store = Store(s.db_path)
    prov = scan_mod.make_provider("demo", store, s)
    n = prov.seed_history(s.sports, per_sport=args.per_sport)
    print(f"seeded {n} past demo games (with price histories and results)")
    return 0


def cmd_load_sample(args, s: Settings) -> int:
    """Load a published fixture sample folder (read in place) into this data folder's database. Never live."""
    from . import fixtures
    store = Store(s.db_path)
    try:
        r = fixtures.load_sample(store, args.folder)
    except fixtures.FixtureError as e:
        print(f"load-sample: {e}")
        return 2
    print(f"loaded FIXTURE sample {r['sample_version']} into {s.db_path}")
    print(f"  game {r['event_id']}: {r['away']} @ {r['home']} (environment demo, data label fixture)")
    print(f"  players with logs: {', '.join(r['players'])}")
    print(f"  current quotes: {', '.join(r['current_quotes'])}")
    print(f"  superseded (kept as history, never shown as a book's price): {', '.join(r['superseded']) or 'none'}")
    print(f"  prices are aged at the sample's as_of {r['as_of']}")
    return 0


def cmd_stats(args, s: Settings) -> int:
    from .stats import catalog
    if args.sport:
        print(catalog.markdown_table(args.sport))
    else:
        cov = catalog.coverage_summary()
        print(f"{__product__} tracks {cov['_total']} stats across {len(ALL_SPORTS)} sports:")
        for k in ALL_SPORTS:
            c = cov[k]
            print(f"  {c['name']:20s} {c['total']:4d} stats  live sources: {', '.join(c['live_sources'])}  (external/premium feeds would add {c['external_needed']})")
    return 0


def cmd_doctor(args, s: Settings) -> int:
    if not getattr(args, "no_banner", False):        # install.py prints its own banner first
        print(banner())
    print("  doctor")
    print(f"  mode: {s.mode()}  (ODDS_API_KEY {'set' if s.odds_api_key else 'missing'})")
    print(f"  sports: {', '.join(s.sports)}  venues: {', '.join(s.venues)}")
    print(f"  bankroll ${s.bankroll:,.0f} · kelly {s.kelly_fraction} · max stake {100*s.max_stake_pct:.0f}% · devig {s.devig_method}")
    print(f"  db: {s.db_path}")
    store = Store(s.db_path)
    print(f"  db rows: {store.stats()}")
    from .alerts.push import Notifier
    print(f"  alert channels: {Notifier(s).channels() or 'none configured'}")
    if s.odds_api_key:
        try:
            from .data.odds_api import OddsAPI
            api = OddsAPI(s.odds_api_key, s.odds_regions, s.odds_markets, store=store)
            sp = api.sports()
            print(f"  The Odds API: OK ({len(sp)} sports in season, credits remaining {api.remaining})")
        except Exception as e:
            print(f"  The Odds API: FAILED: {e}")
    from .data.http import Http
    from .data import sources
    print(f"  licence mode: {sources.license_mode(s)}  (sources in use: {', '.join(r['name'] for r in sources.table(s) if r['active'] and r['hosts'])})")
    for name, url in (("ESPN", "https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard"), ("MLB Stats API", "https://statsapi.mlb.com/api/v1/teams?sportId=1")):
        if not sources.allowed("espn" if name == "ESPN" else "mlb_statsapi", s):
            print(f"  {name}: not used in this build (see docs/DATA_LICENSES.md)")
            continue
        try:
            st, _h, _b = Http(timeout=8, retries=0).request(url)
            print(f"  {name}: {'OK' if st < 400 else 'HTTP %s' % st}")
        except Exception as e:
            print(f"  {name}: unreachable ({e.__class__.__name__})")
    print(f"  schema version: {store.schema_version()}")
    return 0


def cmd_alert_test(args, s: Settings) -> int:
    from .alerts.push import Notifier
    n = Notifier(s)
    print(n.send(f"{__product__} test", "If you can read this, push alerts work."))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="iridium", description=f"{__product__}: multi-sport betting intelligence")
    p.add_argument("--version", action="version", version=f"{__product__} {__version__}")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    sc = sub.add_parser("scan", help="run a scan")
    sc.add_argument("--sports", help="comma list, e.g. mlb,nfl")
    sc.add_argument("--demo", action="store_true")
    sc.add_argument("--live", action="store_true")
    sc.add_argument("--alert", action="store_true", help="send push alerts for new picks")
    sc.add_argument("--json", action="store_true")
    sc.set_defaults(fn=cmd_scan)
    b = sub.add_parser("board", help="show the latest Bet Board")
    b.add_argument("--explain", action="store_true")
    b.set_defaults(fn=cmd_board)
    sg = sub.add_parser("signals", help="ranked Pinnacle signals")
    sg.add_argument("--sport")
    sg.add_argument("--limit", type=int, default=30)
    sg.add_argument("--explain", action="store_true")
    sg.set_defaults(fn=cmd_signals)
    lg = sub.add_parser("ledger", help="signal reliability report")
    lg.add_argument("--sport")
    lg.set_defaults(fn=cmd_ledger)
    lx = sub.add_parser("ledger-export", help="opt-in: write your live paper orders to a file for the public Ledger (off by default)")
    lx.add_argument("--consent", choices=["on", "off"], help="turn the export on or off (shows what is shared)")
    lx.add_argument("--status", action="store_true", help="show consent, install id and the last export")
    lx.set_defaults(fn=cmd_ledger_export)
    lh_ = sub.add_parser("ledger-hash", help="fingerprint every record opened up to the end of a day and re-check earlier fingerprints (writes a local file, publishes nothing)")
    lh_.add_argument("--date", help="UTC day, YYYY-MM-DD (default: yesterday, the last finished day)")
    lh_.add_argument("--file", help="where the lines are kept (default: ledger-hashes.csv in the data folder)")
    lh_.set_defaults(fn=cmd_ledger_hash)
    rp = sub.add_parser("record-publish", help="write the live record as a CSV with its SHA-256 to local files (publishes nothing; demo data is refused)")
    rp.add_argument("--out", help="folder for the two files (default: record-publish in the data folder)")
    rp.add_argument("--clv-only", action="store_true", help="leave the odds feed's prices out: times, game, side, CLV and result only")
    rp.set_defaults(fn=cmd_record_publish)
    sub.add_parser("props-seed", help="fetch the licensed player table for props now (the app never fetches it by itself)").set_defaults(fn=cmd_props_seed)
    it = sub.add_parser("import-trades", help="read your own Kalshi or Polymarket US trade export into the report card (stays on this computer)")
    it.add_argument("file", help="the CSV (or Kalshi fills JSON) you exported")
    it.add_argument("--fetch", action="store_true", help="also ask the venues for results, start times and closing prices (personal mode only)")
    it.add_argument("--balance", type=float, help="your Kalshi balance now, to check the total against")
    it.set_defaults(fn=cmd_import_trades)
    nmp = sub.add_parser("names", help="team names a stats source spells differently: list the near misses, accept or reject each one")
    nmp.add_argument("--accept", type=int, nargs="*", default=[], metavar="N", help="the suggestion is the same team")
    nmp.add_argument("--reject", type=int, nargs="*", default=[], metavar="N", help="it is not; do not suggest it again")
    nmp.set_defaults(fn=cmd_names)
    lmg = sub.add_parser("ledger-merge", help="merge testers' export files into distinct selections for the Ledger page")
    lmg.add_argument("paths", nargs="+", help="export .jsonl files or folders of them")
    lmg.add_argument("--out", required=True, help="folder for ledger_selections.csv/.json and the summary")
    lmg.add_argument("--since", help="ISO time the pre-registration was published; earlier orders are excluded")
    lmg.add_argument("--exclude-installs", help="comma list of install ids (author and company installs)")
    lmg.add_argument("--both-rules", action="store_true", help="also report each selection under the corrected settlement rule of addendum 2")
    lmg.set_defaults(fn=cmd_ledger_merge)
    bt = sub.add_parser("backtest", help="replay history and grade Pinnacle signals (its own run id; never touches live evidence)")
    bt.add_argument("--hours", type=float, default=3.0, help="evaluate signals as of N hours before start")
    bt.add_argument("--sport")
    bt.add_argument("--run", help="name for this replay run (default: a timestamp)")
    bt.set_defaults(fn=cmd_backtest)
    sm = sub.add_parser("simulate", help="chronological paper-trading replay of the whole policy (its own run id)")
    sm.add_argument("--hours", type=float, default=3.0, help="decide as of N hours before start")
    sm.add_argument("--sport")
    sm.add_argument("--run", help="name for this simulation run (default: a timestamp)")
    sm.set_defaults(fn=cmd_simulate)
    sv = sub.add_parser("serve", help="run the dashboard")
    sv.add_argument("--open", action="store_true")
    sv.add_argument("--port", type=int)
    sv.set_defaults(fn=cmd_serve)
    ds = sub.add_parser("demo-seed", help="seed demo history")
    ds.add_argument("--per-sport", type=int, default=6)
    ds.set_defaults(fn=cmd_demo_seed)
    ls = sub.add_parser("load-sample", help="load a published fixture sample folder (e.g. pilot/data/v1); fixture data, never live")
    ls.add_argument("folder")
    ls.set_defaults(fn=cmd_load_sample)
    st = sub.add_parser("stats", help="stat catalog")
    st.add_argument("sport", nargs="?")
    st.set_defaults(fn=cmd_stats)
    dr = sub.add_parser("doctor", help="check setup")
    dr.add_argument("--no-banner", action="store_true", help=argparse.SUPPRESS)
    dr.set_defaults(fn=cmd_doctor)
    at = sub.add_parser("alert-test", help="send a test alert")
    at.set_defaults(fn=cmd_alert_test)
    se = sub.add_parser("settle", help="run the settlement job (grade signals, decisions and journal entries)")
    se.add_argument("--environment", help="live | demo | replay (default: the last scan's)")
    se.set_defaults(fn=cmd_settle)
    cp = sub.add_parser("close-capture", help="fetch Pinnacle for games with open decisions starting soon and close-grade them (live only)")
    cp.add_argument("--window-min", type=float, default=60.0, help="fetch games starting within this many minutes (default 60); a close qualifies only within the pre-registered 60")
    cp.add_argument("--every", type=float, help="repeat every MIN minutes until stopped (Ctrl+C)")
    cp.add_argument("--dry-run", action="store_true", help="print what would be fetched and the credit estimate; fetch and write nothing")
    cp.add_argument("--max-credits", type=int, help="refuse any fetch that would take this pass past N credits")
    cp.add_argument("--demo", action="store_true", help="demo environment: never fetches")
    cp.add_argument("--json", action="store_true")
    cp.set_defaults(fn=cmd_close_capture)
    bk = sub.add_parser("backup", help="write a consistent copy of the database")
    bk.add_argument("file", nargs="?", help="where to write the copy (default: data/backups/iridium-<timestamp>.sqlite)")
    bk.add_argument("--dest", help="same as FILE")
    bk.set_defaults(fn=cmd_backup)
    pr = sub.add_parser("presentation", help="seed or reset the deterministic investor demo dataset (demo environment only)")
    pr.add_argument("action", choices=["seed", "reset"])
    pr.set_defaults(fn=cmd_presentation)
    obl = sub.add_parser("orderbook-logger", help="log Kalshi order books and public trades for tracked games to data/orderbook.db (public data, no account)")
    obl.add_argument("--seconds", type=float, help="stop after this many seconds (default: run until stopped)")
    obl.set_defaults(fn=cmd_orderbook_logger)
    mg = sub.add_parser("migrate", help="apply schema migrations (also runs automatically)")
    mg.set_defaults(fn=cmd_migrate)
    return p


def _utf8_when_piped() -> None:
    """A pipe gets the locale codec (cp1252 on Windows), so '·' arrives as junk; readers expect UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty() and hasattr(stream, "reconfigure"):
                getattr(stream, "reconfigure")(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_when_piped()
    p = build_parser()
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if not args.cmd:
        p.print_help()
        return 0
    return args.fn(args, default_settings)


if __name__ == "__main__":
    sys.exit(main())
