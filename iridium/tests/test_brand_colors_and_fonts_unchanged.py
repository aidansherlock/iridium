"""
The brand lock: no colour and no font changes.

`brand_lock.json` was written from the committed tree before the desk upgrade (the generator read `git show HEAD:...`), so it
is what the app looked like, not what this branch made of it. The tests say:

  * every `@font-face` rule and every `:root` block in app.css is there word for word, and no other one was added;
  * the WebGL background keeps the logo-glow colour vectors and the graphite base. Its file is not hashed: the smooth
    falloff and the context restore are a rendering repair, and a byte lock would freeze the broken edge. The colour map in
    core.js (C) is the same object;
  * a line that is new in app.css, in a script or in the page shell brings no font family, no font face and no colour written
    as a number (#hex, rgb(), hsl()): a new rule is styled with the tokens and classes that already exist.

One exception, at Aidan's word: the IRIDIUM word is set in Outfit, on the wordmark (2 December 2026). It was on the opening
reveal too, until the reveal became a video on 23 December 2026.
For six days navigation, page titles and section headings were in Outfit as well; Aidan took that back on 8 December 2026, and
they are IBM Plex Sans like everything else. The same day the rule that capitalised every label for the reader was removed:
a label is shown in the case it is written in.
A second exception, at Aidan's word (25 December 2026): the setup dialog ("Welcome to Iridium", and Settings, which is the
same dialog) has a face of its own, with its step titles bold. It was Outfit for an hour; he then asked for "a different font
for the screen that fits well with everything else", and it is Geist, from the file the desk already ships (`GEIST_SETUP`).
Exactly two stylesheet lines naming Outfit are let through, word for word (`OUTFIT_FACE`, `OUTFIT_MARK`), and the font file
is pinned by its hash. Nothing else may name the face: not another rule, not a script, not the page beyond its one preload line.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
SNAP = json.loads((Path(__file__).with_name("brand_lock.json")).read_text(encoding="utf-8"))

FONT_FACE = re.compile(r"@font-face\{[^}]*\}")
ROOT_BLOCK = re.compile(r"(?m)^:root\{.*?^\}|^:root\{[^\n]*\}$", re.S)
# a colour written as a number: #abc / #aabbcc / #aabbccdd, or a functional notation
RAW_COLOUR = re.compile(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(")
FONT_RULE = re.compile(r"@font-face|font-family\s*:|\bfont\s*:\s*[^;}]*[\"']")

# The exception. The word's rule carries the same shadow colour its old rule had; it is listed whole so no other line can borrow it.
OUTFIT_FACE = '@font-face{font-family:Outfit;font-weight:100 900;font-display:block;src:url(/static/fonts/outfit-variable.woff2) format("woff2")}'
OUTFIT_MARK = ".brand .wordmark,.gate .mark{font-family:Outfit,var(--font-ui);font-weight:520;letter-spacing:.13em}"
OUTFIT_PRELOAD = '<link rel="preload" href="/static/fonts/outfit-variable.woff2" as="font" type="font/woff2" crossorigin>'
OUTFIT_SHA256 = "d7340c446921781adfcf7c8fbffab32867904caa14cf6170533f5a58e2051e1b"   # Outfit[wght].woff2 as its authors publish it, 45,064 bytes
GEIST_SETUP = ".modal:has(>.setup-form),.modal:has(>.setup-form) :is(button,input,select,textarea){font-family:Geist,var(--font-ui)}"
ALLOWED = {OUTFIT_FACE, OUTFIT_MARK, GEIST_SETUP}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def digest(line: str) -> str:
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:16]


def new_lines(now: str, before: list) -> list:
    known = set(before)
    return [(i + 1, l) for i, l in enumerate(now.split("\n")) if l.strip() and digest(l) not in known]


def offences(lines: list) -> list:
    return [(n, l.strip()[:140]) for n, l in lines if RAW_COLOUR.search(l) or FONT_RULE.search(l)]


def test_every_font_face_and_root_block_is_word_for_word_what_it_was():
    css = text(STATIC / "css" / "app.css")
    faces = FONT_FACE.findall(css)
    assert faces.count(OUTFIT_FACE) == 1
    assert [f for f in faces if f != OUTFIT_FACE] == SNAP["font_faces"]
    assert ROOT_BLOCK.findall(css) == SNAP["roots"]


def test_the_one_exception_is_the_wordmark_in_outfit_and_nothing_else():
    css = text(STATIC / "css" / "app.css")
    assert "text-transform:capitalize" not in css                       # labels are shown as written (8 December 2026)
    naming = [l.strip() for l in css.split("\n") if "Outfit" in l and FONT_RULE.search(l)]
    assert sorted(naming) == sorted([OUTFIT_FACE, OUTFIT_MARK]), naming   # the face, and the one rule that uses it
    assert css.count(GEIST_SETUP) == 1                                   # the setup dialog's own face, and only there
    font = STATIC / "fonts" / "outfit-variable.woff2"
    assert hashlib.sha256(font.read_bytes()).hexdigest() == OUTFIT_SHA256   # the published file, not a subset or a rebuild
    assert text(STATIC / "fonts" / "LICENSE-outfit.txt").startswith("Copyright 2021 The Outfit Project Authors")
    page = text(STATIC / "index.html")
    assert [l.strip() for l in page.split("\n") if "outfit" in l.lower()] == [OUTFIT_PRELOAD]
    assert not [p.name for p in STATIC.rglob("*.js") if "outfit" in text(p).lower()]
    # the intro word left with the old intro (it is a video now, 23 December 2026); the rail's wordmark is the one rule that uses the face
    assert OUTFIT_MARK in css


def test_the_tokens_the_brief_names_are_in_the_locked_blocks():
    # the snapshot really holds the tokens it is meant to protect (a regex that matched nothing would lock nothing)
    roots = "\n".join(SNAP["roots"])
    for token in ("--bg0:#0A0D13", "--bg1:#11161F", "--bg2:#182030", "--bg3:#212B3D", "--t1:#F5F9FF", "--t2:#BBCADD", "--t3:#8FA7C4",
                  "--text-context:#A8C7E8", "--acc:#38DDF8", "--acc2:#B29AFF", "--acc3:#5C9DFF", "--volt:#C6F432", "--good:#3CE1AF",
                  "--bad:#FF7E97", "--warn:#FFD166", "--grad:", "--panel:", "--edge:", "--line:", "--line2:", "--font:", "--mono:",
                  "--fs-11:", "--fs-32:", "--caps:", "--tight:"):
        assert token in roots, token
    faces = "\n".join(SNAP["font_faces"])
    assert "geist-variable.woff2" in faces and "geist-mono-variable.woff2" in faces and '"ss09"' in faces


def test_the_webgl_background_keeps_the_logo_palette_and_a_smooth_falloff():
    # The committed shader cut each glow to zero at 72% of its radius (d < 0.72), which drew a hard edge. The file is allowed
    # to change so that edge can stay gone. The palette and the graphite base are still locked, and the hard cutoff must not return.
    flow = text(STATIC / "js" / "flow.js")
    assert "d < 0.72" not in flow and "smoothstep(0.55, 1.0, x)" in flow
    assert "vec3(34.0, 211.0, 238.0)" in flow and "vec3(96.0, 165.0, 250.0)" in flow and "vec3(167.0, 139.0, 250.0)" in flow
    assert "vec3(10.0, 13.0, 19.0)" in flow


def test_the_colour_map_the_charts_read_is_what_it_was():
    # core.js keeps the same colours as the stylesheet tokens in one object, C, for the charts and the canvas
    core = text(STATIC / "js" / "core.js")
    found = re.search(r"(?ms)^export const C = \{.*?\};", core)
    assert found and found.group(0) == SNAP["core_colour_map"]
    for pair in ('canvas: "#0A0D13"', 'panel: "#11161F"', 'line: "#395574"', 't1: "#F5F9FF"'):
        assert pair in SNAP["core_colour_map"], pair


# The ambient field used to fade with the keyword transparent, which is black at zero alpha and drew a dark lip.
# A new rule may name only these three glow channels, already the logo colours, including alpha 0. Any other colour is still an offence.
BRAND_GLOW = re.compile(r"rgba\((?:34,211,238|96,165,250|167,139,250),(?:0|[\d.]+)\)")


def test_a_new_style_rule_brings_no_colour_and_no_font():
    added = [(n, l) for n, l in new_lines(text(STATIC / "css" / "app.css"), SNAP["css_lines"]) if l.strip() not in ALLOWED]
    glow_kept = [(n, BRAND_GLOW.sub("var(--acc)", l)) for n, l in added]
    assert not offences(glow_kept), offences(glow_kept)[:8]


def test_a_new_line_of_script_or_markup_brings_no_colour_and_no_font():
    bad = []
    for path in sorted(list(STATIC.rglob("*.js")) + list(STATIC.rglob("*.html"))):
        rel = "iridium/dashboard/static/" + path.relative_to(STATIC).as_posix()
        added = new_lines(text(path), SNAP["code_lines"].get(rel, []))     # a file that was not there is new line by line
        bad += [(rel, n, l) for n, l in offences(added)]
    assert not bad, bad[:8]


def test_the_checks_do_catch_what_they_are_for():
    # the judge is judged: each kind of offence is seen, and the plain token use a new rule is allowed is not
    seen = offences([(1, ".x{color:#12AB9f}"), (2, ".x{background:rgba(0,0,0,.2)}"), (3, ".x{font-family:Arial}"), (4, "@font-face{src:url(a)}"),
                     (5, '.x{font:600 12px "Inter"}'), (6, "el.style.color = 'hsl(10 20% 30%)';")])
    assert [n for n, _ in seen] == [1, 2, 3, 4, 5, 6]
    # the exception is three whole lines: the same face on any other rule is still an offence, and is not on the list
    near = ".brand .wordmark{font-family:Outfit,var(--font)}"
    assert offences([(1, near)]) and near not in ALLOWED and all(offences([(1, l)]) for l in ALLOWED)
    assert not offences([(1, ".x{color:var(--t2);font:var(--fs-12)/1.4 var(--font);border:1px solid var(--line)}"),
                         (2, 'location.hash = "#/opportunities"; document.querySelector("#intro-sound")')])
