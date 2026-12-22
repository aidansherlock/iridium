"""
The Matchup Engine: head-to-head and pitcher-vs-opponent, done honestly.

Your process step 1 (head-to-head history) and step 2 (starting pitcher's
history vs the opponent) live here: with two fixes:

  1. Every past game is decay-weighted, and games from a prior season are
     penalised, so a 6-1 record from 2025 doesn't pose as a 2026 edge.
  2. Every matchup reports a Freshness Index and an *effective* sample size.
     "7 games, effective 2.1, STALE" is the honest description of most
     head-to-head records: and the engine will not fire a signal off it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Union

from ..core import decay

DateLike = Union[date, datetime]


@dataclass
class PastGame:
    when: DateLike
    home: str
    away: str
    home_score: float
    away_score: float
    home_starter: Optional[str] = None
    away_starter: Optional[str] = None
    spread_home: Optional[float] = None      # closing spread for the home side, if known
    total_line: Optional[float] = None

    def winner(self) -> Optional[str]:
        if self.home_score > self.away_score:
            return self.home
        if self.away_score > self.home_score:
            return self.away
        return None

    def margin_for(self, team: str) -> float:
        return (self.home_score - self.away_score) if team == self.home else (self.away_score - self.home_score)


@dataclass
class MatchupReport:
    subject: str                     # team or pitcher name
    opponent: str
    n: int
    effective_n: float
    freshness: float
    freshness_label: str
    win_pct_raw: Optional[float]
    win_pct_decayed: Optional[float]
    avg_margin_decayed: Optional[float]
    cover_pct_decayed: Optional[float]
    over_pct_decayed: Optional[float]
    usable: bool                      # enough fresh evidence to be a signal at all
    games: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        if self.n == 0:
            return f"{self.subject} vs {self.opponent}: no history."
        wp = f"{100*self.win_pct_decayed:.0f}%" if self.win_pct_decayed is not None else "n/a"
        raw = f"{100*self.win_pct_raw:.0f}%" if self.win_pct_raw is not None else "n/a"
        return (f"{self.subject} vs {self.opponent}: {self.n} games (effective {self.effective_n:.1f}), "
                f"decay-weighted win rate {wp} (raw {raw}), {self.freshness_label}"
                + ("" if self.usable else "; too stale/thin to act on"))


def head_to_head(
    team: str,
    opponent: str,
    games: Sequence[PastGame],
    asof: DateLike,
    half_life_days: float,
    season_start: Optional[DateLike] = None,
    season_penalty: float = 0.35,
    min_effective_n: float = 3.0,
) -> MatchupReport:
    rel = [g for g in games if {g.home, g.away} == {team, opponent}]
    if not rel:
        return MatchupReport(team, opponent, 0, 0.0, 0.0, "STALE", None, None, None, None, None, False, notes=["no head-to-head games found"])
    rel.sort(key=lambda g: _dt(g.when))
    dates = [g.when for g in rel]
    w = decay.weights_for(dates, asof, half_life_days, season_start, season_penalty)
    fr = decay.freshness(dates, asof, half_life_days, season_start, season_penalty)
    wins = [1.0 if g.winner() == team else 0.0 for g in rel]
    margins = [g.margin_for(team) for g in rel]
    covers = [(1.0 if (g.margin_for(team) + (g.spread_home if g.home == team else -g.spread_home)) > 0 else 0.0) for g in rel if g.spread_home is not None]
    cover_w = [wt for g, wt in zip(rel, w) if g.spread_home is not None]
    overs = [(1.0 if (g.home_score + g.away_score) > g.total_line else 0.0) for g in rel if g.total_line is not None]
    over_w = [wt for g, wt in zip(rel, w) if g.total_line is not None]
    eff = decay.effective_sample_size(w)
    usable = eff >= min_effective_n and fr.label != "STALE"
    notes = []
    if not usable:
        notes.append("Head-to-head history is too old or too thin to count as evidence (this is the trap in most 'H2H' trends).")
    return MatchupReport(
        team, opponent, len(rel), eff, fr.index, fr.label,
        sum(wins) / len(wins), decay.weighted_mean(wins, w), decay.weighted_mean(margins, w),
        decay.weighted_mean(covers, cover_w) if covers else None,
        decay.weighted_mean(overs, over_w) if overs else None,
        usable,
        [{"when": str(g.when), "home": g.home, "away": g.away, "score": f"{g.home_score:g}-{g.away_score:g}", "weight": round(wt, 3)} for g, wt in zip(rel, w)],
        notes,
    )


@dataclass
class StarterLog:
    when: DateLike
    opponent: str
    team: str
    innings: float
    earned_runs: float
    strikeouts: float = 0
    walks: float = 0
    hits: float = 0
    team_won: Optional[bool] = None
    pitcher_decision: Optional[str] = None   # W / L / ND
    home: Optional[bool] = None
    day_night: Optional[str] = None          # "D" / "N" when known
    pitches: Optional[float] = None          # None when the feed gave no pitch count (never 0)
    home_runs: Optional[float] = None        # HR allowed (needed for a real FIP)
    hbp: Optional[float] = None              # hit batters (needed for a real FIP)


@dataclass
class PitcherReport:
    pitcher: str
    opponent: str
    starts_total: int
    starts_vs_opp: int
    effective_n_vs_opp: float
    freshness_vs_opp: float
    freshness_label: str
    era_season: Optional[float]
    era_l5: Optional[float]
    era_vs_opp_decayed: Optional[float]
    whip_l5: Optional[float]
    k_per9_l5: Optional[float]
    ip_per_start_l5: Optional[float]
    pitcher_win_pct: Optional[float]          # his personal W / (W+L)
    team_win_pct_in_starts: Optional[float]   # the one that pays: team record when he starts
    team_win_pct_vs_opp_decayed: Optional[float]
    usable_vs_opp: bool
    form: str                                  # HOT / COLD / NEUTRAL
    notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        e5 = f"{self.era_l5:.2f}" if self.era_l5 is not None else "n/a"
        tw = f"{100*self.team_win_pct_in_starts:.0f}%" if self.team_win_pct_in_starts is not None else "n/a"
        s = f"{self.pitcher}: ERA last 5 starts {e5} ({self.form}); team wins {tw} of his starts"
        if self.starts_vs_opp:
            evo = f"{self.era_vs_opp_decayed:.2f}" if self.era_vs_opp_decayed is not None else "n/a"
            s += f"; vs {self.opponent}: {self.starts_vs_opp} starts, decay-weighted ERA {evo}, {self.freshness_label}"
            if not self.usable_vs_opp:
                s += " (too thin/old to count)"
        return s


MIN_SEASON_STARTS = 3


def game_key(g: PastGame) -> tuple:
    """One played game, for counting it once when it arrives from both teams' schedules. The score is part of the key so the two
    games of a doubleheader stay two games.  # ponytail: a doubleheader with two identical scores still merges; needs a game id on PastGame"""
    return (str(g.when)[:10], g.home, g.away, g.home_score, g.away_score)


