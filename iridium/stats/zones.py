"""
Strike-zone heat maps (MLB), the way Outlier draws them.

Statcast numbers the plate from the catcher's point of view:

        11 |  1  2  3  | 12          zones 1-9  = the strike zone, 3 x 3
           |  4  5  6  |             zones 11-14 = the four corners outside it
        13 |  7  8  9  | 14

  Batter  : batting average by zone = hits / at-bats on the pitch that ENDED
            each at-bat there, split by the pitcher's hand (LHP / RHP / all).
  Pitcher : where his pitches go = share of all pitches per zone, split by the
            batter's side (LHB / RHB / all).

Live data comes from Baseball Savant's public Statcast search (one CSV per
player per season, cached a day). Demo mode generates plausible maps.
"""
from __future__ import annotations

import random
from typing import Any, Dict, Iterable, List, Optional

INNER = [1, 2, 3, 4, 5, 6, 7, 8, 9]
OUTER = [11, 12, 13, 14]
ALL_ZONES = INNER + OUTER

# Statcast `events` values that count as an at-bat, and those that are hits
AB_EVENTS = {
    "single", "double", "triple", "home_run", "strikeout", "strikeout_double_play", "field_out", "force_out", "grounded_into_double_play",
    "double_play", "triple_play", "fielders_choice", "fielders_choice_out", "field_error", "other_out",
}
HIT_EVENTS = {"single", "double", "triple", "home_run"}


def empty_batter() -> Dict[str, Any]:
    return {"kind": "batter", "splits": {k: {str(z): {"ab": 0, "h": 0} for z in ALL_ZONES} for k in ("all", "L", "R")}, "pitches": 0}


def empty_pitcher() -> Dict[str, Any]:
    return {"kind": "pitcher", "splits": {k: {str(z): {"n": 0, "whiff": 0, "swing": 0} for z in ALL_ZONES} for k in ("all", "L", "R")}, "pitches": 0}


