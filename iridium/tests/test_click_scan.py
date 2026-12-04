"""The clicks a full click-through found unanimated: they cross-fade like a tab, and a disclosure unfolds."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
read = lambda p: (STATIC / p).read_text(encoding="utf-8")


def test_the_clicks_the_full_scan_found_unanimated_now_cross_fade_or_unfold():
    core, settings, motion = read("js/core.js"), read("js/pages/settings.js"), read("js/motion.js")
    for control in (".rowbtn", ".copybtn", "tr[data-act]", '[data-act="since.dismiss"]', '[data-act="dock.remove"]', '[data-act="st.all"]'):
        assert control in core, control
    assert 'if (evName === "change" && el.matches("select")) shift(run); else run();' in core            # a list inside a dialog too
    assert "export const shiftRun = run => shift(run);" in core and "shiftRun(() => edit(ev))" in settings   # Settings ticks, choices and lists
    assert 'e.target.closest("summary")?.parentElement' in motion                                         # a "more" section unfolds on a click
