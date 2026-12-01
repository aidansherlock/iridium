"""Team-name matching across data sources (The Odds API vs stats providers vs Kalshi / Polymarket titles).

Every answer here is the same on every run: nothing is chosen by iterating a set, and every tie is broken by
(length, then the word itself). Three rules keep a wrong team from binding:

  * a place that two teams share (Los Angeles, New York, Chicago, Manchester ...) never decides a match on its own:
    it takes the nickname, the full name or a known alias;
  * a school name is matched as a whole phrase with its neighbours checked, so "Ohio" is never "Ohio State" and
    "North Carolina" is never "North Carolina State";
  * known venue spellings are folded first ("Ohio St." = "Ohio State", "PSG" = "Paris Saint-Germain", "Man City").

Player names are matched in data/players.py, never here.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import unicodedata
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional

log = logging.getLogger(__name__)

_STOP = {"the", "fc", "cf", "sc", "afc", "club", "de"}


def fold(s: str) -> str:
    """Lower case with accents folded to their base letter ("Acuña" -> "acuna"), never blanked."""
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower()


def normalize(name: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", fold(name).replace("'", "").replace("’", ""))
    toks = [t for t in s.split() if t not in _STOP]
    return " ".join(toks)


def tokens(name: str) -> set:
    return set(normalize(name).split())


# ------------------------------------------------------------------ stats sources: the exact name, or an alias a person accepted
# (Fix 6, kept at Aidan's word when the props line came in: a stats source is never joined on a similar name.)
REVIEWED, PENDING = "names:aliases", "names:pending"     # meta keys: {"source:name key": alias key or ""} and {"source:name key": {source, name, suggestion}}


def _key(name: str) -> str:
    """normalize() with accents folded, so 'Montréal' and 'Montreal' are one name. Kept for the reviewed-alias rule; normalize() now folds accents itself."""
    return normalize(unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii"))


def _load(store, key: str) -> Dict[str, Any]:
    return json.loads(store.meta_get(key) or "{}")


def match(name: str, candidates: Iterable[str], store=None, source: str = "") -> Optional[str]:
    """The candidate that IS this team: the same name (case, punctuation and accents aside), or an alias a person accepted
    for this source. Anything else is None: a similar name is never accepted on its own. With a store, a near miss goes on
    the review list (pending / review, `python -m iridium names`) with guess()'s answer as the suggestion."""
    cands = list(candidates)
    by_key = {_key(c): c for c in cands}
    n = _key(name)
    if n in by_key:
        return by_key[n]
    if store is None:
        return None
    k = f"{source}:{n}"
    with store.tx():                                   # one writer at a time for the two small lists
        aliases = _load(store, REVIEWED)
        if k in aliases:
            return by_key.get(aliases[k]) if aliases[k] else None      # "" = a person rejected the suggestion
        suggestion = guess(name, cands)
        pend = _load(store, PENDING)
        if suggestion is not None and k not in pend:
            pend[k] = {"source": source, "name": name, "suggestion": suggestion}
            store.meta_set(PENDING, json.dumps(pend))
            log.warning("%s does not list %r (closest: %r). Not matched; review with `python -m iridium names`.", source or "A source", name, suggestion)
    return None


def pending(store) -> List[Dict[str, str]]:
    """Near misses waiting for a person, in a stable order."""
    return [v for _, v in sorted(_load(store, PENDING).items())]


def review(store, source: str, name: str, accept: bool) -> None:
    """Settle one pending name: accept its suggestion as an alias for that source, or reject it for good. KeyError if it is not pending."""
    k = f"{source}:{_key(name)}"
    with store.tx():
        pend, aliases = _load(store, PENDING), _load(store, REVIEWED)
        suggestion = pend.pop(k)["suggestion"]
        aliases[k] = _key(suggestion) if accept else ""
        store.meta_set(PENDING, json.dumps(pend))
        store.meta_set(REVIEWED, json.dumps(aliases))


def partial(name: str, candidates: Iterable[str]) -> Optional[str]:
    """For a name a person typed ('Yankees'): the one candidate that has every word of it. Two such candidates, or none, is None."""
    nt = tokens(name)
    hits = [c for c in candidates if nt and nt <= tokens(c)]
    return hits[0] if len(hits) == 1 else None


