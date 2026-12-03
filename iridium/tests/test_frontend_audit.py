"""The page audit of 3 December 2026: one check per defect it found. These read the shipped files; the browser walk in
docs/rollout-readiness.md is what showed each one on screen."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
JS = STATIC / "js"


def read(rel: str) -> str:
    return (STATIC / rel).read_text(encoding="utf-8")


def test_the_comparison_row_label_is_filled_in():
    """compare.js showed the row label "Edge (${PP})" word for word: a ${...} inside "..." is never filled in."""
    src = read("js/compare.js")
    assert "row(`Edge (${PP})`" in src and 'row("Edge (${PP})"' not in src


def test_a_desk_that_has_never_scanned_does_not_ask_for_a_board():
    src = read("js/core.js")
    body = src[src.index("export async function loadScan()"):src.index("export async function loadLedger")]
    assert "!S.status.last_scan" in body and "if (none)" in body


def test_the_load_guard_speaks_even_when_the_opening_mark_is_gone():
    src = read("js/loadguard.js")
    assert 'getElementById("page")' in src and "loadguard-reload" in src and "The desk did not finish loading" in src


def test_charts_no_longer_on_the_page_are_forgotten():
    assert "delete CHARTS[k]" in read("js/charts.js")


def test_one_glide_at_a_time_on_the_landing_page():
    src = read("js/landing.js")
    assert "mine !== glide" in src and '"wheel"' in src


def test_one_request_while_an_answer_is_on_the_way():
    assert "asking.has(key)" in read("js/pages/performance.js") and "ST.estimateAsking" in read("js/pages/settings.js")


def test_values_from_the_server_are_escaped_where_the_audit_found_them_raw():
    assert '${esc(p.tier)}' in read("js/pages/opportunities.js") and '${s.tier}' not in read("js/pages/markets.js")
    assert '${esc(b.bucket)}' in read("js/pages/autopsy.js") and '${esc(g.value)}' in read("js/features/props.js")


def test_the_two_navigation_landmarks_have_different_names_and_the_landing_page_can_be_shared():
    index, landing = read("index.html"), read("landing.html")
    assert index.count('aria-label="Primary"') == 1
    for tag in ('property="og:title"', 'property="og:description"', 'property="og:image"', 'name="twitter:card"'):
        assert tag in landing, tag
    assert 'rel="icon"' in read("sign-in.html")


def test_every_control_is_44px_on_a_touch_screen_and_dimmed_text_stays_readable():
    css = read("css/app.css")
    assert "@media (pointer:coarse){" in css and "min-height:44px" in css.split("@media (pointer:coarse){")[-1]
    assert ".league.off{opacity:.72}" in css


def test_every_status_label_has_a_plain_sentence():
    src = read("js/core.js")
    labels = re.search(r"export const ELIG_LABEL = \{([^}]*)\}", src).group(1)
    why = re.search(r"export const ELIG_WHY = \{([^}]*)\}", src).group(1)
    for key in re.findall(r"(\w+):", labels):
        assert re.search(rf"\b{key}:", why), key
