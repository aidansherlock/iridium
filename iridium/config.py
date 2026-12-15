"""
Settings. Everything a user might want to change lives here or in `.env`.

Plain-English cheat sheet (see .env.example for the full list):
  ODDS_API_KEY      your key from the-odds-api.com (free tier is enough to start)
  BANKROLL          the money you set aside for betting; stakes are sized from it
  KELLY_FRACTION    0.25 = quarter Kelly (recommended)
  MAX_STAKE_PCT     no single bet can exceed this share of bankroll (0.03 = 3%)
  DEVIG_METHOD      how vig is removed: power (default), shin, multiplicative, additive, worst_case, consensus
  SPORTS            comma list of sports to scan (mlb,nfl,ncaaf,soccer,wnba,nba,nhl,ncaamb,tennis)
  VENUES            where you actually bet: kalshi,polymarket (and/or sportsbooks)
  CLOSE_WINDOW_MIN  a pre-start Pinnacle price older than this is NOT a qualified close (default 180)
  LICENSE_MODE      commercial (default; what a release runs) uses only data sources whose terms allow a paid product;
                    personal (your own machine) also uses ESPN, MLB, NHL and the venues' own APIs. See docs/DATA_LICENSES.md.
  QUOTE_STALE_MIN   base freshness limit for a price (30 min); QUOTE_EXPIRE_MIN (90) is the hard limit. Both are
                    halved for prediction markets and inside the last two hours before the start, doubled a day out.
                    A stale, expired, suspended or unverified price never carries a stake.

The `.env` file is read with a tiny built-in parser (no third-party package).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

# The app folder: where .env and data/ live. In a frozen build (PyInstaller) that is the folder holding the exe.
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("IRIDIUM_DATA_DIR") or (ROOT / "data"))
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError:  # read-only install location: fall back to the user's home
    DATA_DIR = Path.home() / "Iridium" / "data"
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def read_env_file(path: Path) -> Dict[str, str]:
    """KEY=value lines; '#' comments; optional quotes. Never overrides variables already set in the process."""
    out: Dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k.lower().startswith("export "):
            k = k[7:].strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        out[k] = v
    return out


def load_dotenv(path: Path = ROOT / ".env") -> bool:
    vals = read_env_file(path)
    for k, v in vals.items():
        os.environ.setdefault(k, v)
    return bool(vals)


load_dotenv()

ALL_SPORTS = ["mlb", "nfl", "ncaaf", "soccer", "wnba", "nba", "nhl", "ncaamb", "tennis"]
DEFAULT_SPORTS = ["nba", "nfl"]      # the default scan scope (Aidan, 8 December 2026): 2 leagues x 3 regions x 3 markets = 18 odds credits + 2 per league for scores = 22 credits a live scan (scan.estimate_credits)


def _env(name: str, default: str) -> str:
    v = os.getenv(name)
    return v if v not in (None, "") else default


def _env_f(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_list(name: str, default: str) -> List[str]:
    return [x.strip().lower() for x in _env(name, default).split(",") if x.strip()]


@dataclass
class Settings:
    # --- data ---
    odds_api_key: str = field(default_factory=lambda: _env("ODDS_API_KEY", ""))
    odds_regions: str = field(default_factory=lambda: _env("ODDS_REGIONS", "us,eu,us_ex"))
    odds_markets: str = field(default_factory=lambda: _env("ODDS_MARKETS", "h2h,spreads,totals"))
    sports: List[str] = field(default_factory=lambda: _env_list("SPORTS", ",".join(DEFAULT_SPORTS)))   # narrow by default: widen deliberately
    soccer_leagues: List[str] = field(default_factory=lambda: _env_list("SOCCER_LEAGUES", "soccer_epl,soccer_usa_mls,soccer_spain_la_liga,soccer_germany_bundesliga,soccer_italy_serie_a,soccer_uefa_champs_league"))
    scan_hours_ahead: float = field(default_factory=lambda: _env_f("SCAN_HOURS_AHEAD", 36))
    db_path: Path = field(default_factory=lambda: Path(_env("IRIDIUM_DB", str(DATA_DIR / "iridium.sqlite"))))
    demo: bool = field(default_factory=lambda: _env("IRIDIUM_DEMO", "auto").lower() in ("1", "true", "yes"))
    # --- data licences: commercial = only sources whose terms allow a paid product make a request (iridium/data/sources.py) ---
    license_mode: str = field(default_factory=lambda: "personal" if _env("LICENSE_MODE", "commercial").strip().lower() == "personal" else "commercial")
    cfbd_api_key: str = field(default_factory=lambda: _env("CFBD_API_KEY", ""))                   # CollegeFootballData (free key)
    cbbd_api_key: str = field(default_factory=lambda: _env("CBBD_API_KEY", ""))                   # CollegeBasketballData (free key)
    lahman_dir: str = field(default_factory=lambda: _env("LAHMAN_DIR", ""))                       # folder holding the Lahman CSV files (Teams.csv), if you downloaded them

    # --- money ---
    bankroll: float = field(default_factory=lambda: _env_f("BANKROLL", 1000.0))
    kelly_fraction: float = field(default_factory=lambda: _env_f("KELLY_FRACTION", 0.25))
    max_stake_pct: float = field(default_factory=lambda: _env_f("MAX_STAKE_PCT", 0.03))
    devig_method: str = field(default_factory=lambda: _env("DEVIG_METHOD", "power"))

    # --- venues & fees ---
    venues: List[str] = field(default_factory=lambda: _env_list("VENUES", "all"))
    kalshi_fee_rate: float = field(default_factory=lambda: _env_f("KALSHI_FEE_RATE", 0.07))
    # Polymarket charges taker fees on some sports markets; the rate is read from the venue when it publishes one.
    # With no published rate and nothing set here the fee is UNKNOWN, and an unknown fee is never treated as zero.
    polymarket_fee_rate: Optional[float] = field(default_factory=lambda: (_env_f("POLYMARKET_FEE_RATE", 0.0) if _env("POLYMARKET_FEE_RATE", "") else None))
    # Polymarket US publishes its rate by 30-day volume (markets/fees.py); the default is the first tier, the dearest.
    polymarket_us_fee_rate: float = field(default_factory=lambda: _env_f("POLYMARKET_US_FEE_RATE", 0.11))
    min_stake: float = field(default_factory=lambda: _env_f("MIN_STAKE", 1.0))                 # a stake below this is not a real order
    kalshi_min_qty: float = field(default_factory=lambda: _env_f("KALSHI_MIN_QTY", 1))
    polymarket_min_qty: float = field(default_factory=lambda: _env_f("POLYMARKET_MIN_QTY", 5))
    kalshi_base_url: str = field(default_factory=lambda: _env("KALSHI_BASE_URL", "https://api.elections.kalshi.com/trade-api/v2"))
    polymarket_base_url: str = field(default_factory=lambda: _env("POLYMARKET_BASE_URL", "https://gamma-api.polymarket.com"))

    # --- Kalshi order-book and trade logger (engine/orderbook.py): public market data only, written to its own file ---
    kalshi_logger_enabled: bool = field(default_factory=lambda: _env("KALSHI_LOGGER_ENABLED", "true").lower() in ("1", "true", "yes", "on"))
    kalshi_snap_far_sec: float = field(default_factory=lambda: _env_f("KALSHI_SNAP_FAR_SEC", 900))
    kalshi_snap_near_sec: float = field(default_factory=lambda: _env_f("KALSHI_SNAP_NEAR_SEC", 120))
    kalshi_near_window_hours: float = field(default_factory=lambda: _env_f("KALSHI_NEAR_WINDOW_HOURS", 3))
    kalshi_logger_series: List[str] = field(default_factory=lambda: [x.strip() for x in _env("KALSHI_LOGGER_SERIES", "nba:KXNBAGAME,nhl:KXNHLGAME,nfl:KXNFLGAME,ncaaf:KXNCAAFGAME,ncaamb:KXNCAAMBGAME").split(",") if x.strip()])
    kalshi_log_unmatched: bool = field(default_factory=lambda: _env("KALSHI_LOG_UNMATCHED", "false").lower() in ("1", "true", "yes", "on"))
    orderbook_db: str = field(default_factory=lambda: _env("ORDERBOOK_DB", ""))      # default: orderbook.db next to the main database

    # --- board / tiers (evidence grades; eligibility is separate and always requires positive EV) ---
    tier_a_confluence: float = field(default_factory=lambda: _env_f("TIER_A_CONFLUENCE", 65))
    tier_a_min_ev: float = field(default_factory=lambda: _env_f("TIER_A_MIN_EV", 0.01))      # +1%
    tier_b_confluence: float = field(default_factory=lambda: _env_f("TIER_B_CONFLUENCE", 55))
    tier_b_min_ev: float = field(default_factory=lambda: max(0.0, _env_f("TIER_B_MIN_EV", 0.0)))   # never negative
    tier_b_min_psr: float = field(default_factory=lambda: _env_f("TIER_B_MIN_PSR", 65))
    board_max_picks: int = field(default_factory=lambda: int(_env_f("BOARD_MAX_PICKS", 25)))

    # --- data quality ---
    close_window_min: float = field(default_factory=lambda: _env_f("CLOSE_WINDOW_MIN", 180))
    quote_stale_min: float = field(default_factory=lambda: _env_f("QUOTE_STALE_MIN", 30))      # base limit; scaled by feed and time to start
    quote_expire_min: float = field(default_factory=lambda: _env_f("QUOTE_EXPIRE_MIN", 90))
    model_min_confidence: float = field(default_factory=lambda: _env_f("MODEL_MIN_CONFIDENCE", 0.5))

    # --- alerts ---
    discord_webhook: str = field(default_factory=lambda: _env("DISCORD_WEBHOOK_URL", ""))        # your own channel's webhook; Settings can hold it too
    ntfy_topic: str = field(default_factory=lambda: _env("NTFY_TOPIC", ""))
    ntfy_server: str = field(default_factory=lambda: _env("NTFY_SERVER", "https://ntfy.sh"))
    pushover_user: str = field(default_factory=lambda: _env("PUSHOVER_USER", ""))
    pushover_token: str = field(default_factory=lambda: _env("PUSHOVER_TOKEN", ""))
    telegram_bot_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: _env("TELEGRAM_CHAT_ID", ""))
    alert_min_tier: str = field(default_factory=lambda: _env("ALERT_MIN_TIER", "B"))
    # --- automation: re-scan the leagues with games inside AUTO_HORIZON_HOURS every AUTO_RESCAN_MIN minutes (0 = off),
    #     only while at least CREDITS_RESERVE API credits remain; alerts fire on eligibility transitions only ---
    auto_rescan_min: float = field(default_factory=lambda: _env_f("AUTO_RESCAN_MIN", 0))
    auto_horizon_hours: float = field(default_factory=lambda: _env_f("AUTO_HORIZON_HOURS", 6))
    credits_reserve: float = field(default_factory=lambda: _env_f("CREDITS_RESERVE", 50))
    # --- player props (engine/propcredits.py): every prop call is planned against these before any request ---
    prop_regions: str = field(default_factory=lambda: _env("PROP_REGIONS", "us,us_ex"))            # each region costs one credit per market per game
    prop_daily_credits: float = field(default_factory=lambda: _env_f("PROP_DAILY_CREDITS", 0))     # 0 = automated prop sweeps off; a click on one game still works
    prop_sweep_min: float = field(default_factory=lambda: _env_f("PROP_SWEEP_MIN", 60))            # minutes between automated prop sweeps, when a budget is set
    # display = show a vig-free fair probability and edge next to prop prices (never a stake); off = prices only.
    # Unset: display in personal licence mode, off in commercial mode (engine/proppipe.pricing_mode).
    prop_pricing: str = field(default_factory=lambda: _env("PROP_PRICING", "").strip().lower())
    anthropic_api_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY", ""))
    contact_email: str = field(default_factory=lambda: _env("CONTACT_EMAIL", "support.iridiumbusiness@gmail.com"))                   # where the investor page and feedback point; empty = no contact action      # optional: the AI analyst writes from the evidence packet

    # --- tier: "trace" shows a signal 15 minutes after it is made (engine/tier.py); anything else is the full desk ---
    tier: str = field(default_factory=lambda: "trace" if _env("IRIDIUM_TIER", "core").strip().lower() == "trace" else "core")

    # --- dashboard ---
    host: str = field(default_factory=lambda: _env("IRIDIUM_HOST", "127.0.0.1"))
    allow_remote: bool = field(default_factory=lambda: _env("IRIDIUM_ALLOW_REMOTE", "0").lower() in ("1", "true", "yes"))   # desktop build: loopback only
    port: int = field(default_factory=lambda: int(_env_f("IRIDIUM_PORT", 8765)))

    @property
    def live_possible(self) -> bool:
        return bool(self.odds_api_key)

    def mode(self, force_demo: bool | None = None) -> str:
        if force_demo is True:
            return "demo"
        if force_demo is False:
            return "live"
        if self.demo:
            return "demo"
        return "live" if self.live_possible else "demo"


settings = Settings()
