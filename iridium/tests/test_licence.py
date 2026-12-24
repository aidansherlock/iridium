"""Phase L: the paid build uses only data whose terms allow it (docs/DATA_LICENSES.md, iridium/data/sources.py).

The judge is the network itself: `urllib.request.urlopen` is replaced by a recorder, so a host appears in the record only
if Iridium really tried to send a request to it. Nothing here reaches the internet.
"""
import ast
import json
import re
import urllib.request
from datetime import timedelta
from pathlib import Path

import pytest

from iridium.config import Settings
from iridium.data import logos, sources
from iridium.data.http import Http
from iridium.data.sources import SourceGated
from iridium.data.store import Store
from iridium.models import utcnow

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "iridium"
GATED_HOSTS = {"site.api.espn.com", "site.web.api.espn.com", "a.espncdn.com", "statsapi.mlb.com", "baseballsavant.mlb.com", "api-web.nhle.com", "stats.nba.com",
               "api.elections.kalshi.com", "gamma-api.polymarket.com", "clob.polymarket.com"}
# hosts that appear in the code as links or cited terms pages and are never fetched
LINK_ONLY = {"mail.google.com", "outlook.live.com", "discord.gg", "www.python.org", "www.w3.org", "creativecommons.org", "www.visualcrossing.com", "the-odds-api.com", "collegefootballdata.com", "collegebasketballdata.com",
             "www.weather.gov", "sabr.org", "opendatacommons.org", "127.0.0.1", "localhost",
             "kalshi.com", "docs.polymarket.us",                                  # the two published fee pages markets/fees.py names; never fetched
             "www.tradingview.com"}                                               # the chart library's attribution link (its licence asks for it); never fetched
WORDS = re.compile(r"\b(inside information|fixed|guaranteed|lock|risk-free|no-risk)\b", re.I)


