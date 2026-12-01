"""Team-name matching across data sources (The Odds API vs ESPN vs MLB vs NHL vs Kalshi/Polymarket)."""
from __future__ import annotations

import difflib
import json
import logging
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Tuple

log = logging.getLogger(__name__)

_STOP = {"the", "fc", "cf", "sc", "afc", "club", "de"}
ALIASES, PENDING = "names:aliases", "names:pending"     # meta keys: {"source:name key": alias key or ""} and {"source:name key": {source, name, suggestion}}


def normalize(name: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    toks = [t for t in s.split() if t not in _STOP]
    return " ".join(toks)


def tokens(name: str) -> set:
    return set(normalize(name).split())


def _key(name: str) -> str:
    """normalize() with accents folded, so 'Montréal' and 'Montreal' are one name. For matching only: cache keys keep normalize()."""
    return normalize(unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii"))


def _load(store, key: str) -> Dict[str, Any]:
    return json.loads(store.meta_get(key) or "{}")


def match(name: str, candidates: Iterable[str], store=None, source: str = "") -> Optional[str]:
    """The candidate that IS this team: the same name (case, punctuation and accents aside), or an alias a person accepted
    for this source. Anything else is None: a similar name is never accepted on its own. With a store, a near miss goes on
    the review list (pending / review, `python -m iridium names`) with best_match's guess as the suggestion."""
    cands = list(candidates)
    by_key = {_key(c): c for c in cands}
    n = _key(name)
    if n in by_key:
        return by_key[n]
    if store is None:
        return None
    k = f"{source}:{n}"
    with store.tx():                                   # one writer at a time for the two small lists
        aliases = _load(store, ALIASES)
        if k in aliases:
            return by_key.get(aliases[k]) if aliases[k] else None      # "" = a person rejected the suggestion
        guess = best_match(name, cands)
        pend = _load(store, PENDING)
        if guess is not None and k not in pend:
            pend[k] = {"source": source, "name": name, "suggestion": guess}
            store.meta_set(PENDING, json.dumps(pend))
            log.warning("%s does not list %r (closest: %r). Not matched; review with `python -m iridium names`.", source or "A source", name, guess)
    return None


def pending(store) -> List[Dict[str, str]]:
    """Near misses waiting for a person, in a stable order."""
    return [v for _, v in sorted(_load(store, PENDING).items())]


def review(store, source: str, name: str, accept: bool) -> None:
    """Settle one pending name: accept its suggestion as an alias for that source, or reject it for good. KeyError if it is not pending."""
    k = f"{source}:{_key(name)}"
    with store.tx():
        pend, aliases = _load(store, PENDING), _load(store, ALIASES)
        suggestion = pend.pop(k)["suggestion"]
        aliases[k] = _key(suggestion) if accept else ""
        store.meta_set(PENDING, json.dumps(pend))
        store.meta_set(ALIASES, json.dumps(aliases))


def partial(name: str, candidates: Iterable[str]) -> Optional[str]:
    """For a name a person typed ('Yankees'): the one candidate that has every word of it. Two such candidates, or none, is None."""
    nt = tokens(name)
    hits = [c for c in candidates if nt and nt <= tokens(c)]
    return hits[0] if len(hits) == 1 else None


def best_match(name: str, candidates: Iterable[str], cutoff: float = 0.6) -> Optional[str]:
    """A GUESS: exact normalised name, then token overlap, then fuzzy ratio. Team lookups use match() and show this only as
    the suggestion a person reviews. Player names have their own rule (data/players.py) and never use it."""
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
