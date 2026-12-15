"""Session Guard's screen offers every rule the engine has, posts only to routes that exist, and keeps the help line."""
import re
from pathlib import Path

from iridium.engine import guard

ROOT = Path(__file__).resolve().parents[1] / "dashboard"
JS = (ROOT / "static/js/pages/guard.js").read_text(encoding="utf-8")


def test_every_rule_and_setting_can_be_edited():
    assert all(f'${{row("{rule}"' in JS for rule in guard.RULES)
    assert all(re.search(rf"\b{k}\b", JS) for k in guard.DEFAULTS)


def test_every_route_it_calls_exists():
    server = (ROOT / "server.py").read_text(encoding="utf-8")
    routes = set(re.findall(r'"(/api/[a-z/]+)', JS))
    assert len(routes) >= 6 and all(f'"{r}"' in server for r in routes)


def test_forms_submit_and_the_help_line_is_there():
    forms = re.findall(r"<form[^>]*>", JS)
    assert len(forms) == 2 and all("data-submit=" in f for f in forms)
    assert 'href="tel:18004262537"' in JS


def test_the_bet_form_and_the_ticket_have_the_slots_it_fills():
    assert 'slot("logform.guard"' in (ROOT / "static/js/logform.js").read_text(encoding="utf-8")
    assert 'slot("ticket.foot"' in (ROOT / "static/js/features/ticket.js").read_text(encoding="utf-8")
