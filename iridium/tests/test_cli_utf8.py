import io
import sys

from iridium import cli


def test_utf8_when_piped_tolerates_stream_without_reconfigure(monkeypatch):
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    cli._utf8_when_piped()
    print("·")
    assert out.getvalue() == "·\n"