def guess(name: str, candidates: Iterable[str], cutoff: float = 0.6) -> Optional[str]:
    """A GUESS, never a match: exact normalised name, then token overlap, then fuzzy ratio. match() shows it to a person as the
    suggestion to review and nothing else calls it. Binding uses match() (stats sources) or best_match() (venue titles)."""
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


# ------------------------------------------------------------------ aliases
# full-name spellings venues use, normalised -> the normalised name they mean
ALIASES: Dict[str, str] = {"psg": "paris saint germain", "man city": "manchester city", "man utd": "manchester united", "man united": "manchester united",
                           "wolves": "wolverhampton wanderers", "spurs fc": "tottenham hotspur", "inter": "inter milan", "atletico": "atletico madrid",
                           "la lakers": "los angeles lakers", "la clippers": "los angeles clippers", "la rams": "los angeles rams",
                           "la chargers": "los angeles chargers", "la dodgers": "los angeles dodgers", "la angels": "los angeles angels", "la kings": "los angeles kings",
                           "ny yankees": "new york yankees", "ny mets": "new york mets", "ny giants": "new york giants", "ny jets": "new york jets", "ny knicks": "new york knicks",
                           "ny rangers": "new york rangers", "ny islanders": "new york islanders"}
_SEPARATORS = {"vs", "v", "at", "and", "or", "x"}


def canon(text: str) -> str:
    """normalize() plus the known spellings: a multi-word alias anywhere in the text is replaced by the name it means,
    and "St" after a school word means "State" ("Ohio St." -> "ohio state"); a leading "St" stays Saint ("St. Louis")."""
    words = normalize(text).split()
    out: List[str] = []
    i = 0
    while i < len(words):
        hit = None
        for n in (3, 2, 1):
            phrase = " ".join(words[i:i + n])
            if len(words[i:i + n]) == n and phrase in ALIASES and (n > 1 or len(words) == 1 or phrase in ("psg", "wolves")):
                hit = (ALIASES[phrase].split(), n)
                break
        if hit:
            out.extend(hit[0])
            i += hit[1]
            continue
        w = words[i]
        if w == "st" and out and out[-1] not in _SEPARATORS and not (i + 1 < len(words) and words[i + 1] in ("louis", "johns", "marys", "josephs", "bonaventure", "thomas", "francis", "peters")):
            w = "state"
        out.append(w)
        i += 1
    return " ".join(out)


# ------------------------------------------------------------------ what can and cannot decide a match
GENERIC = {"city", "united", "town", "athletic", "real", "state", "new", "york", "los", "san", "st", "college", "north", "south", "west", "east"}
# places that more than one team in a league plays under: never enough on their own
SHARED_PLACES = {"los angeles", "new york", "chicago", "manchester", "madrid", "milan", "sheffield", "bristol", "glasgow", "liverpool"}
SHARED_TOKENS = GENERIC | {w for p in SHARED_PLACES for w in p.split()} | {"angeles", "inter", "sporting", "atletico", "borussia", "university", "tech"}
# a school phrase next to one of these is a different school ("Ohio" + "State", "Central" + "Michigan")
QUALIFIERS = {"state", "st", "tech", "am", "central", "eastern", "western", "northern", "southern", "north", "south", "east", "west", "new", "southeastern", "southwestern",
              "northwestern", "international", "atlantic", "gulf", "coastal", "christian", "baptist", "wesleyan", "valley", "poly", "city", "united", "a", "m"}
# nicknames of two words: the place or school is what comes before both
MASCOT2 = {"red sox", "white sox", "blue jays", "maple leafs", "red wings", "golden knights", "trail blazers", "blue jackets", "hockey club", "tar heels", "blue devils",
           "crimson tide", "fighting irish", "nittany lions", "golden eagles", "sun devils", "yellow jackets", "golden gophers", "scarlet knights", "demon deacons",
           "horned frogs", "red raiders", "golden bears", "rainbow warriors", "mean green", "green wave", "golden hurricane", "black knights", "blue hens", "fighting illini",
           "red storm", "golden flashes", "thundering herd", "ragin cajuns", "red wolves", "golden panthers", "runnin rebels", "wolf pack", "blue raiders", "golden flashes",
           "great danes", "purple aces", "red foxes", "golden griffins", "big green", "big red", "mountain hawks", "river hawks", "blue hose", "golden lions"}


