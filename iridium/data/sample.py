"""
Demo data: realistic, seeded, and clearly labelled as demo.

Iridium runs out of the box with no API keys so you can see every screen
working: and so you can show it to someone without exposing your keys.
Odds histories are generated with the same *shapes* real markets have:
Pinnacle steam moves, soft books lagging behind, key-number crossings,
prediction-market prices that drift around fair value.
"""
from __future__ import annotations

import math
import random
import zlib
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .. import sports
from ..models import Event, Quote, Snapshot
from ..sports.base import normal_cdf
from ..stats.matchup import PastGame, StarterLog
from ..stats.profile import PlayerGame, PlayerInfo, TeamProfile
from ..stats.trends import Observation

FIRST_NAMES = ["Aaron", "Bo", "Cal", "Dante", "Eli", "Freddie", "Gunnar", "Hunter", "Isaac", "Jaxon", "Kyle", "Luis", "Mason", "Nico", "Oscar", "Pete",
               "Quinn", "Rafael", "Shohei", "Tyler", "Vlad", "Wyatt", "Xander", "Yordan", "Zack", "Jose", "Marcus", "Trent", "Jalen", "Devin"]
LAST_NAMES = ["Adams", "Baker", "Carter", "Diaz", "Evans", "Flores", "Garcia", "Hayes", "Ibanez", "Jones", "King", "Lopez", "Morales", "Nguyen", "Ortiz",
              "Perez", "Quintana", "Reyes", "Sanchez", "Turner", "Vaughn", "Walker", "Young", "Zimmer", "Brooks", "Cooper", "Foster", "Hill", "Long", "Reed"]


def _names(rng: random.Random, n: int, team: str) -> List[str]:
    """Deterministic fake player names for a team (so demo screenshots stay stable)."""
    local = random.Random(zlib.crc32(team.encode('utf-8')) + 11)
    out: List[str] = []
    while len(out) < n:
        nm_ = f"{local.choice(FIRST_NAMES)} {local.choice(LAST_NAMES)}"
        if nm_ not in out:
            out.append(nm_)
    return out

TEAMS: Dict[str, List[str]] = {
    "mlb": ["New York Yankees", "Boston Red Sox", "Los Angeles Dodgers", "San Francisco Giants", "Chicago Cubs", "St. Louis Cardinals",
            "Atlanta Braves", "Philadelphia Phillies", "Houston Astros", "Seattle Mariners", "New York Mets", "San Diego Padres"],
    "nfl": ["Kansas City Chiefs", "Buffalo Bills", "Philadelphia Eagles", "Dallas Cowboys", "San Francisco 49ers", "Detroit Lions",
            "Baltimore Ravens", "Cincinnati Bengals", "Green Bay Packers", "Miami Dolphins"],
    "ncaaf": ["Georgia Bulldogs", "Alabama Crimson Tide", "Ohio State Buckeyes", "Michigan Wolverines", "Texas Longhorns", "Oregon Ducks",
              "Penn State Nittany Lions", "Notre Dame Fighting Irish"],
    "soccer": ["Arsenal", "Manchester City", "Liverpool", "Chelsea", "Tottenham Hotspur", "Manchester United", "Newcastle United", "Aston Villa"],
    "wnba": ["Las Vegas Aces", "New York Liberty", "Minnesota Lynx", "Connecticut Sun", "Seattle Storm", "Phoenix Mercury"],
    "nba": ["Boston Celtics", "Denver Nuggets", "Oklahoma City Thunder", "New York Knicks", "Los Angeles Lakers", "Milwaukee Bucks", "Dallas Mavericks", "Minnesota Timberwolves"],
    "nhl": ["Florida Panthers", "Edmonton Oilers", "New York Rangers", "Colorado Avalanche", "Boston Bruins", "Toronto Maple Leafs", "Dallas Stars", "Carolina Hurricanes"],
    "ncaamb": ["Duke Blue Devils", "Kansas Jayhawks", "UConn Huskies", "Houston Cougars", "Purdue Boilermakers", "Arizona Wildcats"],
    "tennis": ["Carlos Alcaraz", "Jannik Sinner", "Novak Djokovic", "Alexander Zverev", "Daniil Medvedev", "Taylor Fritz", "Aryna Sabalenka", "Iga Swiatek", "Coco Gauff", "Elena Rybakina"],
}

MLB_STARTERS = ["G. Cole", "C. Sale", "Y. Yamamoto", "L. Webb", "S. Imanaga", "S. Gray", "T. Skubal", "Z. Wheeler", "F. Valdez", "L. Gilbert", "K. Senga", "D. Cease", "P. Skenes", "C. Burnes", "M. Fried", "H. Brown"]

SOFT_BOOKS = ["draftkings", "fanduel", "betmgm", "williamhill_us", "betrivers", "bovada"]
PREDICTION = ["kalshi", "polymarket"]
LEAGUE_FOR = {"soccer": "soccer_epl", "tennis": "tennis_atp_demo_open"}

TOTAL_BASE = {"mlb": 8.5, "nfl": 45.5, "ncaaf": 55.5, "soccer": 2.5, "wnba": 165.5, "nba": 225.5, "nhl": 6.0, "ncaamb": 145.5, "tennis": 22.5}
TOTAL_STEP = {"mlb": 0.5, "nfl": 0.5, "ncaaf": 0.5, "soccer": 0.5, "wnba": 0.5, "nba": 0.5, "nhl": 0.5, "ncaamb": 0.5, "tennis": 0.5}


