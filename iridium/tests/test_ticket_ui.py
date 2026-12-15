"""The ticket's forms go through the desk's submit hook. As click actions they ran on a press anywhere inside and on a space typed in a field."""
import re
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / "dashboard/static/js/features/ticket.js").read_text(encoding="utf-8")


def test_both_forms_use_the_submit_hook():
    forms = re.findall(r"<form[^>]*>", JS)
    assert len(forms) == 2 and all("data-submit=" in f and "${act(" not in f for f in forms)
