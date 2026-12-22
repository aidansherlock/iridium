"""
The declutter pass of 22 December 2026: layout, navigation and wording. No colour, font, animation or calculation changed.
These are static checks on the files the browser is served; the rendered checks are in docs/qa/declutter/check.mjs.
"""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"


def read(rel: str) -> str:
    return (STATIC / rel).read_text(encoding="utf-8")


def test_price_ruler_labels_each_have_their_own_lane():
    # Quote 63.7c and no-vig 63.9% used to share one height and print over each other. A label's height now comes from
    # its place in the list, never from how far apart the prices are, and the mark's x is still the price itself.
    lens = read("js/lens.js")
    assert "ly = 12 + 16 * i" in lens and "marks.map(mark)" in lens
    assert "same ? 14 : 30" not in lens
    assert 'x1="${x.toFixed(1)}"' in lens and "const x = X(c)" in lens      # the mark is drawn at the value
    assert "y + 32" not in lens                                             # no text below the viewBox any more
    css = read("css/app.css")
    assert "@container (max-width:26rem){.ruler svg .k,.ruler svg .kd{display:none}}" in css   # narrow: the legend carries the figures
