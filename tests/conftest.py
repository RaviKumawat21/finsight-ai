"""Test setup: isolated SQLite database and data folder, no Azure calls."""

import pytest


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    # Empty Azure settings make the app skip the startup index check.
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "")
    monkeypatch.setenv("AZURE_SEARCH_API_KEY", "")

    from core.config import get_settings
    from database import db

    for cached in (get_settings, db.get_engine, db._session_factory):
        cached.cache_clear()
    db.init_db()
    yield tmp_path
    db.get_engine().dispose()
    for cached in (get_settings, db.get_engine, db._session_factory):
        cached.cache_clear()
