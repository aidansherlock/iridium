"""Phase 1 judge: name matching gives the same answer on every run, and the right one.

The adversarial set below is run in a fresh interpreter for PYTHONHASHSEED 0..20. Every seed must print the same JSON,
and that JSON must equal EXPECTED. On the code before this phase the set had 1 seed-dependent answer and 14 wrong ones
(shared cities binding the wrong team, "Ohio St." missing "Ohio State Buckeyes", Will Smith = Will Smith Jr.).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCRIPT = r'''
import json
from iridium.data import names as nm
from iridium.data import players as pl
ct, bm = nm.contains_team, nm.best_match
out = {
 "ct": [ct(text, team) for text, team in [
    ("Los Angeles Clippers vs Phoenix Suns", "Los Angeles Lakers"), ("Los Angeles D", "Los Angeles Dodgers"), ("Los Angeles Dodgers vs San Diego Padres", "Los Angeles Angels"),
    ("New York Giants vs Dallas Cowboys", "New York Jets"), ("Chicago White Sox vs Detroit Tigers", "Chicago Cubs"), ("Los Angeles Chargers vs Denver Broncos", "Los Angeles Rams"),
    ("Manchester United vs Arsenal", "Manchester City"), ("New York Yankees vs Boston Red Sox", "New York Mets"),
    ("Ohio St. vs Michigan", "Ohio State Buckeyes"), ("Ohio vs Akron", "Ohio State Buckeyes"), ("Ohio State vs Michigan", "Ohio Bobcats"),
    ("North Carolina State vs Duke", "North Carolina Tar Heels"), ("North Carolina vs Duke", "North Carolina Tar Heels"),
    ("PSG", "Stade Brest"), ("PSG vs Lyon", "Paris Saint-Germain"), ("Stars", "St Louis Blues"), ("Stars vs Blues", "Dallas Stars"),
    ("Lightning", "Montreal Canadiens"), ("Lightning", "Tampa Bay Lightning"),
    ("Yankees vs Red Sox", "Boston Red Sox"), ("Kansas City vs Buffalo", "Kansas City Chiefs"), ("Man City vs Arsenal", "Manchester City"),
    ("Man Utd vs Arsenal", "Manchester United"), ("Man Utd vs Arsenal", "Manchester City")]],
 "bm": [bm(name, cands) for name, cands in [
    ("Los Angeles", ["Los Angeles Lakers", "Los Angeles Clippers"]), ("New York", ["New York Jets", "New York Giants"]), ("Chicago", ["Chicago Cubs", "Chicago White Sox"]),
    ("Manchester", ["Manchester City", "Manchester United"]), ("Ohio St.", ["Ohio State Buckeyes", "Ohio Bobcats"]), ("Clippers", ["Los Angeles Lakers", "Los Angeles Clippers"]),
    ("Man City", ["Manchester City", "Manchester United"]), ("Boston Red Sox", ["New York Yankees", "Boston Red Sox"])]],
 "same": [pl.same_player(a, b) for a, b in [("Will Smith", "Will Smith Jr."), ("Smith", "Will Smith"), ("Ronald Acuña Jr.", "Ronald Acuna Jr."), ("Jaime Jaquez Jr", "Jaime Jaquez Jr."),
                                            ("Connor Murphy", "Connor McDavid")]],
 "match": [list(pl.match_player(name, roster)) for name, roster in [
    ("Smith", ["Will Smith", "Tyreek Hill"]), ("Smith", ["Will Smith", "Alex Smith"]), ("Will Smith", ["Will Smith Jr.", "Will Smith"]), ("Will Smith", ["Will Smith Jr.", "Tyreek Hill"]),
    ("Will Smith Sr.", ["Will Smith Jr."]), ("Connor Murphy", ["Connor McDavid", "Leon Draisaitl"]), ("Devon Ruiz", ["Devon Levi"]), ("P. Mahomes", ["Patrick Mahomes", "Travis Kelce"]),
    ("Ronald Acuña Jr.", ["Ronald Acuna Jr."])]],
 "normalize": [nm.normalize("Ronald Acuña Jr."), nm.normalize("Montréal Canadiens"), nm.normalize("St. Louis Blues")],
}
print(json.dumps(out, sort_keys=True))
'''

EXPECTED = {
    "ct": [False, False, False, False, False, False, False, False,
           True, False, False, False, True,
           False, True, False, True, False, True,
           True, True, True, True, False],
    "bm": [None, None, None, None, "Ohio State Buckeyes", "Los Angeles Clippers", "Manchester City", "Boston Red Sox"],
    "same": [False, False, True, True, False],
    "match": [["Will Smith", "context"], [None, "ambiguous"], ["Will Smith", "exact"], ["Will Smith Jr.", "context"], [None, "unmatched"], [None, "unmatched"], [None, "unmatched"],
              ["Patrick Mahomes", "context"], ["Ronald Acuna Jr.", "normalised"]],
    "normalize": ["ronald acuna jr", "montreal canadiens", "st louis blues"],
}


def run(seed: int) -> str:
    r = subprocess.run([sys.executable, "-c", SCRIPT], env={**os.environ, "PYTHONHASHSEED": str(seed), "PYTHONIOENCODING": "utf-8"}, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr[-1500:]
    return r.stdout.strip()


def test_the_adversarial_set_is_identical_on_every_hash_seed_and_correct():
    outs = {seed: run(seed) for seed in range(21)}
    assert len(set(outs.values())) == 1, {s: o for s, o in outs.items() if o != outs[0]}
    got = json.loads(outs[0])
    for key, want in EXPECTED.items():
        assert got[key] == want, (key, [(i, g, w) for i, (g, w) in enumerate(zip(got[key], want)) if g != w])


def test_kalshi_city_only_label_is_an_ambiguous_side_not_the_home_team():
    from iridium.data.kalshi import Kalshi
    m = {"ticker": "KXNBAGAME-26NOV22LALLAC-LA", "event_ticker": "KXNBAGAME-26NOV22LALLAC", "title": "Lakers vs Clippers", "yes_sub_title": "Los Angeles", "yes_ask_dollars": "0.55", "no_ask_dollars": "0.47"}
    assert Kalshi(http=object()).find_game("Los Angeles Lakers", "Los Angeles Clippers", [m]) == []      # a city both teams share never labels a side
