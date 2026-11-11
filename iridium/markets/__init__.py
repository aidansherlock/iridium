"""Market view (who prices what, devigged), book directory, and the venue bridge (best price anywhere / at your books)."""
from typing import Dict, List

SHARP_BOOKS = {"pinnacle"}
SEMI_SHARP_BOOKS = {"betonlineag", "lowvig", "bookmaker", "circa", "betcris"}
PREDICTION_MARKETS = {"kalshi", "polymarket"}
EXCHANGES = {"novig", "prophetx", "betopenly", "betfair_ex_uk", "betfair_ex_eu", "betfair_ex_au", "matchbook", "smarkets"}

# The Odds API bookmaker keys -> the name a bettor knows them by.
BOOK_NAMES: Dict[str, str] = {
    "pinnacle": "Pinnacle", "draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "williamhill_us": "Caesars",
    "espnbet": "ESPN BET", "fanatics": "Fanatics", "betrivers": "BetRivers", "pointsbetus": "PointsBet", "unibet_us": "Unibet",
    "bovada": "Bovada", "betonlineag": "BetOnline", "lowvig": "LowVig", "mybookieag": "MyBookie", "betus": "BetUS",
    "superbook": "SuperBook", "ballybet": "Bally Bet", "hardrockbet": "Hard Rock Bet", "fliff": "Fliff", "betparx": "betPARX",
    "windcreek": "Wind Creek", "circa": "Circa", "bookmaker": "Bookmaker", "betcris": "Betcris", "wynnbet": "WynnBET",
    "tipico_us": "Tipico", "twinspires": "TwinSpires", "sisportsbook": "SI Sportsbook", "barstool": "Barstool",
    "kalshi": "Kalshi", "polymarket": "Polymarket", "novig": "Novig", "prophetx": "ProphetX", "betopenly": "BetOpenly",
    "betfair_ex_uk": "Betfair Exchange", "betfair_ex_eu": "Betfair Exchange (EU)", "betfair_ex_au": "Betfair Exchange (AU)",
    "matchbook": "Matchbook", "smarkets": "Smarkets", "bet365": "bet365", "williamhill": "William Hill", "unibet_eu": "Unibet",
    "betsson": "Betsson", "nordicbet": "NordicBet", "marathonbet": "Marathon Bet", "onexbet": "1xBet", "sport888": "888sport",
    "betvictor": "BetVictor", "coral": "Coral", "ladbrokes_uk": "Ladbrokes", "paddypower": "Paddy Power", "skybet": "Sky Bet",
    "betway": "Betway", "boylesports": "BoyleSports", "casumo": "Casumo", "leovegas": "LeoVegas", "livescorebet": "LiveScore Bet",
    "virginbet": "Virgin Bet", "grosvenor": "Grosvenor", "mrgreen": "Mr Green", "coolbet": "Coolbet", "gtbets": "GTbets",
    "everygame": "Everygame", "betanysports": "BetAnySports", "sportsbet": "Sportsbet", "tab": "TAB", "neds": "Neds",
    "ladbrokes_au": "Ladbrokes (AU)", "pointsbetau": "PointsBet (AU)", "unibet": "Unibet", "bluebet": "BlueBet",
    "topsport": "TopSport", "betr_au": "Betr", "playup": "PlayUp", "tabtouch": "TABtouch", "demo_soft_a": "Book A (demo)",
    "demo_soft_b": "Book B (demo)", "demo_soft_c": "Book C (demo)",
}

# Shown in the Scan tab's "my sportsbooks" picker, most common first (the user can type any other key).
POPULAR_BOOKS: List[str] = [
    "draftkings", "fanduel", "betmgm", "williamhill_us", "espnbet", "fanatics", "betrivers", "hardrockbet", "fliff", "bovada",
    "betonlineag", "pinnacle", "kalshi", "polymarket", "novig", "prophetx", "bet365",
]


def book_class(book: str) -> str:
    b = book.lower()
    if b in SHARP_BOOKS:
        return "sharp"
    if b in SEMI_SHARP_BOOKS:
        return "semi_sharp"
    if b in PREDICTION_MARKETS:
        return "prediction"
    if b in EXCHANGES:
        return "exchange"
    return "soft"


def book_name(book: str) -> str:
    """Pretty name for a bookmaker key ('williamhill_us' -> 'Caesars')."""
    b = (book or "").lower()
    if b in BOOK_NAMES:
        return BOOK_NAMES[b]
    return b.replace("_", " ").title()


def book_directory() -> List[Dict[str, str]]:
    rows = [{"key": k, "name": BOOK_NAMES.get(k, k), "class": book_class(k)} for k in POPULAR_BOOKS]
    rest = sorted(k for k in BOOK_NAMES if k not in POPULAR_BOOKS and not k.startswith("demo_"))
    rows += [{"key": k, "name": BOOK_NAMES[k], "class": book_class(k)} for k in rest]
    return rows
