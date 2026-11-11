"""
Team and league crests.

Iridium does not ship any league or team artwork. When a provider (ESPN) returns a
crest URL for a team, that URL is passed through; otherwise a best-effort URL on the
same public CDN is built from the team's abbreviation. The interface always keeps a
neutral monogram fallback for when the image is unavailable (offline, unknown team).

Crests and league marks are the trademarks of their owners. A commercial product
should confirm its own licensing / nominative-use position before displaying them.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

CDN_HOST = "https://a.espncdn.com"
CDN = f"{CDN_HOST}/i/teamlogos"

# League marks, best first. Where the CDN has a "500-dark" edition (drawn for dark screens) it comes first and the
# standard edition is the fallback. College football and college basketball have no league mark on the CDN at all
# (ESPN only publishes a generic sport icon for them), so the NCAA mark is bundled with the app: the file is the
# public-domain vector from Wikimedia Commons (static/img/leagues/NOTICE.txt). Tennis has no league mark we can
# use, so the interface keeps its own neutral icon for it.
LEAGUE_LOGO_CANDIDATES: Dict[str, List[str]] = {
    "mlb": [f"{CDN_HOST}/combiner/i?img=/i/teamlogos/leagues/500-dark/mlb.png&w=500&h=500&transparent=true", f"{CDN}/leagues/500/mlb.png"],
    "nfl": [f"{CDN}/leagues/500-dark/nfl.png", f"{CDN}/leagues/500/nfl.png"],
    "nba": [f"{CDN_HOST}/combiner/i?img=/i/teamlogos/leagues/500-dark/nba.png&w=500&h=500&transparent=true", f"{CDN}/leagues/500/nba.png"],
    "nhl": [f"{CDN}/leagues/500-dark/nhl.png", f"{CDN}/leagues/500/nhl.png"],
    "wnba": [f"{CDN}/leagues/500-dark/wnba.png", f"{CDN}/leagues/500/wnba.png"],
    "ncaaf": ["/static/img/leagues/ncaa.svg"],
    "ncaamb": ["/static/img/leagues/ncaa.svg"],
    "soccer": [f"{CDN_HOST}/i/leaguelogos/soccer/500-dark/23.png", f"{CDN_HOST}/i/leaguelogos/soccer/500/23.png"],
    "tennis": [],
}
LEAGUE_LOGOS: Dict[str, str] = {k: v[0] for k, v in LEAGUE_LOGO_CANDIDATES.items() if v}

# abbreviations / ids on the CDN for the teams the demo uses and the most common real ones
TEAM_CODES: Dict[str, Dict[str, str]] = {
    "mlb": {"New York Yankees": "nyy", "Boston Red Sox": "bos", "Los Angeles Dodgers": "lad", "San Francisco Giants": "sf", "Chicago Cubs": "chc",
            "St. Louis Cardinals": "stl", "Atlanta Braves": "atl", "Philadelphia Phillies": "phi", "Houston Astros": "hou", "Seattle Mariners": "sea",
            "New York Mets": "nym", "San Diego Padres": "sd", "Cincinnati Reds": "cin", "Milwaukee Brewers": "mil", "Pittsburgh Pirates": "pit",
            "Chicago White Sox": "chw", "Cleveland Guardians": "cle", "Detroit Tigers": "det", "Kansas City Royals": "kc", "Minnesota Twins": "min",
            "Baltimore Orioles": "bal", "Tampa Bay Rays": "tb", "Toronto Blue Jays": "tor", "Texas Rangers": "tex", "Los Angeles Angels": "laa",
            "Oakland Athletics": "oak", "Athletics": "oak", "Arizona Diamondbacks": "ari", "Colorado Rockies": "col", "Miami Marlins": "mia", "Washington Nationals": "wsh"},
    "nfl": {"Kansas City Chiefs": "kc", "Buffalo Bills": "buf", "Philadelphia Eagles": "phi", "Dallas Cowboys": "dal", "San Francisco 49ers": "sf",
            "Detroit Lions": "det", "Baltimore Ravens": "bal", "Cincinnati Bengals": "cin", "Green Bay Packers": "gb", "Miami Dolphins": "mia",
            "New England Patriots": "ne", "New York Jets": "nyj", "New York Giants": "nyg", "Washington Commanders": "wsh", "Chicago Bears": "chi",
            "Minnesota Vikings": "min", "Atlanta Falcons": "atl", "Carolina Panthers": "car", "New Orleans Saints": "no", "Tampa Bay Buccaneers": "tb",
            "Arizona Cardinals": "ari", "Los Angeles Rams": "lar", "Seattle Seahawks": "sea", "Denver Broncos": "den", "Las Vegas Raiders": "lv",
            "Los Angeles Chargers": "lac", "Houston Texans": "hou", "Indianapolis Colts": "ind", "Jacksonville Jaguars": "jax", "Tennessee Titans": "ten",
            "Cleveland Browns": "cle", "Pittsburgh Steelers": "pit"},
    "nba": {"Boston Celtics": "bos", "Denver Nuggets": "den", "Oklahoma City Thunder": "okc", "New York Knicks": "ny", "Los Angeles Lakers": "lal",
            "Milwaukee Bucks": "mil", "Dallas Mavericks": "dal", "Minnesota Timberwolves": "min", "Los Angeles Clippers": "lac", "Golden State Warriors": "gs",
            "Phoenix Suns": "phx", "Miami Heat": "mia", "Philadelphia 76ers": "phi", "Cleveland Cavaliers": "cle", "Indiana Pacers": "ind", "Chicago Bulls": "chi",
            "Brooklyn Nets": "bkn", "Toronto Raptors": "tor", "Atlanta Hawks": "atl", "Orlando Magic": "orl", "Memphis Grizzlies": "mem", "New Orleans Pelicans": "no",
            "Sacramento Kings": "sac", "Houston Rockets": "hou", "San Antonio Spurs": "sa", "Utah Jazz": "utah", "Portland Trail Blazers": "por", "Detroit Pistons": "det",
            "Charlotte Hornets": "cha", "Washington Wizards": "wsh"},
    "nhl": {"Florida Panthers": "fla", "Edmonton Oilers": "edm", "New York Rangers": "nyr", "Colorado Avalanche": "col", "Boston Bruins": "bos",
            "Toronto Maple Leafs": "tor", "Dallas Stars": "dal", "Carolina Hurricanes": "car", "Vegas Golden Knights": "vgk", "Tampa Bay Lightning": "tb",
            "Winnipeg Jets": "wpg", "Vancouver Canucks": "van", "Los Angeles Kings": "la", "Washington Capitals": "wsh", "New Jersey Devils": "nj",
            "Minnesota Wild": "min", "Ottawa Senators": "ott", "Montreal Canadiens": "mtl", "St. Louis Blues": "stl", "Utah Hockey Club": "utah",
            "Pittsburgh Penguins": "pit", "Philadelphia Flyers": "phi", "Detroit Red Wings": "det", "Buffalo Sabres": "buf", "Calgary Flames": "cgy",
            "Seattle Kraken": "sea", "Nashville Predators": "nsh", "Columbus Blue Jackets": "cbj", "Anaheim Ducks": "ana", "Chicago Blackhawks": "chi",
            "New York Islanders": "nyi", "San Jose Sharks": "sj"},
    "wnba": {"Las Vegas Aces": "lv", "New York Liberty": "ny", "Minnesota Lynx": "min", "Connecticut Sun": "conn", "Seattle Storm": "sea", "Phoenix Mercury": "phx",
             "Indiana Fever": "ind", "Chicago Sky": "chi", "Atlanta Dream": "atl", "Dallas Wings": "dal", "Los Angeles Sparks": "la", "Washington Mystics": "wsh"},
    "ncaaf": {"Georgia Bulldogs": "61", "Alabama Crimson Tide": "333", "Ohio State Buckeyes": "194", "Michigan Wolverines": "130", "Texas Longhorns": "251",
              "Oregon Ducks": "2483", "Penn State Nittany Lions": "213", "Notre Dame Fighting Irish": "87", "LSU Tigers": "99", "Clemson Tigers": "228",
              "USC Trojans": "30", "Oklahoma Sooners": "201", "Florida State Seminoles": "52", "Tennessee Volunteers": "2633", "Ole Miss Rebels": "145"},
    "ncaamb": {"Duke Blue Devils": "150", "Kansas Jayhawks": "2305", "UConn Huskies": "41", "Houston Cougars": "248", "Purdue Boilermakers": "2509",
               "Arizona Wildcats": "12", "North Carolina Tar Heels": "153", "Kentucky Wildcats": "96", "Gonzaga Bulldogs": "2250", "Tennessee Volunteers": "2633",
               "Auburn Tigers": "2", "Alabama Crimson Tide": "333", "Iowa State Cyclones": "66", "Marquette Golden Eagles": "269"},
    "soccer": {"Arsenal": "359", "Manchester City": "382", "Liverpool": "364", "Chelsea": "363", "Tottenham Hotspur": "367", "Manchester United": "360",
               "Newcastle United": "361", "Aston Villa": "362", "Real Madrid": "86", "Barcelona": "83", "Bayern Munich": "132", "Borussia Dortmund": "124",
               "Juventus": "111", "Inter Milan": "110", "AC Milan": "103", "Paris Saint-Germain": "160", "Atletico Madrid": "1068", "Inter Miami CF": "20232",
               "LA Galaxy": "187", "LAFC": "18966", "Seattle Sounders FC": "9726", "Atlanta United FC": "18418"},
}
LEAGUE_PATH = {"mlb": "mlb", "nfl": "nfl", "nba": "nba", "nhl": "nhl", "wnba": "wnba", "ncaaf": "ncaa", "ncaamb": "ncaa", "soccer": "soccer"}


def team_logo_candidates(sport: str, team: str, provider_url: Optional[str] = None, provider_dark_url: Optional[str] = None) -> List[str]:
    """Crest URLs for a team, best first: the provider's dark-background edition, the CDN's dark edition, then the
    standard editions. Dark editions exist because navy, brown and black crests vanish on a dark screen."""
    out: List[str] = []
    if provider_dark_url:
        out.append(provider_dark_url)
    code = TEAM_CODES.get(sport, {}).get(team)
    path = LEAGUE_PATH.get(sport)
    if code and path:
        out.append(f"{CDN}/{path}/500-dark/{code}.png")
    if provider_url:
        out.append(provider_url)
    if code and path:
        out.append(f"{CDN}/{path}/500/{code}.png")
    seen: set = set()
    return [u for u in out if not (u in seen or seen.add(u))]


def team_logo(sport: str, team: str, provider_url: Optional[str] = None, provider_dark_url: Optional[str] = None) -> Optional[str]:
    """The best crest URL for a team, or None (the interface then shows a monogram)."""
    c = team_logo_candidates(sport, team, provider_url, provider_dark_url)
    return c[0] if c else None


def league_logo(sport: str) -> Optional[str]:
    return LEAGUE_LOGOS.get(sport)


def league_candidates(sport: str) -> List[str]:
    return list(LEAGUE_LOGO_CANDIDATES.get(sport, []))


def league_logos(store: Any = None, http: Any = None) -> Dict[str, List[str]]:
    """Candidate marks per league. ESPN's league endpoints only publish generic sport icons for college leagues and
    tennis, so there is nothing worth looking up at run time; the static list is the whole answer."""
    return {k: list(v) for k, v in LEAGUE_LOGO_CANDIDATES.items()}


def monogram(team: str) -> str:
    parts = [w for w in team.replace("-", " ").split() if w]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:3].upper()
    return "".join(w[0] for w in parts[:3]).upper()
