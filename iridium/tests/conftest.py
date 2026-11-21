"""Shared test setup. No test may write into the real data folder: the on-disk source cache goes to tmp_path."""
import pytest

from iridium.data import licensed


@pytest.fixture(autouse=True)
def private_source_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(licensed, "cache_dir", lambda: tmp_path / "sources")
