"""
Player names, and the crosswalk that gives each player one ID across feeds.

Feeds carry only a display name ("Jaime Jaquez Jr", "P. Mahomes", "Ronald Acuña Jr."). Binding the wrong player
corrupts every number downstream, so a name binds only when one of these holds, and otherwise stays UNBOUND:

  (a) an alias row already says which player this spelling is (a manual link wins);
  (b) the folded full name and the suffix are equal, and the player's known teams include one of the game's two teams;
  (c) exactly one player on the game's two teams matches as a subset ("Smith", "P. Mahomes", a dropped "Jr."), and the
      suffixes do not conflict. That bind is recorded with confidence "context".

A name seen for the first time, in full (two words or more), from a sportsbook feed becomes a NEW player: a new
identity cannot be a wrong bind. Everything else goes to the unmatched queue for a manual link. There is no fuzzy
spelling match: "Connor Murphy" is never "Connor McDavid".

IDs: "<league>:<licensed id>" when a licensed source supplies one (nflverse gsis_id), else
"<league>:h:<hash of league + folded name + suffix + first teams seen>".
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import utcnow
from . import names as nm

SUFFIXES = {"jr": "jr", "junior": "jr", "sr": "sr", "senior": "sr", "ii": "ii", "iii": "iii", "iv": "iv", "v": "v"}
EXACT, NORMALISED, CONTEXT, MANUAL = "exact", "normalised", "context", "manual"
# outcomes in a player market that are not a player
NO_SCORER = {"no touchdown", "no scorer", "no goalscorer", "no goal scorer", "no td scorer", "no touchdown scorer", "no goal", "field", "the field", "no first basket", "none"}
TEAM_ENTITY = re.compile(r"\b(d/st|dst|defense|defence|special teams|defense/special teams)\b", re.I)


def split_name(name: str) -> Tuple[str, str]:
    """("will smith", "jr") from "Will Smith Jr.": the folded name without its suffix, and the suffix kept apart."""
    words: List[str] = []
    initials = False                           # is the last word a run of single letters?
    for w in nm.normalize(name).split():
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


def key_of(name: str) -> str:
    base, suffix = split_name(name)
    return f"{base} {suffix}".strip()


def same_player(a: Optional[str], b: Optional[str]) -> bool:
    """Two spellings of ONE full name: the folded name and the suffix are both equal. Never a subset, never a near spelling."""
    if not a or not b:
        return False
    return a == b or split_name(a) == split_name(b)


def entity_kind(name: str, teams: Sequence[str] = ()) -> Optional[str]:
    """"no_scorer" (No Touchdown, No Goalscorer ...), "team" (a D/ST or defence entry, or a team's own name), or None for a player."""
    n = nm.normalize(name)
    if n in NO_SCORER:
        return "no_scorer"
    if TEAM_ENTITY.search(str(name)) or any(n == nm.normalize(t) for t in teams):
        return "team"
    return None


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
    `roster` is the names on the game's two teams. Deterministic: the roster is read in sorted order."""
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


# ----------------------------------------------------------------------------- the crosswalk
def hashed_id(league: str, base: str, suffix: str, teams: Sequence[str]) -> str:
    h = hashlib.sha1("|".join([league, base, suffix] + sorted(nm.normalize(t) for t in teams)).encode("utf-8")).hexdigest()[:12]
    return f"{league}:h:{h}"


class Resolution:
    __slots__ = ("player_id", "confidence", "reason", "kind", "display")

    def __init__(self, player_id: Optional[str], confidence: Optional[str], reason: str = "", kind: str = "player", display: Optional[str] = None):
        self.player_id, self.confidence, self.reason, self.kind, self.display = player_id, confidence, reason, kind, display

    def __repr__(self) -> str:
        return f"Resolution({self.player_id!r}, {self.confidence!r}, {self.reason!r}, {self.kind!r})"


class Crosswalk:
    """players / player_aliases / player_unmatched in the store. Every write is an upsert, so replaying a feed changes nothing."""

    def __init__(self, store: Any):
        self.store = store

    # ---------------- rows
    def _players(self, league: str, base: str, suffix: str) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.store.query("SELECT * FROM players WHERE league=? AND name_norm=? AND suffix=? ORDER BY id", (league, base, suffix))]

    def _teams(self, row: Dict[str, Any]) -> List[str]:
        try:
            return list(json.loads(row.get("team") or "[]"))
        except (TypeError, json.JSONDecodeError):
            return [row["team"]] if row.get("team") else []

    def upsert_player(self, pid: str, league: str, display: str, teams: Sequence[str], position: str = "", ids: Optional[Dict[str, Any]] = None) -> None:
        base, suffix = split_name(display)
        now = utcnow().isoformat()
        cur = self.store.query("SELECT team, ids FROM players WHERE id=?", (pid,))
        if cur:
            self.store.execute("UPDATE players SET display_name=?, team=?, position=COALESCE(NULLIF(?,''), position), ids=?, last_seen=? WHERE id=?",
                               (display, json.dumps(sorted(set(teams))), position, json.dumps({**json.loads(cur[0]["ids"] or "{}"), **(ids or {})}, sort_keys=True), now, pid))
        else:
            self.store.execute("INSERT INTO players(id, league, display_name, name_norm, suffix, team, position, ids, first_seen, last_seen) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (pid, league, display, base, suffix, json.dumps(sorted(set(teams))), position, json.dumps(ids or {}, sort_keys=True), now, now))

    def add_alias(self, raw: str, league: str, source: str, pid: str, team_at_time: str, confidence: str) -> None:
        self.store.execute("INSERT OR IGNORE INTO player_aliases(alias_norm, league, source, player_id, team_at_time, confidence, first_seen) VALUES(?,?,?,?,?,?,?)",
                           (key_of(raw), league, source, pid, team_at_time, confidence, utcnow().isoformat()))

    def seed(self, league: str, rows: Iterable[Dict[str, Any]], source: str) -> int:
        """Players from a licensed table: {id, name, team, position, ids}. The licensed ID is the player ID."""
        n = 0
        with self.store.tx() as c:
            now = utcnow().isoformat()
            for r in rows:
                if not r.get("id") or not r.get("name"):
                    continue
                base, suffix = split_name(r["name"])
                teams = [r["team"]] if r.get("team") else []
                pid = f"{league}:{r['id']}"
                c.execute("INSERT INTO players(id, league, display_name, name_norm, suffix, team, position, ids, first_seen, last_seen) VALUES(?,?,?,?,?,?,?,?,?,?) "
                          "ON CONFLICT(id) DO UPDATE SET display_name=excluded.display_name, name_norm=excluded.name_norm, suffix=excluded.suffix, team=excluded.team, "
                          "position=excluded.position, ids=excluded.ids, last_seen=excluded.last_seen",
                          (pid, league, r["name"], base, suffix, json.dumps(teams), r.get("position") or "", json.dumps(r.get("ids") or {}, sort_keys=True), now, now))
                c.execute("INSERT OR IGNORE INTO player_aliases(alias_norm, league, source, player_id, team_at_time, confidence, first_seen) VALUES(?,?,?,?,?,?,?)",
                          (f"{base} {suffix}".strip(), league, source, pid, teams[0] if teams else "", EXACT, now))
                n += 1
        return n

    # ---------------- resolve
    def resolve(self, raw: str, league: str, source: str, teams: Sequence[str], event_id: Optional[str] = None, create: bool = True) -> Resolution:
        """Which player is `raw` in a game between `teams`? Binds by the rules at the top of this file; a bind is remembered
        as an alias row, and an unbound name is written to the unmatched queue (once per spelling, league and source)."""
        kind = entity_kind(raw, teams)
        if kind:
            return Resolution(None, None, kind, kind)
        base, suffix = split_name(raw)
        alias, tkey = f"{base} {suffix}".strip(), "|".join(sorted(teams))
        if not base:
            return self._unmatched(raw, league, source, event_id, tkey, "empty name")
        teamset = set(teams)
        # (a) an alias row
        rows = [dict(r) for r in self.store.query("SELECT player_id, team_at_time, confidence, source FROM player_aliases WHERE alias_norm=? AND league=? ORDER BY (confidence='manual') DESC, player_id", (alias, league))]
        manual = [r for r in rows if r["confidence"] == MANUAL and (not r["team_at_time"] or set(r["team_at_time"].split("|")) & teamset)]
        if manual:
            return self._bound(raw, league, source, manual[0]["player_id"], tkey, MANUAL, event_id)
        # (b) the same full name and suffix, on one of the two teams
        same = self._players(league, base, suffix)
        on_team = [p for p in same if set(self._teams(p)) & teamset]
        if len(on_team) == 1:
            p = on_team[0]
            narrowed = sorted(set(self._teams(p)) & teamset) if p["id"].split(":")[1:2] == ["h"] else self._teams(p)
            if narrowed != self._teams(p):
                self.store.execute("UPDATE players SET team=? WHERE id=?", (json.dumps(narrowed), p["id"]))          # two sightings narrow which of the first game's teams he plays for
            return self._bound(raw, league, source, p["id"], tkey, EXACT if p["display_name"] == raw else NORMALISED, event_id)
        if len(on_team) > 1:
            return self._unmatched(raw, league, source, event_id, tkey, "two players with this name on these teams")
        if same:
            # known name, none of his teams is playing: a trade or a namesake. Not decided here.
            return self._unmatched(raw, league, source, event_id, tkey, f"known as a player of {', '.join(self._teams(same[0])) or 'another team'}: a trade or a namesake; link it by hand")
        # (c) one subset match among the players on the two teams
        cands = []
        for p in self.store.query("SELECT * FROM players WHERE league=? ORDER BY id", (league,)):
            p = dict(p)
            if not (set(self._teams(p)) & teamset):
                continue
            if suffix and p["suffix"] and suffix != p["suffix"]:
                continue
            if p["name_norm"] == base and p["id"].split(":")[1:2] == ["h"]:
                continue        # the same full name with and without a suffix, both only ever seen in feeds: kept as two players (a split can be linked; a wrong merge cannot be seen)
            if _subset(base.split(), p["name_norm"].split()):
                cands.append(p)
        if len(cands) == 1:
            return self._bound(raw, league, source, cands[0]["id"], tkey, CONTEXT, event_id)
        if len(cands) > 1:
            return self._unmatched(raw, league, source, event_id, tkey, "more than one player on these teams matches: " + ", ".join(sorted(p["display_name"] for p in cands)[:4]))
        # a full name seen for the first time from a feed that names players in full: a new player
        if create and len(base.split()) >= 2 and all(len(w) > 1 for w in base.split()):
            pid = hashed_id(league, base, suffix, teams)
            self.upsert_player(pid, league, raw, teams)
            return self._bound(raw, league, source, pid, tkey, EXACT, event_id)
        return self._unmatched(raw, league, source, event_id, tkey, "no player on these teams matches")

    def _bound(self, raw: str, league: str, source: str, pid: str, tkey: str, confidence: str, event_id: Optional[str]) -> Resolution:
        self.add_alias(raw, league, source, pid, tkey, confidence)
        self.store.execute("UPDATE players SET last_seen=? WHERE id=?", (utcnow().isoformat(), pid))
        self.store.execute("DELETE FROM player_unmatched WHERE alias_norm=? AND league=? AND source=?", (key_of(raw), league, source))
        row = self.store.query("SELECT display_name FROM players WHERE id=?", (pid,))
        return Resolution(pid, confidence, "", "player", row[0]["display_name"] if row else raw)

    def _unmatched(self, raw: str, league: str, source: str, event_id: Optional[str], tkey: str, reason: str) -> Resolution:
        now = utcnow().isoformat()
        self.store.execute("INSERT INTO player_unmatched(alias_norm, raw, league, source, event_id, teams, reason, first_seen, last_seen) VALUES(?,?,?,?,?,?,?,?,?) "
                           "ON CONFLICT(alias_norm, league, source) DO UPDATE SET last_seen=excluded.last_seen, event_id=excluded.event_id, teams=excluded.teams, reason=excluded.reason",
                           (key_of(raw), raw, league, source, event_id, tkey, reason, now, now))
        return Resolution(None, None, reason)

    # ---------------- the queue and the manual link
    def unmatched(self, league: Optional[str] = None) -> List[Dict[str, Any]]:
        q, args = "SELECT raw, alias_norm, league, source, event_id, teams, reason, first_seen, last_seen FROM player_unmatched", []
        if league:
            q += " WHERE league=?"
            args.append(league)
        return [dict(r) for r in self.store.query(q + " ORDER BY league, alias_norm, source", args)]

    def link(self, raw: str, league: str, player_id: str, source: str = "manual", teams: Sequence[str] = ()) -> Dict[str, Any]:
        """A person says `raw` is this player. Written as a `manual` alias, which every later lookup honours first."""
        if not self.store.query("SELECT 1 FROM players WHERE id=?", (player_id,)):
            raise KeyError(player_id)
        self.store.execute("INSERT OR REPLACE INTO player_aliases(alias_norm, league, source, player_id, team_at_time, confidence, first_seen) VALUES(?,?,?,?,?,?,?)",
                           (key_of(raw), league, "manual", player_id, "|".join(sorted(teams)), MANUAL, utcnow().isoformat()))
        self.store.execute("DELETE FROM player_unmatched WHERE alias_norm=? AND league=?", (key_of(raw), league))
        return {"alias": key_of(raw), "league": league, "player_id": player_id, "confidence": MANUAL}

    def search(self, league: str, text: str, limit: int = 20) -> List[Dict[str, Any]]:
        like = f"%{nm.normalize(text)}%"
        return [dict(r) for r in self.store.query("SELECT id, display_name, team, position FROM players WHERE league=? AND name_norm LIKE ? ORDER BY display_name LIMIT ?", (league, like, limit))]

    def stats(self) -> Dict[str, int]:
        q = self.store.query
        return {"players": q("SELECT COUNT(*) FROM players")[0][0], "aliases": q("SELECT COUNT(*) FROM player_aliases")[0][0], "unmatched": q("SELECT COUNT(*) FROM player_unmatched")[0][0]}