def place_of(team_words: List[str]) -> List[str]:
    """The place or school part of a team name: everything before the nickname."""
    if len(team_words) >= 3 and " ".join(team_words[-2:]) in MASCOT2:
        return team_words[:-2]
    return team_words[:-1]


def _phrase_at(words: List[str], phrase: List[str]) -> bool:
    """Is `phrase` in `words` as a whole phrase whose neighbours do not turn it into another school or place?"""
    n = len(phrase)
    for i in range(len(words) - n + 1):
        if words[i:i + n] == phrase:
            before = words[i - 1] if i > 0 else None
            after = words[i + n] if i + n < len(words) else None
            if before in QUALIFIERS or after in QUALIFIERS:
                continue
            return True
    return False


def contains_team(text: str, team: str) -> bool:
    """Does free text (a Kalshi / Polymarket title) mention this team? The full name, its nickname, a "red sox"-style
    pair, a distinctive word of the name, or its place / school as a whole phrase. A place two teams share is not enough."""
    t_norm = canon(text)
    t_words = t_norm.split()
    t = set(t_words)
    words = canon(team).split()
    if not words:
        return False
    if set(words) <= t:
        return True
    if len(words) >= 2 and " ".join(words[-2:]) in t_norm and not all(w in SHARED_TOKENS for w in words[-2:]):
        return True
    last = words[-1]
    if last not in SHARED_TOKENS and len(last) >= 4 and last in t:
        return True
    distinctive = sorted((w for w in words if w not in SHARED_TOKENS and len(w) >= 5), key=lambda w: (-len(w), w))
    if distinctive and distinctive[0] in t and distinctive[0] not in place_of(words):
        return True
    place = place_of(words)
    if place and " ".join(place) not in SHARED_PLACES and not all(w in GENERIC for w in place) and _phrase_at(t_words, place):
        return True
    return False


def same_team(a: Optional[str], b: Optional[str]) -> bool:
    """Two spellings of one team ("Ohio State" and "Ohio State Buckeyes"; never "Ohio" and "Ohio State")."""
    if not a or not b:
        return False
    return a == b or canon(a) == canon(b) or contains_team(a, b) or contains_team(b, a)


def best_match(name: str, candidates: Iterable[str], cutoff: float = 0.6) -> Optional[str]:
    """The one candidate TEAM this name means, or None. Exact name first; then word overlap, where a word that more than
    one candidate carries cannot decide; then a close spelling, only when exactly one candidate is close.
    Ties are None (ambiguous), never the first one listed."""
    cands = list(candidates)
    n = canon(name)
    for c in cands:
        if canon(c) == n:
            return c
    nwords = n.split()
    nt = set(nwords)
    if not nt:
        return None
    cwords = [canon(c).split() for c in cands]
    freq = Counter(w for ws in cwords for w in set(ws))
    shared = {w for w, k in freq.items() if k > 1}
    scored = []
    for c, ws in zip(cands, cwords):
        ct = set(ws)
        common = nt & ct
        if not ct or not (common - shared):
            continue
        score = len(common) / len(nt | ct) + (0.25 if ws[-1] in nt else 0.0)
        scored.append((round(score, 9), c))
    if scored:
        top = max(s for s, _c in scored)
        winners = [c for s, c in scored if s == top]
        if top >= 0.5 and len(winners) == 1:
            return winners[0]
        if top >= 0.5:
            return None
    if not (nt - shared):
        return None                         # every word of the name is one several candidates share: nothing to decide with
    close = difflib.get_close_matches(n, [" ".join(ws) for ws in cwords], n=2, cutoff=cutoff)
    if len(close) == 1:
        hits = [c for c, ws in zip(cands, cwords) if " ".join(ws) == close[0]]
        return hits[0] if len(hits) == 1 else None
    return None


def build_index(names: Iterable[str]) -> Dict[str, str]:
    return {normalize(n): n for n in names}
