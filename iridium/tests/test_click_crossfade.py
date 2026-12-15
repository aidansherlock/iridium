"""A click on a tab, a filter, a list choice or a table row cross-fades what it changes; the keyboard and dialogs stay instant."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
read = lambda p: (STATIC / p).read_text(encoding="utf-8")


def test_clicks_cross_fade_and_the_keyboard_does_not():
    core, app, motion = read("js/core.js"), read("js/app.js"), read("js/motion.js")
    for control in ('[role="tab"]', ".seg button", ".subtabs button", "tr.clickable", "button.chip"):
        assert control in core, control
    assert "ev.detail > 0" in core and 'el.matches("select")' in core
    assert "setShift(swapClick)" in app and "export function swapClick(run)" in motion


def test_a_click_that_also_changes_the_address_fades_once_and_a_slow_answer_is_not_waited_on_for_long():
    motion = read("js/motion.js")
    assert "if (vt && fresh) { draw(); return; }" in motion
    assert "const HOLD = 350;" in motion and "Promise.race([Promise.resolve(run()), new Promise(r => setTimeout(r, HOLD))])" in motion


def test_the_fade_is_short():
    assert "::view-transition-old(root),::view-transition-new(root){animation-duration:180ms;animation-timing-function:ease-out}" in read("css/app.css")


def test_the_journal_calendar_brings_its_days_in_with_their_figures_already_right():
    motion, journal, app = read("js/motion.js"), read("js/pages/journal.js"), read("js/app.js")
    assert "export function popDays(root, key)" in motion
    assert "if (!live()) return;" in motion.split("export function popDays")[1].split("export function")[0]      # Motion reduced: the days are simply there
    assert "textContent" not in motion.split("export function popDays")[1].split("// ----")[0]      # 15 December 2026: no figure counts up from zero, so no wrong figure is ever on screen
    assert "popDays(root, `${J.range}|${J.year}|${J.month}`);" in journal
    assert 'if (page !== "journal") popDays(null);' in app
