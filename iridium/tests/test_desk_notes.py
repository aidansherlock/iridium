"""Owner's desk notes of 3 December 2026: the selection chip, the Scan button, the edge ring, the venue scope bar, the intro."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
read = lambda p: (STATIC / p).read_text(encoding="utf-8")


def test_selection_chip_is_four_tabs_without_the_game_code():
    app = read("js/app.js")
    assert 'class="fs"' not in app and 'class="fl"' not in app
    assert 'aria-label="Selection in focus: ${esc(f.label)}, ${esc(f.sub)}"' in app      # the name is still spoken and in the tooltip
    assert "focus.clear" not in read("js/app.js")      # no close button on the bar: it shows the four tabs only
    assert "header.top .selchip{max-width:none;flex:none;justify-content:center" in read("css/app.css")


def test_scan_button_is_centred_and_larger_on_a_desk():
    css = read("css/app.css")
    assert ".btn.scan{display:inline-flex;align-items:center;justify-content:center;gap:8px}" in css
    assert "@media (min-width:761px){ .btn.scan{min-width:108px;padding:11px 24px;font-size:var(--fs-14)} }" in css


def test_edge_ring_follows_the_cards_own_corner_and_no_light_chases_the_pointer_round_it():
    css = read("css/app.css")
    assert ".hcard::before,.hact::before,.hlist::before,.game::before,.card:not(.flush)::before{inset:-1px}" in css
    motion, core = read("js/motion.js"), read("js/core.js")      # 15 December 2026: no 3D tilt, no spot of light in a button, no ring that follows the pointer
    assert ".lit::after" not in css and "--bx" not in css + motion and "--mx" not in css + core and "perspective(" not in motion


def test_venue_scope_bar_has_no_label_and_keeps_its_name_for_screen_readers():
    opp = read("js/pages/opportunities.js")
    assert ">Venue Scope</span>" not in opp and 'role="group" aria-label="Venue scope">' in opp


def test_intro_has_no_sound_button_and_settings_no_longer_offers_one():
    # the intro is Aidan's video since 23 December 2026 (his word, relayed): one <video>, one Skip, no inline script, and the old mark, word and cue are gone
    page, play = read("index.html"), read("js/introplay.js")
    assert "intro-sound" not in page and 'id="intro-skip"' in page and 'id="intro-video"' in page and "playsinline" in page
    assert page.count("<script>") == 0 and '<script src="/static/js/introplay.js"></script>' in page
    assert 'class="word"' not in page and "intro-telemetry" not in page and "intro-cue" not in play
    assert not (STATIC / "audio").exists() and (STATIC / "video" / "intro.mp4").stat().st_size == 987261
    # the web demo asks for more: it sets a flag, and a refusal then waits for one press instead of playing muted. Off unless set.
    assert "window.irIntroWaitsForSound === true" in play and "irIntroWaitsForSound" not in page
    # sound is the browser's call: play is asked for as the file is, and a refusal plays it muted; nothing fakes a click
    assert "v.muted = true" in play and ".click()" not in play and "autoplay" not in page
    # it always leaves: its end, an error, Skip, Escape, a slow start and a hard stop all go through one end()
    for way in ('"ended", end', '"error", end', '"click", end', '"Escape"', "SLOW", "HARD"):
        assert way in play, way
    assert "sessionStorage.setItem(KEY" in play and 'prefs.intro === "off" || reduced || seen' in play      # once per tab; never under reduced motion
    assert "Intro Audio" not in read("js/pages/settings.js") and "Play On Launch" not in read("js/pages/settings.js")   # removed at Aidan's word, 14 December 2026: the cue stays off
