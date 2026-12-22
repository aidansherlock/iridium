"""Measurement behind docs/audit/SETTLEMENT-BASIS-2026-12.md. Read-only: the database is opened with mode=ro.

    python docs/audit/settlement_basis_measure.py <database.sqlite> [export.jsonl ...]

For every live game it takes the latest snapshot in which Pinnacle prices both sides of a line, removes the vig from
Pinnacle (power method) and asks, for every other book with both sides at the SAME line:
  gap  = the book's own no-vig probability of the canonical side (Over / home) minus Pinnacle's, in probability points;
  edge = the book's price times Pinnacle's no-vig probability, minus 1, on each side (what the scan reads as EV).
A book that settles on another rule shows a gap of the same sign in game after game."""
import json
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from iridium.core.devig import power                    # noqa: E402
from iridium.markets import venue_group                 # noqa: E402

DRAW = {"draw", "tie", "x"}


def lines(db):
    """{(sport, event, market, line): {book: {outcome: decimal}}} at each game's latest snapshot that has Pinnacle on the line."""
    out = {}
    events = db.execute("SELECT id, sport, home FROM events WHERE environment='live'").fetchall()
    for eid, sport, home in events:
        for market in ("h2h", "spreads", "totals"):
            rows = db.execute("SELECT ts, book, outcome, decimal, point FROM quotes WHERE event_id=? AND market=? AND status='open' ORDER BY ts", (eid, market)).fetchall()
            by_ts = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
            for ts, book, outcome, dec, point in rows:
                line = None if market == "h2h" else (point if (market == "totals" or outcome == home) else -point)
                by_ts[ts][line][book][outcome] = dec
            for ts in sorted(by_ts, reverse=True):
                hit = [(line, books) for line, books in by_ts[ts].items() if len(books.get("pinnacle", {})) == 2]
                if hit:
                    line, books = hit[0]
                    out[(sport, eid, market, line)] = (home, dict(books))
                    break
    return out


def measure(db):
    per_book = defaultdict(list)          # (sport, market, book) -> [gap]
    edges = defaultdict(list)             # (sport, market, group) -> [best-side edge per book per game]
    trip = defaultdict(list)              # (sport, market) -> [(event, group, side, [edges of that group's books on that side])]
    for (sport, eid, market, line), (home, books) in lines(db).items():
        pin = books["pinnacle"]
        names = sorted(pin, key=lambda n: (n != "Over", n != home))          # canonical side first
        fair = dict(zip(names, power([1.0 / pin[n] for n in names])))
        side_edges = defaultdict(lambda: defaultdict(list))
        for book, q in books.items():
            if book == "pinnacle" or set(q) != set(names) or any(str(n).lower() in DRAW for n in q):
                continue
            own = power([1.0 / q[n] for n in names])[0]
            per_book[(sport, market, book)].append(own - fair[names[0]])
            g = venue_group(book)
            edges[(sport, market, g)].append(max(q[n] * fair[n] - 1.0 for n in names))
            for n in names:
                side_edges[g][n].append(q[n] * fair[n] - 1.0)
        for g, sides in side_edges.items():
            for n, xs in sides.items():
                trip[(sport, market)].append((eid, g, n, sorted(xs, reverse=True)))
    return per_book, edges, trip


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main(argv):
    db = sqlite3.connect(f"file:{Path(argv[1]).as_posix()}?mode=ro", uri=True)
    print("## Sealed rows by venue group\n")
    print("| table | sport | market | venue group | venue | rows | with stake |\n|---|---|---|---|---|---|---|")
    for table, where in (("paper_orders", "1=1"), ("decisions", "eligibility='eligible'")):
        agg = defaultdict(lambda: [0, 0])
        for sport, market, venue, stake in db.execute(f"SELECT sport, market, venue, stake FROM {table} WHERE environment='live' AND {where}"):
            a = agg[(sport, market, venue_group(venue or ""), venue)]
            a[0] += 1
            a[1] += 1 if (stake or 0) > 0 else 0
        for (sport, market, g, venue), (n, ns) in sorted(agg.items()):
            print(f"| {table} | {sport} | {market} | {g} | {venue} | {n} | {ns} |")
    for f in argv[2:]:
        agg = defaultdict(int)
        latest = {}
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                latest[(r["install_id"], r["order_id"])] = r
        for r in latest.values():
            agg[(r["sport"], r["market"], venue_group(r.get("venue") or ""), r.get("venue"))] += 1
        print(f"\nExport `{Path(f).name}`: " + "; ".join(f"{k[0]} {k[1]} at {k[3]} ({k[2]}): {n}" for k, n in sorted(agg.items())))

    per_book, edges, trip = measure(db)
    print("\n## Gap to Pinnacle by book (no-vig probability of Over / home, book minus Pinnacle, probability points)\n")
    print("| sport | market | book | group | games | mean gap | median | same sign | flag |\n|---|---|---|---|---|---|---|---|---|")
    for (sport, market, book), xs in sorted(per_book.items(), key=lambda kv: (kv[0][0], kv[0][1], st.mean(kv[1]))):
        mean = st.mean(xs)
        same = sum(1 for x in xs if (x > 0) == (mean > 0)) / len(xs)
        flag = "APART" if len(xs) >= 5 and abs(mean) >= 0.02 and same >= 0.8 else ""
        print(f"| {sport} | {market} | {book} | {venue_group(book)} | {len(xs)} | {100*mean:+.2f} | {100*st.median(xs):+.2f} | {100*same:.0f}% | {flag} |")

    print("\n## Best-side edge against Pinnacle's no-vig price, per book per game, by venue group\n")
    print("| sport | market | group | prices | median | 90th pct | 99th pct | max | share above 3% | share above 5% |\n|---|---|---|---|---|---|---|---|---|---|")
    for (sport, market, g), xs in sorted(edges.items()):
        print(f"| {sport} | {market} | {g} | {len(xs)} | {100*st.median(xs):+.1f}% | {100*pct(xs, .9):+.1f}% | {100*pct(xs, .99):+.1f}% | {100*max(xs):+.1f}% | "
              f"{100*sum(x > .03 for x in xs)/len(xs):.1f}% | {100*sum(x > .05 for x in xs)/len(xs):.1f}% |")

    print("\n## Tripwire: game-sides where three or more books of one group all sit above the gap\n")
    print("| sport | market | group | game-sides with 3+ books | fires at 2% | at 3% | at 4% | at 5% | at 6% |\n|---|---|---|---|---|---|---|---|---|")
    agg = defaultdict(list)
    for (sport, market), rows in trip.items():
        for _eid, g, _n, xs in rows:
            if len(xs) >= 3:
                agg[(sport, market, g)].append(xs[2])           # the third-best edge: the gap all three clear
    for (sport, market, g), thirds in sorted(agg.items()):
        print(f"| {sport} | {market} | {g} | {len(thirds)} | " + " | ".join(str(sum(t > x for t in thirds)) for x in (.02, .03, .04, .05, .06)) + " |")


if __name__ == "__main__":
    main(sys.argv)
