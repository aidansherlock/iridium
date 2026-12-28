"""Re-record the web demo's answers from a local Iridium server running the seeded demo dataset.

    python -I -B record_demo.py http://127.0.0.1:PORT path/to/site

Reads only loopback. Writes site/demo/data/core.json, the numbered body files, record.csv, and the CLOCK line in
site/demo/demo.js. The server must already hold the presentation dataset (python -m iridium presentation).
"""
import json, re, sys, time, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import quote

BASE, SITE = sys.argv[1].rstrip("/"), Path(sys.argv[2])
assert re.match(r"http://127\.0\.0\.1:\d+$", BASE), "loopback only"
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never through a proxy
DATA = SITE / "demo" / "data"
SPORTS = ["mlb", "nba", "ncaab", "ncaaf", "nfl", "nhl", "soccer", "tennis"]
seg = lambda s: quote(s, safe="!'()*~-_.")                               # what encodeURIComponent leaves alone
qs = lambda **kw: "&".join(f"{k}={quote(str(v), safe='')}" for k, v in kw.items())

rec, missed = {}, []


TOKEN = ""                                                               # the per-process token the desk's own page carries


def call(method, path):
    req = urllib.request.Request(BASE + path, method=method, data=b"" if method == "POST" else None, headers={"X-Iridium-Token": TOKEN} if method == "POST" else {})
    try:
        with OPEN.open(req, timeout=300) as r:
            return r.status, r.headers.get("Content-Type", "application/json").split(";")[0], r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, "application/json", e.read().decode("utf-8", "replace")


def get(path, ok=(200,)):
    key = "GET " + path
    if key in rec:
        return rec[key]["b"]
    s, t, b = call("GET", path)
    if s not in ok:
        missed.append(f"{s} {path}")
        return None
    rec[key] = {"s": s, "t": t, "b": b}
    return b


def scrub(path, body):
    if path == "/api/status":
        d = json.loads(body); d["app_dir"] = ""; return json.dumps(d)
    if path == "/api/diagnostics":
        d = json.loads(body); d["python"] = ""; d["platform"] = "web demo"; return json.dumps(d)
    if path == "/api/feedback":                                          # carries the same machine details inside
        d = json.loads(body); d["diagnostics"]["python"] = ""; d["diagnostics"]["platform"] = "web demo"; return json.dumps(d)
    return body


TOKEN = re.search(r'name="iridium-token" content="([^"]+)"', call("GET", "/desk")[2] + call("GET", "/")[2]).group(1)
call("POST", "/api/autopsy/demo")                                        # the sample fill report, as the Autopsy page's own button does
s, _, scan = call("POST", "/api/scan?mode=demo")
assert s == 200, scan[:300]
clock = int(time.time() * 1000)

for p in ["/api/home?environment=", "/api/status", "/api/doctor", "/api/arbs", "/api/pinnacle", "/api/events", "/api/board", "/api/books", "/api/logos",
          "/api/home?environment=demo", "/api/scan/estimate", "/api/scan/estimate?sports=nfl%2Cnba%2Cnhl", "/api/cost?sports=nfl%2Cnba%2Cnhl", "/api/cost?sports=",
          "/api/maker-guards", "/api/ledger?environment=demo", "/api/prop-credits", "/api/health", "/api/feedback", "/api/diagnostics", "/api/licence", "/api/away",
          "/api/public-record", "/api/autopsy", "/api/watches", "/api/guard", "/api/guard?full=1", "/api/trades/card", "/api/trades/card?demo=1", "/api/trades/fetch"]:
    get(p)
for b in json.loads(get("/api/autopsy") or "{}").get("batches", []):
    get(f"/api/autopsy?batch_id={b.get('id', b.get('batch_id'))}")
# answers that depend on what was asked are never served from another request's recording (EXACT in demo.js), so each form the
# pages ask for is recorded: the Track Record's sport tabs, and the sample Report card read one venue at a time
for env in ("", "demo"):
    for sport in ("", "&sport=nba", "&sport=nfl"):
        get(f"/api/public-record?environment={env}{sport}")
for v in json.loads(get("/api/trades/card?demo=1") or "{}").get("totals", {}).get("venues", []):
    get(f"/api/trades/card?demo=1&venue={v['key']}")
for name in ["performance", "calibration", "execution", "portfolio"]:
    for q in ["", "?environment=demo"] + [f"?environment=demo&sport={x}" for x in SPORTS]:
        get(f"/api/{name}{q}")

board = json.loads(get("/api/board"))
for sc in board.get("available_scopes") or []:
    get(f"/api/board?scope={sc if isinstance(sc, str) else sc.get('key', sc.get('id'))}")
