"""Scan shows its own ring while it works, and never hands the pointer to the system's wait cursor."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "css" / "app.css").read_text(encoding="utf-8")


def test_the_busy_scan_button_draws_its_own_ring_and_keeps_the_plain_pointer():
    rules = re.findall(r'\.btn\.scan\[aria-busy="true"\][^{]*\{[^}]*\}', CSS)
    cursors = [m for r in rules for m in re.findall(r"cursor:(\w+)", r)]
    assert cursors and cursors[-1] == "default"           # the later rule wins over cursor:progress and the disabled button's cursor:wait
    ring = [r for r in rules if "::before" in r and "animation:scanring" in r]
    assert ring and "currentColor" in ring[0] and "@keyframes scanring{to{transform:rotate(360deg)}}" in CSS
