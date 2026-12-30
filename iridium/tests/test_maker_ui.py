"""The maker desk and execution autopsy screens: that they are wired in, say what they must say, and say nothing they must not.
(What they look like is checked in a browser; this pins the words and the wiring.)"""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
MAKER, PAGE = STATIC / "js" / "features" / "makerdesk.js", STATIC / "js" / "pages" / "autopsy.js"
CARD = STATIC / "js" / "pages" / "reportcard.js"


def text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_the_two_new_files_are_switched_on():
    assert 'import "./makerdesk.js";' in text(STATIC / "js" / "features" / "index.js")
    app = text(STATIC / "js" / "app.js")
    # Title case on these page names is Aidan's instruction of 30 December 2026 (they were sentence case before).
    assert 'from "./pages/autopsy.js"' in app and 'autopsy: "Execution Review"' in app and "renderAutopsy(root)" in app
    assert 'autopsy: "Execution Review"' in text(STATIC / "js" / "cmdk.js")              # the command menu lists it too
    assert 'slot("lens.receipt", p)' in text(STATIC / "js" / "lens.js")                   # the plan sits inside the Price details receipt
    assert "Maker desk and execution autopsy" in text(STATIC / "css" / "app.css")         # its styles are under their own heading


@pytest.mark.parametrize("label", ["Maker limit plan", "Target maker bid", "Maker EV", "Fee saved vs taker", "Cancel trigger", "Cancel if Pinnacle drops below",
                                   "Arm cancel guard", "Settlement rules check", "Active cancel guards", "SAFE", "CANCEL NOW", "STALE REF", "TIPOFF SOON", "Filled", "Cancelled",
                                   "/api/maker-guards"])
def test_the_receipt_and_the_guard_panel_carry_their_labels(label):
    assert label in text(MAKER)


@pytest.mark.parametrize("label", ["Load demo autopsy (Sample data)", "DEMO DATA", "Total fills", "Taker fees paid", "Maker counterfactual savings", "Picked-Off / Post-tipoff fills",
                                   "Combo (KXMVE) Share", "Fee tax & early exits", "Combos vs straight & price-bucket calibration", "Fee-adj breakeven", "Actual win %", "95% CI",
                                   "Settlement anomalies", "Pinnacle CLV & pick-off log", "Unknown", "/api/autopsy/import", "/api/autopsy/demo"])
def test_the_autopsy_page_carries_its_labels(label):
    assert label in text(PAGE)


@pytest.mark.parametrize("label", ["Report card", "Kalshi cash check", "Matches your cash record", "What cost you most", "Where the money went", "Your price against the close", "Venue close", "Pinnacle close",
                                   "Luck or edge", "Hindsight", "How many bets until we know", "Get results", "Delete history", "Only market names are sent.", "This cannot be undone."])
def test_the_report_card_carries_its_labels(label):
    assert label in text(CARD)


def test_numbers_come_from_the_server_never_from_the_page():
    """The page formats what the API sent. It holds no fee rate and no probability arithmetic of its own."""
    for p in (MAKER, PAGE, CARD):
        src = text(p)
        assert not re.search(r"0\.0175|0\.07\b|Math\.ceil", src), p.name


def test_no_hype_and_no_em_dash_in_the_new_screens():
    for p in (MAKER, PAGE, CARD):
        src = text(p)
        assert "—" not in src and "–" not in src, p.name
        assert not re.search(r"\b(guaranteed|sharp money|verified picks|winning|winners?|profitable|beat the book|lock)\b", src, re.I), p.name


def test_the_disclaimers_are_on_screen():
    assert "disclaimer" in text(MAKER)                                                    # each settlement warning shows the one the server sent
    assert "tax_breakeven" in text(MAKER) and ".note" in text(MAKER)                      # the tax line prints the server's own wording
    assert "Read on this computer" in text(PAGE)


def test_the_guard_holder_takes_no_cell_on_home_while_no_guard_is_armed():
    # Home is a four-column grid and the holder is its first child. Empty, it took the first cell and pushed the four cards
    # along by one, the last onto a row of its own. It spans the grid when it has guards and takes no cell when it has none.
    css = text(STATIC / "css" / "app.css")
    assert ".home>[data-mk-panel]{grid-column:1/-1}" in css and ".home>[data-mk-panel]:empty{display:none}" in css
    maker = text(MAKER)
    assert 'addSlot("home.top", () => guardsSlot());' in maker                             # the holder this rule is for
    assert '<div data-mk-panel="${empty ? "empty" : ""}">${guardsPanel({empty})}</div>' in maker   # nothing between the tags, so :empty can match
