"""
tests/radar/conftest.py - shared setup for the radar tests.

The parent tests/conftest.py still applies (it gives every test its own temporary memory).
Here we add: the e-bike data (created once if missing), cleaned tables, and a temporary radar store.
"""

import pytest

from datasets.ebike.generate import PROJECT_ROOT, write_dataset
from radar import config, db, detectors


@pytest.fixture(scope="session")
def ebike_dev_path():
    """Make sure data/ebike_dev.duckdb exists (the generator is fast and repeatable)."""
    path = config.DATA_DIR / "ebike_dev.duckdb"
    if not path.exists():
        write_dataset("dev", 42, config.DATA_DIR, PROJECT_ROOT / "datasets" / "ebike")
    return path


@pytest.fixture(scope="session")
def raw_tables(ebike_dev_path):
    """The tables exactly as stored (with the duplicate rows still in)."""
    return db.load_tables(ebike_dev_path)


@pytest.fixture(scope="session")
def tables(raw_tables):
    """The cleaned tables the detectors work on."""
    return detectors.prepare(raw_tables)


@pytest.fixture(autouse=True)
def radar_store_in_tmp(tmp_path, monkeypatch):
    """Every test gets its own empty radar.db, so tests never touch real alerts or emails."""
    monkeypatch.setattr(config, "RADAR_STORE_PATH", tmp_path / "radar.db")


@pytest.fixture(autouse=True)
def radar_db_is_dev(ebike_dev_path, monkeypatch):
    """Point the radar at the dev database for every test."""
    monkeypatch.setattr(config, "EBIKE_DB_PATH", ebike_dev_path)