def _era(logs: Sequence[StarterLog]) -> Optional[float]:
    ip = sum(l.innings for l in logs)
    return (9.0 * sum(l.earned_runs for l in logs) / ip) if ip > 0 else None


def pitcher_vs_opponent(
    pitcher: str,
    opponent: str,
    logs: Sequence[StarterLog],
    asof: DateLike,
    half_life_days: float = 45,
    season_start: Optional[DateLike] = None,
    season_penalty: float = 0.35,
    min_effective_n: float = 2.0,
) -> PitcherReport:
    allg = sorted(logs, key=lambda l: _dt(l.when))
    vs = [l for l in allg if l.opponent == opponent]
    # form is this season's: last year's starts are another arm, and fewer than MIN_SEASON_STARTS starts are not a form
    cur = [l for l in allg if season_start is None or _dt(l.when) >= _dt(season_start)]
    cur = cur if len(cur) >= MIN_SEASON_STARTS else []
    last5 = cur[-5:]
    era_season = _era(cur)
    era_l5 = _era(last5)
    ip5 = sum(l.innings for l in last5)
    whip5 = ((sum(l.walks + l.hits for l in last5)) / ip5) if ip5 else None
    k9_5 = (9.0 * sum(l.strikeouts for l in last5) / ip5) if ip5 else None
    ipps5 = (ip5 / len(last5)) if last5 else None
    dec = [l for l in allg if l.pitcher_decision in ("W", "L")]
    pwp = (sum(1 for l in dec if l.pitcher_decision == "W") / len(dec)) if dec else None
    tw = [l for l in allg if l.team_won is not None]
    twp = (sum(1 for l in tw if l.team_won) / len(tw)) if tw else None
    notes: List[str] = []
    if not cur:
        notes.append(f"Fewer than {MIN_SEASON_STARTS} starts this season: no current form is stated, and last season's is not used in its place.")
    if vs:
        dates = [l.when for l in vs]
        w = decay.weights_for(dates, asof, half_life_days, season_start, season_penalty)
        fr = decay.freshness(dates, asof, half_life_days, season_start, season_penalty)
        eff = decay.effective_sample_size(w)
        # decay-weighted ERA: weight each start's ER and IP
        ip_w = sum(l.innings * wt for l, wt in zip(vs, w))
        era_vs = (9.0 * sum(l.earned_runs * wt for l, wt in zip(vs, w)) / ip_w) if ip_w > 0 else None
        twv = [(1.0 if l.team_won else 0.0) for l in vs if l.team_won is not None]
        twv_w = [wt for l, wt in zip(vs, w) if l.team_won is not None]
        twvp = decay.weighted_mean(twv, twv_w) if twv else None
        usable = eff >= min_effective_n and fr.label != "STALE"
        if not usable:
            notes.append("Pitcher-vs-opponent history is too thin or too old to act on by itself.")
    else:
        fr = decay.freshness([], asof, half_life_days)
        eff, era_vs, twvp, usable = 0.0, None, None, False
        notes.append("No starts against this opponent on record.")
    form = "NEUTRAL"
    if era_l5 is not None and era_season is not None:
        if era_l5 <= era_season - 0.75 and era_l5 < 3.5:
            form = "HOT"
        elif era_l5 >= era_season + 1.0 and era_l5 > 4.5:
            form = "COLD"
    if pwp is not None and twp is not None and abs(pwp - twp) > 0.15:
        notes.append("His personal win-loss record differs a lot from the team's record in his starts: use the team's, the market prices the team.")
    return PitcherReport(pitcher, opponent, len(allg), len(vs), eff, fr.index, fr.label, era_season, era_l5, era_vs, whip5, k9_5, ipps5, pwp, twp, twvp, usable, form, notes)


def _dt(d: DateLike) -> datetime:
    return d if isinstance(d, datetime) else datetime.combine(d, datetime.min.time())