def _norm_inv(p: float) -> float:
    """Approximate inverse normal CDF (Acklam)."""
    p = min(max(p, 1e-9), 1 - 1e-9)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def _round_half(x: float) -> float:
    return round(x * 2) / 2.0


def _vig(fair: List[float], hold: float) -> List[float]:
    """Add margin proportionally (books over-price longshots slightly more via a power tweak)."""
    k = 1.0 - hold * 0.6
    raw = [p ** k for p in fair]
    s = sum(raw)
    return [r / s * (1 + hold) for r in raw]


class DemoWorld:
    """Deterministic synthetic world: events, odds histories, profiles, results."""

    def __init__(self, seed: int = 7, now: Optional[datetime] = None):
        self.rng = random.Random(seed)
        self.now = now or datetime.now(timezone.utc).replace(microsecond=0)
        self.today = self.now.date()

    # ------------------------------------------------------------------ events
    def upcoming_events(self, sport_keys: List[str], per_sport: int = 4) -> List[Event]:
        """Today's slate. Seeded by the DATE (not by how much randomness was used before), so every scan on the same
        day sees the same matchups and the same event ids: otherwise a second scan would reuse an id for a new pairing."""
        out: List[Event] = []
        day_rng = random.Random(self.today.toordinal() * 7919 + 11)
        for sk in sport_keys:
            spec = sports.get(sk)
            teams = TEAMS[sk][:]
            day_rng.shuffle(teams)
            league = LEAGUE_FOR.get(sk, spec.odds_api_keys[0])
            for i in range(min(per_sport, len(teams) // 2)):
                home, away = teams[2 * i], teams[2 * i + 1]
                start = self.now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1 + round(day_rng.uniform(0.5, 29)))
                start = start.replace(minute=(0 if day_rng.random() < 0.5 else 30))
                slug = "".join(w[0] for w in home.split())[:3].lower() + "-" + "".join(w[0] for w in away.split())[:3].lower()
                out.append(Event(f"demo-{sk}-{slug}-{self.today.isoformat()}", sk, league, home, away, start, "demo"))
        return out

    def past_events(self, sport_keys: List[str], per_sport: int = 6, days_back: int = 10) -> List[Event]:
        out: List[Event] = []
        for sk in sport_keys:
            spec = sports.get(sk)
            league = LEAGUE_FOR.get(sk, spec.odds_api_keys[0])
            for i in range(per_sport):
                teams = TEAMS[sk][:]
                self.rng.shuffle(teams)
                home, away = teams[0], teams[1]
                start = self.now - timedelta(days=self.rng.uniform(1, days_back))
                out.append(Event(f"demo-past-{sk}-{i}", sk, league, home, away, start, "demo"))
        return out

    # ------------------------------------------------------------------ odds histories
    def scenario(self) -> str:
        r = self.rng.random()
        if r < 0.30:
            return "steam_home"
        if r < 0.50:
            return "steam_away"
        if r < 0.62:
            return "rlm_home"
        if r < 0.72:
            return "drift_away"
        if r < 0.80:
            return "headfake"        # moves one way, then gives half of it back: real markets do this
        if r < 0.88:
            return "total_up"
        return "flat"

    def history(self, ev: Event, n_snaps: int = 7, scenario: Optional[str] = None) -> Tuple[List[Snapshot], Dict[str, Any]]:
        """Return snapshots (oldest first) and the hidden truth (true probs, lines)."""
        spec = sports.get(ev.sport)
        sc = scenario or self.scenario()
        three = spec.three_way
        if three:
            p_home = self.rng.uniform(0.30, 0.55)
            p_draw = self.rng.uniform(0.20, 0.30)
            p_away = 1 - p_home - p_draw
            truth = [p_home, p_draw, p_away]
        else:
            p_home = self.rng.uniform(0.36, 0.68)
            p_draw, p_away = 0.0, 1 - p_home                # two-way: read only on the three-way branches below
            truth = [p_home, 1 - p_home]
        # the opener sits near the hidden truth with noise; a real move (steam / drift) is drawn TOWARD the truth
        # with some overshoot, so, as in the hypothesis the product tests, moves carry information in this demo world.
        # Head-fakes and flat markets carry none. This is synthetic and labelled demo everywhere.
        move = {"steam_home": +0.035, "steam_away": -0.035, "rlm_home": +0.03, "drift_away": -0.02, "headfake": +0.035, "total_up": 0.0, "flat": 0.0}[sc]
        noise = self.rng.uniform(-0.03, 0.03)
        informative = sc in ("steam_home", "steam_away", "rlm_home", "drift_away")
        open_home = min(0.9, max(0.1, p_home + noise - (0.8 * move if informative else 0.0)))
        # spread / total truth
        sd = spec.margin_sd
        exp_margin = -_norm_inv(1 - p_home) * sd if not three else (p_home - p_away) * 1.2
        spread_home_open = -_round_half(exp_margin) if spec.key != "soccer" else -_round_half(exp_margin * 2) / 2
        if spec.key == "mlb" or spec.key == "nhl":
            spread_home_open = -1.5 if p_home >= 0.5 else 1.5
        total_open = TOTAL_BASE[spec.key] + _round_half(self.rng.uniform(-2, 2) * (TOTAL_STEP[spec.key] * (2 if spec.key in ("nfl", "ncaaf", "nba", "wnba", "ncaamb") else 1)))
        total_move = {"total_up": +1.0 if spec.key in ("nfl", "ncaaf") else (+0.5 if spec.key in ("mlb", "nhl", "soccer") else +2.0)}.get(sc, 0.0)
        spread_move = 0.0
        if sc in ("steam_home", "rlm_home") and spec.key in ("nfl", "ncaaf", "nba", "wnba", "ncaamb", "tennis"):
            spread_move = -1.0 if spec.key in ("nfl", "ncaaf") else -1.5
        elif sc in ("steam_away", "drift_away") and spec.key in ("nfl", "ncaaf", "nba", "wnba", "ncaamb", "tennis"):
            spread_move = +1.0 if spec.key in ("nfl", "ncaaf") else +1.5

        span_h = min(30.0, max(6.0, (ev.commence - self.now).total_seconds() / 3600 + 20))
        times = [self.now - timedelta(hours=span_h * (1 - i / (n_snaps - 1))) for i in range(n_snaps)]
        # front-load the move into a 90-minute window near the end for steam scenarios
        def progress(i: int) -> float:
            if sc.startswith("steam"):
                return 0.15 if i < n_snaps - 3 else (0.35 if i == n_snaps - 3 else (0.9 if i == n_snaps - 2 else 1.0))
            if sc in ("rlm_home", "drift_away", "total_up"):
                return i / (n_snaps - 1)
            if sc == "headfake":
                peak = max(1, n_snaps - 3)
                return (i / peak) if i <= peak else max(0.4, 1.0 - 0.3 * (i - peak))
            return 0.0
        if sc.startswith("steam"):
            # compress the last three snapshots into ~80 minutes
            times[-1] = self.now
            times[-2] = self.now - timedelta(minutes=40)
            times[-3] = self.now - timedelta(minutes=80)
        snaps: List[Snapshot] = []
        prev_pin: Optional[List[float]] = None
        pin_hist: List[List[float]] = []
        juice_sp = 0.5 + self.rng.uniform(-0.01, 0.01)     # spread juice random-walks slowly
        juice_to = 0.5 + self.rng.uniform(-0.01, 0.01)     # total juice random-walks slowly
        soft_stale = self.rng.randrange(len(SOFT_BOOKS))    # one soft book is slow to update
        for i, ts in enumerate(times):
            juice_sp = min(0.56, max(0.44, juice_sp + self.rng.gauss(0, 0.004)))
            juice_to = min(0.56, max(0.44, juice_to + self.rng.gauss(0, 0.004)))
            pr = progress(i)
            h = min(0.92, max(0.08, open_home + move * pr + self.rng.uniform(-0.003, 0.003)))
            if three:
                d = p_draw + self.rng.uniform(-0.005, 0.005)
                fair = [h, d, max(0.03, 1 - h - d)]
                s = sum(fair)
                fair = [x / s for x in fair]
            else:
                fair = [h, 1 - h]
            pin_hist.append(fair)
            quotes: List[Quote] = []
            names = [ev.home, "Draw", ev.away] if three else [ev.home, ev.away]
            # Pinnacle
            pin_imp = _vig(fair, 0.025)
            for nm, ip in zip(names, pin_imp):
                quotes.append(Quote("pinnacle", "h2h", nm, 1 / ip, None, ts, ts))
            # soft books: lag behind (use an older Pinnacle fair) + wider hold + noise
            for bi, book in enumerate(SOFT_BOOKS):
                last_snap = i == n_snaps - 1
                # one soft book is slow (two updates behind), its neighbour one behind: the lag a line-shopper looks for
                slow2 = bi == soft_stale
                slow1 = bi == (soft_stale + 1) % len(SOFT_BOOKS)
                lag = min(len(pin_hist) - 1, (2 if slow2 else (1 if slow1 else 0)) if last_snap else (2 if slow2 else (bi % 2)))
                # reverse line move: the slow book and its neighbour still show the opener. Two books, never a whole venue group:
                # three books of one group far above the reference read as a different settlement rule and are withheld (bridge.TRIPWIRE_BOOKS)
                held = sc == "rlm_home" and (slow2 or slow1)
                base = pin_hist[0] if held else pin_hist[-1 - lag]
                if held:
                    # public money on the away side pushes soft books slightly the other way
                    base = [max(0.05, base[0] - 0.01 * pr)] + [b + 0.01 * pr / (len(base) - 1) for b in base[1:]]
                jitter = [self.rng.uniform(-0.006, 0.006) for _ in base]
                bf = [max(0.03, b + j) for b, j in zip(base, jitter)]
                s = sum(bf)
                bf = [x / s for x in bf]
                imp = _vig(bf, 0.045 + 0.01 * (bi % 2))
                for nm, ip in zip(names, imp):
                    quotes.append(Quote(book, "h2h", nm, 1 / ip, None, ts, ts))
            # prediction markets: the ASK sits a little above a noisy mid; the mid lags Pinnacle by a snapshot or two
            for pm in PREDICTION:
                ref = pin_hist[-1 - min(len(pin_hist) - 1, 0 if i == n_snaps - 1 else (1 if pm == "kalshi" else 2))]
                half_spread = self.rng.uniform(0.008, 0.02)
                mid_noise = self.rng.uniform(-0.012, 0.012)
                for nm, f in zip(names, ref):
                    price = min(0.97, max(0.03, f + mid_noise * (1 if nm == names[0] else -1) + half_spread))
                    quotes.append(Quote(pm, "h2h", nm, 1 / price, None, ts, ts))
            # spreads
            if not three or spec.key == "soccer":
                sp = spread_home_open + spread_move * pr
                sp = _round_half(sp)
                if spec.key in ("mlb", "nhl"):
                    sp = spread_home_open
                # price on the spread: ~-110/-110 at Pinnacle; run/puck lines carry the move in the juice instead
                juice = juice_sp + (move * pr * 2 if spec.key in ("mlb", "nhl") else 0.0)
                juice = min(0.62, max(0.38, juice))
                for book, hold in [("pinnacle", 0.02)] + [(b, 0.045) for b in SOFT_BOOKS[:4]] + [("kalshi", 0.0)]:
                    jj = juice + (self.rng.uniform(-0.01, 0.01) if book != "pinnacle" else 0)
                    imp = _vig([jj, 1 - jj], hold) if hold else [jj + 0.015, 1 - jj + 0.015]
                    bsp = sp if book in ("pinnacle", "kalshi") or self.rng.random() < 0.7 else sp + (0.5 if self.rng.random() < 0.5 else -0.5)
                    quotes.append(Quote(book, "spreads", ev.home, 1 / imp[0], bsp, ts, ts))
                    quotes.append(Quote(book, "spreads", ev.away, 1 / imp[1], -bsp, ts, ts))
            # totals
            tot = total_open + total_move * pr
            tot = _round_half(tot)
            for book, hold in [("pinnacle", 0.02)] + [(b, 0.045) for b in SOFT_BOOKS[:4]] + [("polymarket", 0.0)]:
                jo = juice_to + (self.rng.uniform(-0.008, 0.008) if book != "pinnacle" else 0.0)
                imp = _vig([jo, 1 - jo], hold) if hold else [jo + 0.015, 1 - jo + 0.015]
                bt = tot if book in ("pinnacle", "polymarket") or self.rng.random() < 0.75 else tot + (TOTAL_STEP[spec.key] if self.rng.random() < 0.5 else -TOTAL_STEP[spec.key])
                quotes.append(Quote(book, "totals", "Over", 1 / imp[0], bt, ts, ts))
                quotes.append(Quote(book, "totals", "Under", 1 / imp[1], bt, ts, ts))
            # Two things a real feed has and the history above did not (demo only, like everything here). They use a generator of
            # their own, seeded from the game, so no draw above moves and every other demo number stays what it was.
            if i == n_snaps // 2:                                        # one book takes its moneyline down for one capture
                off = SOFT_BOOKS[(soft_stale + 3) % len(SOFT_BOOKS)]
                for q in quotes:
                    if q.book == off and q.market == "h2h":
                        q.status = "suspended"
            if i == n_snaps - 1:                                         # the last Kalshi moneyline is an order book that was read: five ask levels
                book_rng = random.Random(zlib.crc32(ev.id.encode("utf-8")) + 17)
                for q in quotes:
                    if q.book == "kalshi" and q.market == "h2h":
                        top = round(1.0 / q.decimal, 2)
                        asks = [(round(min(0.99, top + 0.01 * k), 2), float(book_rng.randrange(40, 400))) for k in (0, 1, 2, 3, 5)]
                        q.decimal, q.verification, q.size, q.depth = 1.0 / asks[0][0], "book_read", asks[0][1], asks
            snaps.append(Snapshot(ev, ts, quotes))
            prev_pin = fair
        return snaps, {"p_home": truth[0], "scenario": sc, "spread_home": spread_home_open + spread_move, "total": total_open + total_move}

    # ------------------------------------------------------------------ profiles
    def profile(self, sport: str, team: str, opponent: str, is_home: bool, strength: Optional[float] = None, mirror: Optional[TeamProfile] = None) -> TeamProfile:
        spec = sports.get(sport)
        season_start = date(self.today.year, *spec.season_start_md)
        if season_start > self.today:
            season_start = date(self.today.year - 1, *spec.season_start_md)
        s = strength if strength is not None else self.rng.uniform(-1, 1)   # -1 bad .. +1 good
        prof = TeamProfile(sport, team, self.today, season_start, source="demo")
        n_games = {"mlb": 40, "nfl": 6, "ncaaf": 5, "soccer": 12, "wnba": 20, "nba": 25, "nhl": 25, "ncaamb": 20, "tennis": 25}[sport]
        gap = {"mlb": 1, "nfl": 7, "ncaaf": 7, "soccer": 4, "wnba": 2, "nba": 2, "nhl": 2, "ncaamb": 3, "tennis": 4}[sport]
        trend = self.rng.uniform(-0.6, 0.6)   # recent drift in SD units over the window

        def series(key: str, mean: float, sd: float, hib: bool = True, luck: bool = False):
            obs = []
            for i in range(n_games):
                when = self.today - timedelta(days=gap * (n_games - i))
                drift = trend * sd * (i / n_games) * (1 if hib else -1)
                val = mean + s * sd * 0.6 * (1 if hib else -1) + drift + self.rng.gauss(0, sd)
                if luck and i >= n_games - 5 and abs(s) > 0.6:
                    val += sd * 2.0 * (1 if s > 0 else -1)
                obs.append(Observation(when, max(0.0, val), None, None, self.rng.random() < 0.5))
            prof.series[key] = obs
            prof.stats[key] = sum(o.value for o in obs) / len(obs)

        if sport == "mlb":
            series("runs_per_game", 4.45, 2.9)
            series("runs_allowed_per_game", 4.45, 2.9, hib=False)
            series("ops", 0.715, 0.09)
            series("bullpen_era", 4.0, 1.6, hib=False)
            series("babip", 0.295, 0.035, luck=True)
            prof.stats["run_diff"] = (prof.stats["runs_per_game"] - prof.stats["runs_allowed_per_game"]) * n_games
            prof.stats["win_pct"] = min(0.72, max(0.28, 0.5 + s * 0.1 + self.rng.gauss(0, 0.03)))
            prof.stats["pythag_win_pct"] = min(0.72, max(0.28, 0.5 + s * 0.11))
            prof.stats["bullpen_fip"] = prof.stats["bullpen_era"] + self.rng.uniform(-0.3, 0.3)
            prof.stats["park_factor_runs"] = 1.0 + (self.rng.uniform(-0.08, 0.08) if is_home else 0.0)
            # one starter per club so the two sides of a game never share a name
            prof.starter = MLB_STARTERS[TEAMS["mlb"].index(team) % len(MLB_STARTERS)] if team in TEAMS["mlb"] else MLB_STARTERS[self.rng.randrange(len(MLB_STARTERS))]
            sp_q = self.rng.uniform(2.6, 5.2)
            prof.stats["sp_era"] = sp_q
            prof.stats["sp_fip"] = sp_q + self.rng.uniform(-0.5, 0.5)
            prof.stats["sp_fip_kind"] = 1.0
            logs = []
            for i in range(22):
                when = self.today - timedelta(days=5 * (22 - i))
                opp = opponent if (i % 6 == 0 or (i > 17 and self.rng.random() < 0.4)) else TEAMS["mlb"][self.rng.randrange(12)]
                if when < season_start and self.rng.random() < 0.3:
                    opp = opponent
                ip = max(3.0, self.rng.gauss(5.8, 1.1))
                er = max(0, round(self.rng.gauss(sp_q * ip / 9, 1.5)))
                if i >= 17:
                    er = max(0, er + (-2 if s > 0.3 else (2 if s < -0.3 else 0)))
                won = self.rng.random() < (0.62 if er <= 2 else 0.35)
                pc = max(60, round(ip * 15.5 + self.rng.gauss(0, 8))) if self.rng.random() > 0.08 else None    # some feeds omit pitch counts
                logs.append(StarterLog(when, opp, team, ip, er, max(0, round(self.rng.gauss(6, 2))), max(0, round(self.rng.gauss(2, 1))), max(0, round(self.rng.gauss(5, 2))), won,
                                       "W" if won and er <= 3 else ("L" if not won and er >= 3 else "ND"), self.rng.random() < 0.5,
                                       "D" if self.rng.random() < 0.35 else "N", pc, max(0, round(self.rng.gauss(0.9, 0.9))), 1 if self.rng.random() < 0.15 else 0))
            prof.starter_logs = logs
            prof.context["bullpen_ip_l3"] = max(0.0, self.rng.gauss(8, 3))
        elif sport in ("nfl", "ncaaf"):
            series("point_diff", 0.0, 14.0)
            series("ppg", 24.0 if sport == "nfl" else 30.0, 9.0)
            series("pa_pg", 24.0 if sport == "nfl" else 30.0, 9.0, hib=False)
            series("yards_per_play", 5.5, 0.9)
            series("def_yards_per_play", 5.5, 0.9, hib=False)
            prof.stats["games"] = n_games
            prof.stats["turnover_diff"] = round(self.rng.gauss(s * 3, 2))
            prof.stats["epa_per_play_off"] = 0.0 + s * 0.08 + self.rng.gauss(0, 0.03)
            prof.stats["epa_per_play_def"] = 0.0 - s * 0.06 + self.rng.gauss(0, 0.03)
            prof.context["rest_days"] = 7 if self.rng.random() < 0.8 else (4 if self.rng.random() < 0.5 else 14)
            prof.context["short_week"] = 1.0 if prof.context["rest_days"] <= 4 else 0.0
            prof.context["off_bye"] = 1.0 if prof.context["rest_days"] >= 14 else 0.0
        elif sport in ("nba", "wnba", "ncaamb"):
            base = {"nba": 114.0, "wnba": 102.0, "ncaamb": 105.0}[sport]
            series("net_rtg", 0.0, 12.0)
            series("ortg", base, 9.0)
            series("drtg", base, 9.0, hib=False)
            series("pace", {"nba": 99.0, "wnba": 96.0, "ncaamb": 68.0}[sport], 4.0)
            series("ppg", {"nba": 113, "wnba": 83, "ncaamb": 74}[sport], 11)
            series("papg", {"nba": 113, "wnba": 83, "ncaamb": 74}[sport], 11, hib=False)
            series("three_pct", 0.36, 0.07, luck=True)
            prof.stats["games"] = n_games
            prof.context["rest_days"] = self.rng.choice([1, 1, 2, 2, 3, 4])
            prof.context["b2b"] = 1.0 if prof.context["rest_days"] == 1 and self.rng.random() < 0.5 else 0.0
            prof.context["three_in_four"] = 1.0 if self.rng.random() < 0.15 else 0.0
            prof.context["key_players_out"] = float(self.rng.choice([0, 0, 0, 0, 1, 2]))
        elif sport == "nhl":
            series("gf_pg", 3.05, 1.7)
            series("ga_pg", 3.05, 1.7, hib=False)
            series("goal_diff", 0.0, 2.3)
            series("shots_for_pg", 30.0, 6.0)
            series("sv_pct", 0.905, 0.045)
            series("sh_pct", 0.10, 0.05, luck=True)
            prof.stats["pdo"] = 100 * (prof.stats["sh_pct"] + prof.stats["sv_pct"])
            prof.stats["g_sv_pct"] = min(0.935, max(0.880, 0.905 + s * 0.008 + self.rng.gauss(0, 0.006)))
            prof.context["rest_days"] = self.rng.choice([1, 1, 2, 2, 3])
            prof.context["b2b"] = 1.0 if prof.context["rest_days"] == 1 and self.rng.random() < 0.5 else 0.0
        elif sport == "soccer":
            series("gf_pg", 1.4, 1.2)
            series("ga_pg", 1.4, 1.2, hib=False)
            series("sot_pg", 4.8, 2.0)
            series("form_l5_ppg", 1.4, 1.2)
            series("shot_conversion", 0.11, 0.06, luck=True)
            prof.stats["xg_for_pg"] = max(0.5, 1.4 + s * 0.35 + self.rng.gauss(0, 0.1))
            prof.stats["xg_against_pg"] = max(0.5, 1.4 - s * 0.3 + self.rng.gauss(0, 0.1))
            prof.context["fixture_congestion"] = float(self.rng.choice([2, 3, 3, 4, 5]))
            prof.context["rest_days"] = self.rng.choice([3, 4, 7])
        elif sport == "tennis":
            series("games_won_pct", 0.53, 0.06)
            series("form_l10", 0.55, 0.3)
            series("aces_per_match", 6.0, 3.5)
            prof.stats["win_pct"] = min(0.85, max(0.35, 0.55 + s * 0.12 + self.rng.gauss(0, 0.03)))
            prof.stats["surface_win_pct"] = min(0.9, max(0.3, prof.stats["win_pct"] + self.rng.gauss(0, 0.05)))
            prof.stats["hold_pct"] = min(0.93, max(0.65, 0.79 + s * 0.05 + self.rng.gauss(0, 0.02)))
            prof.stats["break_pct"] = min(0.4, max(0.1, 0.23 + s * 0.05 + self.rng.gauss(0, 0.02)))
            prof.stats["ranking"] = float(max(1, round(30 - s * 25 + self.rng.gauss(0, 5))))
            prof.context["sets_played_l14d"] = float(self.rng.randint(4, 16))
            prof.context["days_since_match"] = float(self.rng.randint(1, 6))
        prof.context["travel_tz_change"] = float(self.rng.choice([0, 0, 0, 1, 2, 3])) if not is_home else 0.0
        # the team's full game log (this season + last), with closing spreads/totals so ATS and O/U windows work,
        # plus head-to-head games against today's opponent sprinkled in (some fresh, some stale)
        shared = [g for g in mirror.games if {g.home, g.away} == {team, opponent}] if mirror else None
        prof.games = self._team_games(sport, team, opponent, s, season_start, n_games, gap, shared)
        self._players(prof, sport, team, s, season_start, n_games, gap)
        prof.notes = ["Demo data: players, game logs and results are synthetic (seeded so they never change). Nothing here is a real recommendation."]
        return prof

    # ------------------------------------------------------------------ game logs & players (demo)
    def _team_games(self, sport: str, team: str, opponent: str, s: float, season_start: date, n_games: int, gap: int,
                    shared_h2h: Optional[List[PastGame]] = None) -> List[PastGame]:
        """The team's game log. When the opponent's profile already exists, its head-to-head games are reused so both
        sides tell the same story (and the H2H window is not double-counted)."""
        out: List[PastGame] = list(shared_h2h or [])
        pool = [t for t in TEAMS[sport] if t != team and (shared_h2h is None or t != opponent)]
        spec = sports.get(sport)
        total_base = TOTAL_BASE[sport]
        n_prev = {"mlb": 40, "nfl": 17, "ncaaf": 12, "soccer": 20, "wnba": 20, "nba": 30, "nhl": 30, "ncaamb": 20, "tennis": 25}[sport]
        sched: List[Tuple[date, str, bool]] = []
        for i in range(n_games):
            sched.append((self.today - timedelta(days=gap * (n_games - i)), self.rng.choice(pool), self.rng.random() < 0.5))
        prev_end = season_start - timedelta(days=self.rng.randint(20, 90))
        for i in range(n_prev):
            sched.append((prev_end - timedelta(days=gap * (n_prev - i)), self.rng.choice(pool), self.rng.random() < 0.5))
        # force a few head-to-head meetings: 2-6 last season, 0-4 this season (unless the opponent's profile supplied them)
        if shared_h2h is None:
            for i in range(self.rng.randint(2, 6)):
                sched.append((season_start - timedelta(days=self.rng.randint(30, 300)), opponent, i % 2 == 0))
            for i in range(self.rng.randint(0, 4)):
                sched.append((self.today - timedelta(days=self.rng.randint(3, min(60, gap * n_games))), opponent, i % 2 == 0))
        for when, opp, is_home in sorted(sched, key=lambda x: x[0]):
            if when >= self.today:
                continue
            hs, as_ = self._score(sport, s if is_home else -s)
            margin_exp = s * spec.margin_sd * 0.4 * (1 if is_home else -1) + (spec.home_adv if is_home else -spec.home_adv)
            spread_home = -_round_half(margin_exp + self.rng.gauss(0, 1.0))
            total_line = _round_half(total_base + self.rng.gauss(0, spec.total_sd * 0.3))
            home_name, away_name = (team, opp) if is_home else (opp, team)
            starter = MLB_STARTERS[self.rng.randrange(len(MLB_STARTERS))] if sport == "mlb" else None
            out.append(PastGame(when, home_name, away_name, hs, as_, starter if is_home else None, None if is_home else starter, spread_home, total_line))
        out.sort(key=lambda g: g.when)
        return out

    def _players(self, prof: TeamProfile, sport: str, team: str, s: float, season_start: date, n_games: int, gap: int) -> None:
        rng = self.rng
        names = _names(rng, 12, team)
        games = sorted([g for g in prof.games], key=lambda g: g.when)
        # every player game rides on a real team game (date, opponent, home/away)
        def team_view(g: PastGame):
            is_home = g.home == team
            return g.when, (g.away if is_home else g.home), is_home, g

        def add(name: str, info: PlayerInfo, fn, missing: float = 0.05):
            for when, opp, is_home, g in map(team_view, games):
                if rng.random() < missing:
                    continue
                st = fn(g, is_home)
                prof.add_player_game(name, PlayerGame(when, opp, is_home, st, {"result": f"{'W' if (g.home_score if is_home else g.away_score) > (g.away_score if is_home else g.home_score) else 'L'} {g.home_score:g}-{g.away_score:g}"}), info)

        if sport == "mlb":
            for i in range(9):
                q = rng.uniform(0.215, 0.315) + s * 0.01
                pw = rng.uniform(0.02, 0.06)
                nm_ = names[i]
                def bat(g, is_home, q=q, pw=pw):
                    pa = rng.choice([3, 4, 4, 4, 5])
                    h = sum(1 for _ in range(pa) if rng.random() < q)
                    hr = sum(1 for _ in range(h) if rng.random() < pw / q)
                    d2 = sum(1 for _ in range(h - hr) if rng.random() < 0.2)
                    b1 = h - hr - d2
                    bb = sum(1 for _ in range(pa - h) if rng.random() < 0.09)
                    so = sum(1 for _ in range(pa - h - bb) if rng.random() < 0.28)
                    r = hr + sum(1 for _ in range(b1 + d2 + bb) if rng.random() < 0.3)
                    rbi = hr + sum(1 for _ in range(h - hr) if rng.random() < 0.28)
                    sb = 1 if rng.random() < 0.06 else 0
                    return {"H": h, "TB": b1 + 2 * d2 + 4 * hr, "HR": hr, "RBI": rbi, "R": r, "HRR": h + r + rbi, "1B": b1, "2B": d2, "BB": bb, "SO": so, "SB": sb, "PA": pa}
                add(nm_, PlayerInfo(nm_, rng.choice(["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"]), "batter", i + 1, {"bats": rng.choice(["R", "R", "L", "S"])}), bat, missing=0.08)
            if prof.starter:
                for l in prof.starter_logs:
                    st = {"K": l.strikeouts, "OUTS": round(l.innings * 3), "HA": l.hits, "ER": l.earned_runs, "BBA": l.walks}
                    if l.pitches is not None:
                        st["PC"] = l.pitches
                    prof.add_player_game(prof.starter, PlayerGame(l.when, l.opponent, l.home, st,
                                                                  {"decision": l.pitcher_decision, "day_night": l.day_night}), PlayerInfo(prof.starter, "SP", "pitcher", 0, {"throws": rng.choice(["R", "R", "R", "L"])}))
        elif sport in ("nba", "wnba", "ncaamb"):
            mins = [35, 33, 31, 29, 26, 22, 18, 14] if sport != "wnba" else [32, 30, 28, 26, 23, 19, 15, 12]
            for i in range(8):
                nm_ = names[i]
                usage = rng.uniform(0.55, 0.9) if i < 3 else rng.uniform(0.3, 0.6)
                reb_r, ast_r, tpm_r = rng.uniform(0.08, 0.32), rng.uniform(0.05, 0.28), rng.uniform(0.02, 0.12)
                def hoops(g, is_home, i=i, usage=usage, reb_r=reb_r, ast_r=ast_r, tpm_r=tpm_r):
                    m = max(6, round(rng.gauss(mins[i], 4)))
                    pts = max(0, round(rng.gauss(m * usage, 6)))
                    reb = max(0, round(rng.gauss(m * reb_r, 2.5)))
                    ast = max(0, round(rng.gauss(m * ast_r, 2)))
                    tpm = max(0, round(rng.gauss(m * tpm_r, 1.3)))
                    stl, blk, to = max(0, round(rng.gauss(1, 0.9))), max(0, round(rng.gauss(0.7, 0.8))), max(0, round(rng.gauss(2, 1.3)))
                    return {"PTS": pts, "REB": reb, "AST": ast, "3PM": tpm, "PRA": pts + reb + ast, "PR": pts + reb, "PA": pts + ast, "RA": reb + ast, "STL": stl, "BLK": blk, "TO": to, "MIN": m}
                add(nm_, PlayerInfo(nm_, rng.choice(["G", "G", "F", "F", "C"]), "player", i + 1), hoops)
        elif sport in ("nfl", "ncaaf"):
            qb = names[0]
            base_pass = 245 if sport == "nfl" else 260
            def passer(g, is_home):
                att = max(18, round(rng.gauss(34, 6)))
                cmp_ = min(att, max(8, round(att * rng.gauss(0.65, 0.05))))
                yds = max(80, round(rng.gauss(base_pass + s * 30, 60)))
                return {"PASS_YDS": yds, "PASS_TD": max(0, round(rng.gauss(1.7 + s * 0.4, 1.0))), "CMP": cmp_, "ATT": att, "INT": max(0, round(rng.gauss(0.7, 0.8))), "RUSH_YDS": max(-5, round(rng.gauss(14, 15)))}
            add(qb, PlayerInfo(qb, "QB", "passer", 1), passer, missing=0.03)
            for j, (pos, role, ry, rc, ryd) in enumerate((("RB", "rusher", 72, 2.5, 18), ("RB", "rusher", 34, 1.5, 10), ("WR", "receiver", 5, 5.5, 74), ("WR", "receiver", 2, 4.5, 58), ("WR", "receiver", 1, 3.2, 38), ("TE", "receiver", 0, 3.6, 40))):
                nm_ = names[j + 1]
                def skill(g, is_home, ry=ry, rc=rc, ryd=ryd, role=role):
                    rush = max(0, round(rng.gauss(ry, ry * 0.45 + 4)))
                    rec = max(0, round(rng.gauss(rc, 1.8)))
                    rec_y = max(0, round(rng.gauss(ryd * (rec / max(rc, 0.1)) ** 0.5, 18))) if rec else 0
                    td = 1 if rng.random() < (0.35 if role == "rusher" else 0.28) else (2 if rng.random() < 0.05 else 0)
                    d = {"RUSH_YDS": rush, "RUSH_ATT": max(0, round(rush / 4.3)) if role == "rusher" else (1 if rush > 0 else 0), "REC": rec, "REC_YDS": rec_y, "RUSH_REC_YDS": rush + rec_y, "TD": td, "TGT": rec + max(0, round(rng.gauss(1.8, 1.2)))}
                    return d
                add(nm_, PlayerInfo(nm_, pos, role, j + 2), skill, missing=0.06)
        elif sport == "nhl":
            for i in range(6):
                nm_ = names[i]
                pr = rng.uniform(0.35, 1.2) if i < 3 else rng.uniform(0.2, 0.6)
                def skater(g, is_home, pr=pr, i=i):
                    goals = sum(1 for _ in range(3) if rng.random() < pr * 0.13)
                    assists = sum(1 for _ in range(3) if rng.random() < pr * 0.2)
                    sog = max(0, round(rng.gauss(2.6 + pr, 1.5)))
                    return {"PTS": goals + assists, "G": goals, "A": assists, "SOG": sog, "BLK": max(0, round(rng.gauss(1.2, 1.0))), "PPP": (1 if rng.random() < pr * 0.25 else 0), "TOI": round(rng.gauss(19 - i, 2.5), 1)}
                add(nm_, PlayerInfo(nm_, rng.choice(["C", "LW", "RW", "D", "D"]), "skater", i + 1), skater)
            gk = names[6]
            def goalie(g, is_home):
                sa = max(15, round(rng.gauss(30, 6)))
                ga = max(0, round(rng.gauss(2.8 - s * 0.4, 1.4)))
                return {"SAVES": max(0, sa - ga), "GA": ga, "SA": sa}
            add(gk, PlayerInfo(gk, "G", "goalie", 0), goalie, missing=0.25)
            prof.starter = prof.starter or gk
        elif sport == "soccer":
            for i in range(5):
                nm_ = names[i]
                gr = rng.uniform(0.15, 0.6) if i < 2 else rng.uniform(0.05, 0.25)
                def footballer(g, is_home, gr=gr):
                    shots = max(0, round(rng.gauss(2.2 + gr * 2, 1.4)))
                    sot = min(shots, max(0, round(shots * rng.uniform(0.25, 0.55))))
                    goals = sum(1 for _ in range(sot) if rng.random() < 0.32)
                    return {"G": goals, "A": (1 if rng.random() < gr * 0.5 else 0), "SHOTS": shots, "SOT": sot, "KP": max(0, round(rng.gauss(1.5, 1.2)))}
                add(nm_, PlayerInfo(nm_, rng.choice(["FW", "FW", "AM", "MF", "WG"]), "player", i + 1), footballer, missing=0.12)
            gk = names[5]
            add(gk, PlayerInfo(gk, "GK", "keeper", 0), lambda g, is_home: {"SAVES": max(0, round(rng.gauss(3.2, 1.8))), "GA": g.away_score if is_home else g.home_score}, missing=0.1)
        elif sport == "tennis":
            def match(g, is_home):
                won = (g.home_score if is_home else g.away_score) > (g.away_score if is_home else g.home_score)
                tg = max(12, round(rng.gauss(22 if rng.random() < 0.7 else 34, 4)))
                gw = min(tg - 1, max(1, round(tg * (0.56 if won else 0.42) + rng.gauss(0, 1.5))))
                return {"ACES": max(0, round(rng.gauss(6 + s * 2, 3))), "DF": max(0, round(rng.gauss(2.5, 1.5))), "GW": gw, "TG": tg, "FSP": round(rng.gauss(62, 5)), "BPC": max(0, round(rng.gauss(3.2, 1.7)))}
            add(team, PlayerInfo(team, "ATP/WTA", "player", 1), match, missing=0.0)

    def _score(self, sport: str, s: float) -> Tuple[float, float]:
        base = {"mlb": 4.5, "nfl": 23, "ncaaf": 30, "soccer": 1.4, "wnba": 83, "nba": 113, "nhl": 3, "ncaamb": 74, "tennis": 11}[sport]
        sd = {"mlb": 2.8, "nfl": 9, "ncaaf": 12, "soccer": 1.2, "wnba": 10, "nba": 11, "nhl": 1.7, "ncaamb": 10, "tennis": 3}[sport]
        a = max(0, round(self.rng.gauss(base + s * sd * 0.4, sd)))
        b = max(0, round(self.rng.gauss(base - s * sd * 0.4, sd)))
        if sport not in ("soccer",) and a == b:
            a += 1
        return float(a), float(b)

    def result(self, sport: str, p_home: float, total: Optional[float] = None) -> Tuple[float, float]:
        """Simulate a final score consistent with the hidden truth."""
        spec = sports.get(sport)
        margin = self.rng.gauss(-_norm_inv(1 - p_home) * spec.margin_sd, spec.margin_sd)
        tot = self.rng.gauss(total or TOTAL_BASE[sport], spec.total_sd)
        hs = max(0, round((tot + margin) / 2))
        as_ = max(0, round((tot - margin) / 2))
        if sport != "soccer" and hs == as_:
            hs += 1 if margin >= 0 else 0
            as_ += 0 if margin >= 0 else 1
        return float(hs), float(as_)
