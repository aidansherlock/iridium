"""
Player names: which name on a list IS this player.

Feeds carry only a display name ("Jaime Jaquez Jr", "P. Mahomes", "Ronald Acuña Jr."). Binding the wrong player corrupts
every number downstream, so a name matches only when one of these holds, and otherwise matches nothing:

  * the full name and the suffix are equal (case, punctuation and accents aside);
  * exactly one player on the list fits as a subset ("Smith", "P. Mahomes", a dropped "Jr."), and the suffixes do not
    conflict.

There is no fuzzy spelling match: "Connor Murphy" is never "Connor McDavid".

This is the matching rule of the props line (`ui-props-trust`, commit a56828a), brought over on its own. The crosswalk that
gives each player one ID across feeds, its tables and its unmatched queue stay on that line.
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

from . import names as nm

SUFFIXES = {"jr": "jr", "junior": "jr", "sr": "sr", "senior": "sr", "ii": "ii", "iii": "iii", "iv": "iv", "v": "v"}
EXACT, NORMALISED, CONTEXT = "exact", "normalised", "context"


def split_name(name: str) -> Tuple[str, str]:
    """("will smith", "jr") from "Will Smith Jr.": the folded name without its suffix, and the suffix kept apart."""
    words: List[str] = []
    initials = False                           # is the last word a run of single letters?
    for w in nm._key(name.replace("'", "").replace("’", "")).split():
        if len(w) == 1 and initials:
            words[-1] += w                     # "a j brown" -> "aj brown": dotted initials are one word
        else:
            words.append(w)
            initials = len(w) == 1
    suffix = ""
    if len(words) >= 2 and words[-1] in SUFFIXES:
        suffix = SUFFIXES[words[-1]]
        words = words[:-1]
    return " ".join(words), suffix


def _subset(raw: List[str], cand: List[str]) -> bool:
    """Every word of the shorter name appears in the longer, where an initial stands for a word that starts with it."""
    short, long_ = (raw, cand) if len(raw) <= len(cand) else (cand, raw)
    left = list(long_)
    for w in short:
        hit = next((x for x in left if x == w or (len(w) == 1 and x.startswith(w)) or (len(x) == 1 and w.startswith(x))), None)
        if hit is None:
            return False
        left.remove(hit)
    return any(len(w) > 1 for w in short)


def match_player(name: str, roster: Iterable[str]) -> Tuple[Optional[str], str]:
    """(the roster name this is, how) with how in exact | normalised | context; or (None, "ambiguous" | "unmatched").
    Deterministic: the roster is read in sorted order."""
    names = sorted(set(roster))
    if name in names:
        return name, EXACT
    base, suffix = split_name(name)
    if not base:
        return None, "unmatched"
    same = [c for c in names if split_name(c) == (base, suffix)]
    if len(same) == 1:
        return same[0], NORMALISED
    if len(same) > 1:
        return None, "ambiguous"
    words = base.split()
    cands = []
    for c in names:
        cb, cs = split_name(c)
        if suffix and cs and suffix != cs:
            continue                                   # Jr. against Sr.: two people
        if cb and _subset(words, cb.split()):
            cands.append(c)
    if len(cands) == 1:
        return cands[0], CONTEXT
    return None, ("ambiguous" if cands else "unmatched")