picks = [p["selection_key"] for p in board["picks"]]
for k in picks:
    for name in ["whatif", "depth", "snapshot", "ticket"]:
        get(f"/api/{name}?{qs(selection_key=k)}")
    if board.get("scope"):
        get(f"/api/ticket?{qs(selection_key=k, scope=board['scope'])}")

# the journal's cohorts: every month the calendar can reach, both bases, and the week / month / year ranges the page asks for.
# The week range starts six days before the viewer's local day, so the day either side is recorded too.
day = time.gmtime(clock / 1000)
week = [time.strftime("%Y-%m-%d", time.gmtime(clock / 1000 - 86400 * n)) for n in (5, 6, 7)]
import calendar
for off in range(-4, 2):
    y, m = divmod(day.tm_year * 12 + day.tm_mon - 1 + off, 12); m += 1
    for basis in ["placed", "settled"]:
        base = f"/api/journal?year={y}&month={m}&basis={basis}&environment=demo"
        get(base)
        get(f"{base}&since={y}-{m:02d}-01&until={y}-{m:02d}-{calendar.monthrange(y, m)[1]}")
        get(f"{base}&since={y}-01-01&until={y}-12-31")
        for w in (week if off == 0 else week[1:2]):
            get(f"{base}&since={w}")
jr = json.loads(get(f"/api/journal?year={day.tm_year}&month={day.tm_mon}&basis=placed&environment=demo"))
for e in jr.get("entries", []):
    get(f"/api/journal/{e['id']}/context")

big = set()
for ev in (x["event"] for x in json.loads(get("/api/events"))):
    eid, sport = ev["id"], ev["sport"]
    for one in (f"/api/event/{seg(eid)}", f"/api/propboard/{seg(eid)}"):
        get(one); big.add("GET " + one)
    for team in (ev["home"], ev["away"]):
        tp = f"/api/team/{seg(sport)}/{seg(team)}?event={quote(eid, safe='')}"
        tb = get(tp); big.add("GET " + tp)
        for pl in (json.loads(tb).get("players") or []) if tb else []:
            name = pl.get("name") if isinstance(pl, dict) else pl
            pp = f"/api/player/{seg(sport)}/{seg(team)}/{seg(name)}?event={quote(eid, safe='')}&window=l10"
            get(pp); big.add("GET " + pp)

# every selection any recorded screen can open gets its price history and its watches
keys = set(picks)
for v in list(rec.values()):
    keys.update(json.loads('"' + m + '"') for m in re.findall(r'"selection_key": "((?:[^"\\]|\\.)*)"', v["b"]))
for k in sorted(keys):
    get(f"/api/history?{qs(selection_key=k, environment='demo')}")
    get(f"/api/watches?{qs(selection_key=k, environment='demo')}")
    # the contract panel: its answer for the default venue and for each venue on its ladder, and the price path under its chart
    pb = get(f"/api/panel?{qs(selection_key=k)}", ok=(200, 404)); big.add(f"GET /api/panel?{qs(selection_key=k)}")
    # a settled game has no panel: the desk's own "not found" is recorded, so the demo never answers with another contract's panel
    for row in (json.loads(pb).get("ladder") or []) if pb else []:
        one = f"/api/panel?{qs(selection_key=k, venue=row['venue'])}"
        get(one); big.add("GET " + one)
    eid, market, side = k.split("|")[:3]
    one = f"/api/pricepath/{seg(eid)}?{qs(market=market, side=side)}"
    get(one); big.add("GET " + one)
for ev in (x["event"] for x in json.loads(get("/api/events"))):
    get(f"/api/middles?{qs(event_id=ev['id'])}")
for env in ("", "demo"):
    get(f"/api/research-results?environment={env}")

for f in DATA.glob("*.json"):
    f.unlink()
out, n = {}, 0
for key, v in rec.items():
    body = scrub(key[4:].split("?")[0], v["b"])
    if key in big:
        n += 1
        (DATA / f"{n}.json").write_text(body, encoding="utf-8", newline="")
        out[key] = {"s": v["s"], "t": v["t"], "f": f"data/{n}.json"}
    else:
        out[key] = {"s": v["s"], "t": v["t"], "b": body}
(DATA / "core.json").write_text(json.dumps({"rec": out, "scan": json.loads(scan)}), encoding="utf-8", newline="")
s, _, csv = call("GET", "/api/public-record.csv")
if s == 200:
    (DATA / "record.csv").write_text(csv, encoding="utf-8", newline="")
js = SITE / "demo" / "demo.js"
src = js.read_text(encoding="utf-8")
new, hits = re.subn(r"var CLOCK = \d+;", f"var CLOCK = {clock};", src)
assert hits == 1
js.write_bytes(new.encode("utf-8"))
print(f"recorded {len(out)} answers ({n} in files), {len(keys)} selections, clock {clock}")
print("not recorded:", *missed[:40], sep="\n  ")
