"""Team-name matching across data sources (The Odds API vs ESPN vs MLB vs NHL vs Kalshi/Polymarket)."""
from __future__ import annotations

import difflib
import re
from typing import Dict, Iterable, List, Optional, Tuple

_STOP = {"the", "fc", "cf", "sc", "afc", "club", "de"}


def normalize(name: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    toks = [t for t in s.split() if t not in _STOP]
    return " ".join(toks)


def tokens(name: str) -> set:
    return set(normalize(name).split())


def best_match(name: str, candidates: Iterable[str], cutoff: float = 0.6) -> Optional[str]:
    """Match by exact normalised name, then token overlap, then fuzzy ratio."""
    cands = list(candidates)
    n = normalize(name)
    for c in cands:
        if normalize(c) == n:
            return c
    nt = tokens(name)
    best, best_score = None, 0.0
    for c in cands:
        ct = tokens(c)
        if not ct or not nt:
            continue
        overlap = len(nt & ct) / len(nt | ct)
        # nickname match (last token) is strong evidence: "Yankees" in both
        if nt and ct and list(nt)[-1:] and (max(nt, key=len) in ct):
            overlap += 0.25
        if overlap > best_score:
            best, best_score = c, overlap
    if best is not None and best_score >= 0.5:
        return best
    m = difflib.get_close_matches(n, [normalize(c) for c in cands], n=1, cutoff=cutoff)
    if m:
        for c in cands:
            if normalize(c) == m[0]:
                return c
    return None


def build_index(names: Iterable[str]) -> Dict[str, str]:
    return {normalize(n): n for n in names}


GENERIC = {"city", "united", "town", "athletic", "real", "state", "new", "york", "los", "san", "st", "college", "north", "south", "west", "east"}


def contains_team(text: str, team: str) -> bool:
    """Does free text (a Kalshi/Polymarket title) mention this team? Full name, nickname, or 'red sox'-style pair."""
    t_norm = normalize(text)
    t = set(t_norm.split())
    words = normalize(team).split()
    toks = set(words)
    if not toks:
        return False
    if toks <= t:
        return True
    if len(words) >= 2 and " ".join(words[-2:]) in t_norm:
        return True
    last = words[-1]
    if last not in GENERIC and len(last) >= 4 and last in t:
        return True
    longest = max(toks, key=len)
    return len(longest) >= 5 and longest not in GENERIC and longest in t
