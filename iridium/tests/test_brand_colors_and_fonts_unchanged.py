"""
The brand lock: no colour and no font changes.

`brand_lock.json` was written from the committed tree before the desk upgrade (the generator read `git show HEAD:...`), so it
is what the app looked like, not what this branch made of it. The tests say:

  * every `@font-face` rule and every `:root` block in app.css is there word for word, and no other one was added;
  * the WebGL background (flow.js) is byte for byte the same file, with its two colour vectors, and the colour map in
    core.js (C) is the same object;
  * a line that is new in app.css, in a script or in the page shell brings no font family, no font face and no colour written
    as a number (#hex, rgb(), hsl()): a new rule is styled with the tokens and classes that already exist.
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
    assert FONT_FACE.findall(css) == SNAP["font_faces"]
    assert ROOT_BLOCK.findall(css) == SNAP["roots"]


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


def test_the_webgl_background_is_the_same_file():
    flow = text(STATIC / "js" / "flow.js")
    assert hashlib.sha256(flow.encode("utf-8")).hexdigest() == SNAP["flow_sha256"]
    assert "vec3(56.0, 221.0, 248.0)" in flow and "vec3(178.0, 154.0, 255.0)" in flow


def test_the_colour_map_the_charts_read_is_what_it_was():
    # core.js keeps the same colours as the stylesheet tokens in one object, C, for the charts and the canvas
    core = text(STATIC / "js" / "core.js")
    found = re.search(r"(?ms)^export const C = \{.*?\};", core)
    assert found and found.group(0) == SNAP["core_colour_map"]
    for pair in ('canvas: "#0A0D13"', 'panel: "#11161F"', 'line: "#395574"', 't1: "#F5F9FF"'):
        assert pair in SNAP["core_colour_map"], pair


def test_a_new_style_rule_brings_no_colour_and_no_font():
    added = new_lines(text(STATIC / "css" / "app.css"), SNAP["css_lines"])
    assert not offences(added), offences(added)[:8]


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
    assert not offences([(1, ".x{color:var(--t2);font:var(--fs-12)/1.4 var(--font);border:1px solid var(--line)}"),
                         (2, 'location.hash = "#/opportunities"; document.querySelector("#intro-sound")')])
