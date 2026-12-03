"""Fix 10 of the new-user round: the dashboard is told where support is, and only ever shows a safe link."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.newuser import support


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("DISCORD_URL", raising=False)
    monkeypatch.delenv("SUPPORT_NOTE", raising=False)
    return create_app(Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")).client()


def test_status_carries_the_beta_discord_and_an_honest_note(client):
    s = client.get("/api/status").json()["support"]
    assert s["discord"] == "https://discord.gg/vU9kkAEnsh"
    assert s["note"] == "A real person reads every message. Replies are not instant."
    assert s["email"] is True      # the support address is the default since 2 December 2026 (Aidan); CONTACT_EMAIL still overrides it


def test_the_note_promises_no_reply_time(client):
    note = client.get("/api/status").json()["support"]["note"].lower()
    for promise in ("within", "24 hours", "same day", "minutes", "instantly", "always"):
        assert promise not in note


def test_the_link_and_the_note_can_be_changed_in_the_env_file(client, monkeypatch):
    monkeypatch.setenv("DISCORD_URL", "https://discord.gg/another")
    monkeypatch.setenv("SUPPORT_NOTE", "Replies usually come the same evening.")
    s = client.get("/api/status").json()["support"]
    assert s == {"discord": "https://discord.gg/another", "note": "Replies usually come the same evening.", "email": True}


@pytest.mark.parametrize("off", ["off", "OFF", "none", "0", "false", "no"])
def test_the_link_can_be_switched_off(monkeypatch, off):
    monkeypatch.setenv("DISCORD_URL", off)
    assert support.discord_url() is None


@pytest.mark.parametrize("bad", ["http://discord.gg/x", "javascript:alert(1)", "discord.gg/x", 'https://x.example/"onmouseover="x', "https://x.example/<script>", "https://x.example/a b", "data:text/html,x"])
def test_only_a_plain_https_link_is_ever_shown(monkeypatch, bad):
    monkeypatch.setenv("DISCORD_URL", bad)
    assert support.discord_url() is None


def test_a_contact_address_is_reported_when_one_is_set(tmp_path, monkeypatch):
    monkeypatch.delenv("DISCORD_URL", raising=False)
    c = create_app(Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="", contact_email="beta@example.com")).client()
    assert c.get("/api/status").json()["support"]["email"] is True