# ------------------------------------------------------------------ a network that only records
class FakeResponse:
    def __init__(self, body: bytes, status: int = 200):
        self.body, self.status, self.headers = body, status, {"Content-Type": "application/json", "x-requests-remaining": "900", "x-requests-used": "100"}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def odds_payload(league: str):
    teams = {"americanfootball_nfl": ("Kansas City Chiefs", "Buffalo Bills"), "basketball_nba": ("Boston Celtics", "Denver Nuggets"),
             "icehockey_nhl": ("Boston Bruins", "Dallas Stars"), "baseball_mlb": ("Boston Red Sox", "New York Yankees")}.get(league)
    if not teams:
        return []
    home, away = teams
    now = utcnow()
    stamp = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    books = [{"key": b, "title": b, "last_update": stamp, "markets": [{"key": "h2h", "last_update": stamp, "outcomes": [{"name": home, "price": hp}, {"name": away, "price": ap}]}]}
             for b, hp, ap in (("pinnacle", 1.80, 2.10), ("draftkings", 1.77, 2.05), ("fanduel", 1.83, 2.02), ("kalshi", 1.85, 2.12))]
    return [{"id": f"lic-{league}", "sport_key": league, "commence_time": (now + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ"), "home_team": home, "away_team": away, "bookmakers": books}]


@pytest.fixture
def network(monkeypatch):
    """Every request that reaches the wire is recorded here: (host, path)."""
    seen = []

    def fake_urlopen(req, timeout=0, context=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        parts = urllib.request.urlparse(url)
        seen.append((parts.hostname, parts.path))
        if parts.hostname == "api.the-odds-api.com":
            m = re.search(r"/sports/([^/]+)/odds", parts.path)
            return FakeResponse(json.dumps(odds_payload(m.group(1)) if m else []).encode())
        return FakeResponse(b"[]")           # a registered stats host: a valid, empty answer
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return seen


def scan(tmp_path, mode: str):
    from iridium.engine.scan import run_scan
    s = Settings(db_path=tmp_path / f"{mode}.sqlite", odds_api_key="test-key-not-real", sports=["nfl", "nba", "nhl", "mlb"], license_mode=mode, auto_rescan_min=0)
    return s, run_scan(s, Store(s.db_path), mode="live", settle=False, enforce_reserve=False)


# ------------------------------------------------------------------ the judge
def test_commercial_scan_sends_nothing_to_a_gated_host(tmp_path, network):
    s, res = scan(tmp_path, "commercial")
    hosts = {h for h, _p in network}
    assert "api.the-odds-api.com" in hosts and len(res.events) == 4            # the scan really ran, on all four leagues
    assert not (hosts & GATED_HOSTS), f"commercial mode reached {sorted(hosts & GATED_HOSTS)}"
    assert all(sources.source_for_host(h) is not None and sources.allowed(sources.source_for_host(h).key, s) for h in hosts)
    # the coverage block says what is missing and why; nothing is substituted
    nba = next(e for e in res.events if e.event.sport == "nba")
    notes = " ".join(nba.coverage["notes"])
    assert "Not available in this build: ESPN" in notes and "terms read 2026-11-19" in notes
    assert nba.coverage["profiles"] == {"home": "live", "away": "live"} and nba.coverage["player_logs"] == {"home": 0, "away": 0}
    assert all(q.verification == "indicative" for snap in [Store(s.db_path).latest_snapshot("lic-basketball_nba")] for q in snap.quotes if q.book == "kalshi")


def test_personal_scan_uses_the_gated_sources_so_the_gate_is_what_stops_them(tmp_path, network):
    _s, _res = scan(tmp_path, "personal")
    hosts = {h for h, _p in network}
    assert {"site.api.espn.com", "api.elections.kalshi.com", "gamma-api.polymarket.com", "statsapi.mlb.com", "api-web.nhle.com"} <= hosts


def test_a_gated_or_unregistered_host_gets_no_request(network):
    commercial = Settings(license_mode="commercial")
    for url in ("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams", "https://api.elections.kalshi.com/trade-api/v2/markets", "https://example.org/data.json"):
        with pytest.raises(SourceGated):
            Http(settings=commercial, retries=0).get_json(url)
    with pytest.raises(SourceGated):                                            # a venue base URL from .env is still the venue
        Http(source="kalshi", settings=commercial).get_json("https://kalshi-mirror.example.net/markets")
    assert network == []
    assert Http(settings=Settings(license_mode="personal"), retries=0).get_json("https://site.api.espn.com/x") == [] and len(network) == 1
    with pytest.raises(SourceGated):                                            # unregistered stays refused in personal mode too
        Http(settings=Settings(license_mode="personal"), retries=0).get_json("https://example.org/data.json")


def test_direct_venue_allowed_is_personal_mode_only():
    assert sources.direct_venue_allowed(Settings(license_mode="personal")) is True
    assert sources.direct_venue_allowed(Settings(license_mode="commercial")) is False
    assert sources.direct_venue_allowed(object()) is False                      # no setting at all = commercial
    assert Settings().license_mode == "commercial"                              # the default a release runs


def test_every_outbound_host_in_the_code_is_in_the_registry():
    found = {}
    files = [p for p in PKG.rglob("*") if p.suffix in (".py", ".js", ".html", ".css") and "tests" not in p.parts and "vendor" not in p.parts]
    for p in files + [ROOT / n for n in ("install.py", "make_app.py", "Start Iridium.py") if (ROOT / n).exists()]:
        for host in re.findall(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,}|127\.0\.0\.1|localhost)", p.read_text(encoding="utf-8", errors="replace")):
            found.setdefault(host.lower().rstrip("."), p.name)
    unknown = {h: f for h, f in found.items() if sources.source_for_host(h) is None and h not in LINK_ONLY}
    assert not unknown, f"hosts in the code with no registry entry: {unknown}"
    assert {"api.the-odds-api.com", "site.api.espn.com", "api.elections.kalshi.com"} <= set(found)          # the scan of the code really found the adapters


def test_no_team_league_or_sportsbook_image_is_loaded(tmp_path):
    assert logos.team_logo_candidates("nfl", "Kansas City Chiefs", "https://a.espncdn.com/x.png") == [] and logos.league_candidates("nfl") == []
    assert all(v == [] for v in logos.league_logos().values()) and logos.monogram("Kansas City Chiefs") == "KCC"
    static = PKG / "dashboard" / "static"
    assert not list(static.rglob("ncaa.svg"))
    for p in static.rglob("*"):
        if p.suffix in (".js", ".html", ".css") and "vendor" not in p.parts:
            text = p.read_text(encoding="utf-8", errors="replace")
            assert not re.search(r"https?://[^\s\"'`)]+\.(png|jpg|jpeg|gif|svg|webp)", text), p.name
            if p.suffix == ".js":
                assert not re.search(r"<img[^>]+class=\"(?:crest|lgimg)", text), p.name
                assert 'class="lgimg"' not in text and "class='lgimg'" not in text
    # The logos API returns monograms only, never a remote URL.
    from iridium.dashboard.server import create_app
    d = create_app(Settings(db_path=tmp_path / "logos.sqlite", odds_api_key="")).client().get("/api/logos").json()
    assert d["leagues"] == {} and all(not (t.get("url") or t.get("urls")) for t in d["teams"].values())


def test_no_league_event_trademark_names_in_interface_copy():
    # Interface surfaces only (not the build plan or the change log that names the ban).
    banned = ("March Madness", "Final Four", "Sweet 16", "Sweet Sixteen", "Super Bowl")
    static = PKG / "dashboard" / "static"
    hits = []
    for p in static.rglob("*"):
        if p.suffix in (".js", ".html") and "vendor" not in p.parts:
            text = p.read_text(encoding="utf-8", errors="replace")
            for name in banned:
                if name in text:
                    hits.append((p.name, name))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in banned:
        if name in readme:
            hits.append(("README.md", name))
    assert not hits, hits[:8]


def test_every_attribution_line_is_on_the_credits_screen_word_for_word(tmp_path):
    from iridium.dashboard.server import create_app
    d = create_app(Settings(db_path=tmp_path / "c.sqlite", odds_api_key="")).client().get("/api/licence").json()
    text = "\n".join(d["credits"])
    for line in ("The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org.",
                 "FTN Data via nflverse", "nflverse", "https://creativecommons.org/licenses/by/4.0/", "Weather Data Provided by Visual Crossing", "https://www.visualcrossing.com/",
                 "Chadwick Bureau register", "Open Data Commons Attribution License", "Lahman Baseball Database", "CC BY-SA 3.0",
                 "National Weather Service", "No endorsement by the National Weather Service is implied", "CollegeFootballData", "CollegeBasketballData"):
        assert line in text, line
    notices = "\n".join(d["notices"])
    for line in ("information only", "21 or older", "Gambling problem? Call or TEXT 1-800-GAMBLER.", "unofficial and may be delayed", "identification only"):
        assert line in notices, line
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for n in d["notices"]:
        assert n in readme, n
    assert d["mode"] == "commercial" and {"ESPN", "Kalshi (direct API)"} <= {g["name"] for g in d["gated"]}
    js = (PKG / "dashboard" / "static" / "js" / "features" / "licence.js").read_text(encoding="utf-8")
    assert 'data-part="credits"' in js and 'data-part="notices"' in js
    assert any("1-800-GAMBLER" in n for n in d["notices"])                      # the helpline the screen shows comes from the registry, not from a constant in the script
    for word in ("legally cleared", "licensed to"):                             # a terms review is not legal clearance
        assert word not in text.lower() or word == "licensed to"
    assert "not a statement that any source is licensed" in d["note"]


def test_the_licence_table_in_the_docs_matches_the_registry():
    doc = (ROOT / "docs" / "DATA_LICENSES.md").read_text(encoding="utf-8")
    for row in sources.table():
        assert row["name"] in doc, row["name"]
        for h in row["hosts"]:
            assert h in doc, h
    for vendor in sources.CANDIDATE_VENDORS:
        assert vendor in doc
    assert "legally cleared" not in doc.lower() and "terms read" in doc.lower()


def interface_copy():
    """(where, text) for everything a user reads: interface code, the docs, and the strings in the Python source."""
    static = PKG / "dashboard" / "static"
    for p in static.rglob("*"):
        if p.suffix in (".js", ".html") and "vendor" not in p.parts:
            yield p.name, re.sub(r'position\s*[:=]\s*"?fixed"?|background-attachment:fixed', "", p.read_text(encoding="utf-8", errors="replace"))
    for p in [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md")):
        yield p.name, p.read_text(encoding="utf-8", errors="replace")
    for p in PKG.rglob("*.py"):
        if "tests" in p.parts:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        docstrings = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                      and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings and not re.fullmatch(r"[a-z_0-9]+", n.value):     # a bare key or identifier is not copy
                yield f"{p.name}:{n.lineno}", n.value


def test_no_banned_word_in_interface_copy_or_docs():
    hits = [(where, m.group(0), text[max(0, m.start() - 40):m.end() + 30].replace("\n", " ")) for where, text in interface_copy() for m in WORDS.finditer(text)]
    assert not hits, hits[:12]