def aggregate_batter(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """rows: Statcast pitch rows for one batter (zone, events, p_throws)."""
    out = empty_batter()
    sides: Dict[str, int] = {}
    for r in rows:
        st = str(r.get("stand", "")).upper()[:1]
        if st in ("L", "R"):
            sides[st] = sides.get(st, 0) + 1
        z = _zone(r.get("zone"))
        if z is None:
            continue
        out["pitches"] += 1
        ev = (r.get("events") or "").strip().lower()
        if ev not in AB_EVENTS:
            continue
        hand = "L" if str(r.get("p_throws", "")).upper().startswith("L") else ("R" if str(r.get("p_throws", "")).upper().startswith("R") else None)
        for k in (["all"] + ([hand] if hand else [])):
            cell = out["splits"][k][str(z)]
            cell["ab"] += 1
            if ev in HIT_EVENTS:
                cell["h"] += 1
    if sides:
        out["hand"] = "S" if len(sides) == 2 and min(sides.values()) > 0.25 * sum(sides.values()) else max(sides, key=lambda s: sides[s])
    return finish(out)


def aggregate_pitcher(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """rows: Statcast pitch rows for one pitcher (zone, stand, description)."""
    out = empty_pitcher()
    hands: Dict[str, int] = {}
    for r in rows:
        th = str(r.get("p_throws", "")).upper()[:1]
        if th in ("L", "R"):
            hands[th] = hands.get(th, 0) + 1
        z = _zone(r.get("zone"))
        if z is None:
            continue
        out["pitches"] += 1
        stand = "L" if str(r.get("stand", "")).upper().startswith("L") else ("R" if str(r.get("stand", "")).upper().startswith("R") else None)
        desc = (r.get("description") or "").lower()
        swing = desc in ("swinging_strike", "swinging_strike_blocked", "foul", "foul_tip", "hit_into_play", "hit_into_play_no_out", "hit_into_play_score", "foul_bunt", "missed_bunt")
        whiff = desc in ("swinging_strike", "swinging_strike_blocked", "missed_bunt")
        for k in (["all"] + ([stand] if stand else [])):
            cell = out["splits"][k][str(z)]
            cell["n"] += 1
            cell["swing"] += 1 if swing else 0
            cell["whiff"] += 1 if whiff else 0
    if hands:
        out["hand"] = max(hands, key=lambda h: hands[h])
    return finish(out)


def finish(m: Dict[str, Any]) -> Dict[str, Any]:
    """Add the derived numbers the UI shows (avg per zone, % of pitches per zone) and a colour value 0..1."""
    for k, zones in m["splits"].items():
        if m["kind"] == "batter":
            for z, c in zones.items():
                c["avg"] = (c["h"] / c["ab"]) if c["ab"] else None
                c["label"] = f"{c['h']}/{c['ab']}"
                c["heat"] = _heat_avg(c["avg"], c["ab"])
        else:
            total = sum(c["n"] for c in zones.values()) or 1
            for z, c in zones.items():
                c["pct"] = c["n"] / total
                c["label"] = str(c["n"])
                c["whiff_pct"] = (c["whiff"] / c["swing"]) if c["swing"] else None
                c["heat"] = _heat_pct(c["pct"])
    return m


def _heat_avg(avg: Optional[float], ab: int) -> Optional[float]:
    if avg is None:
        return None
    # league average ~.245 sits in the middle; shrink tiny samples toward it so 1-for-1 is not blood red
    shrunk = (avg * ab + 0.245 * 4) / (ab + 4)
    return max(0.0, min(1.0, (shrunk - 0.100) / 0.300))


def _heat_pct(pct: float) -> float:
    # 1/13 ≈ 7.7% per zone if spread evenly; 20% is very hot
    return max(0.0, min(1.0, (pct - 0.02) / 0.18))


def _zone(v: Any) -> Optional[int]:
    try:
        z = int(float(v))
    except (TypeError, ValueError):
        return None
    return z if z in ALL_ZONES else None


# ----------------------------------------------------------------------------- demo
def demo_batter(name: str, quality: float = 0.0, seed: int = 7) -> Dict[str, Any]:
    """Plausible batting-average map: hot down the middle, colder low-and-away, small samples on the corners."""
    rng = random.Random(seed + sum(ord(c) for c in name))
    base = {1: .250, 2: .290, 3: .240, 4: .300, 5: .340, 6: .290, 7: .200, 8: .230, 9: .215, 11: .190, 12: .150, 13: .120, 14: .140}
    ab_base = {1: 14, 2: 15, 3: 9, 4: 22, 5: 26, 6: 20, 7: 8, 8: 18, 9: 16, 11: 10, 12: 8, 13: 9, 14: 26}
    out = empty_batter()
    for hand, mult in (("L", 0.35), ("R", 0.65)):
        for z in ALL_ZONES:
            ab = max(1, round(ab_base[z] * mult * rng.uniform(0.7, 1.3)))
            p = min(0.6, max(0.05, base[z] + quality * 0.03 + rng.gauss(0, 0.05)))
            h = sum(1 for _ in range(ab) if rng.random() < p)
            out["splits"][hand][str(z)] = {"ab": ab, "h": h}
            out["splits"]["all"][str(z)]["ab"] += ab
            out["splits"]["all"][str(z)]["h"] += h
    out["pitches"] = sum(c["ab"] for c in out["splits"]["all"].values()) * 4
    out["hand"] = rng.choice(["R", "R", "L", "S"])
    out["source"] = "demo"
    return finish(out)


def demo_pitcher(name: str, seed: int = 7) -> Dict[str, Any]:
    rng = random.Random(seed + sum(ord(c) for c in name))
    weights = {1: 5, 2: 6, 3: 4, 4: 5, 5: 8, 6: 5, 7: 3, 8: 7, 9: 6, 11: 9, 12: 5, 13: 8, 14: 15}
    out = empty_pitcher()
    for stand, mult in (("L", 0.4), ("R", 0.6)):
        for z in ALL_ZONES:
            n = max(1, round(weights[z] * 6 * mult * rng.uniform(0.6, 1.5)))
            sw = round(n * rng.uniform(0.35, 0.6))
            wh = round(sw * rng.uniform(0.15, 0.4))
            out["splits"][stand][str(z)] = {"n": n, "swing": sw, "whiff": wh}
            a = out["splits"]["all"][str(z)]
            a["n"] += n
            a["swing"] += sw
            a["whiff"] += wh
    out["pitches"] = sum(c["n"] for c in out["splits"]["all"].values())
    out["hand"] = rng.choice(["R", "R", "R", "L"])
    out["source"] = "demo"
    return finish(out)


# ----------------------------------------------------------------------------- key matchup
def key_matchup(prof, opp, player: str, fetch) -> Dict[str, Any]:
    """Maps for one player page: the batter's zone map and today's opposing starter's map (or, for a pitcher, his map
    and nothing else). `fetch(kind, name, info, prof)` returns a map or None: live (Savant) or demo."""
    info = prof.player_info.get(player)
    role = info.role if info else "batter"
    out: Dict[str, Any] = {"player": player, "role": role, "batter": None, "pitcher": None, "pitcher_name": None, "batter_name": None, "notes": []}
    if role == "pitcher":
        out["pitcher"] = fetch("pitcher", player, info, prof)
        out["pitcher_name"] = player
        if out["pitcher"] is None:
            out["notes"].append("No pitch-location data for this pitcher yet.")
        return out
    out["batter"] = fetch("batter", player, info, prof)
    out["batter_name"] = player
    if out["batter"] is None:
        out["notes"].append("No pitch-level data for this batter yet (Statcast could not be reached, or no MLBAM id).")
    if opp is not None and opp.starter:
        out["pitcher_name"] = opp.starter
        out["pitcher"] = fetch("pitcher", opp.starter, opp.player_info.get(opp.starter), opp)
        if out["pitcher"] is None:
            out["notes"].append(f"No pitch-location data for {opp.starter} yet.")
    else:
        out["notes"].append("Opposing starter not announced yet: the pitcher map appears once the probable is posted.")
    if out["batter"] and out["pitcher"]:
        bh = out["batter"].get("hand", "?")
        ph = out["pitcher"].get("hand", "?")
        out["notes"].append(f"{player} bats {_hand_word(bh)}; {out['pitcher_name']} throws {_hand_word(ph)}. The maps default to that split: use the toggles to compare.")
        out["default_split"] = {"batter": ph if ph in ("L", "R") else "all", "pitcher": (bh if bh in ("L", "R") else "all")}
    return out


def _hand_word(h: str) -> str:
    return {"L": "left-handed", "R": "right-handed", "S": "both ways (switch)"}.get(h, "n/a")
