"""Shared test setup. No test may write into the real data folder: the on-disk source cache goes to tmp_path."""
import pytest

from iridium.data import licensed


@pytest.fixture(autouse=True)
def private_source_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(licensed, "cache_dir", lambda: tmp_path / "sources")


@pytest.fixture(autouse=True)
def release_licence_mode(monkeypatch):
    """Tests run as a release does (commercial), whatever the developer's own .env says. A test that wants the owner's
    mode asks for it by name: Settings(license_mode="personal")."""
    monkeypatch.setenv("LICENSE_MODE", "commercial")
