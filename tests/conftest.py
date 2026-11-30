"""
conftest.py - shared setup for all tests (pytest finds this file automatically).

Before EACH test, point the memory databases to a temporary folder, so
tests never touch your real users, conversations or settings.
"""

import pytest

from app import memory
from app.context import UserContext


@pytest.fixture(autouse=True)
def temporary_memory(tmp_path, monkeypatch):
    """Give every test its own empty memory.db and threads.db.

    tmp_path    -> a fresh temporary folder from pytest
    monkeypatch -> changes a value for this test only, then puts it back
    """
    monkeypatch.setattr(memory, "MEMORY_DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(memory, "THREADS_DB_PATH", tmp_path / "threads.db")
    monkeypatch.setattr(memory, "_checkpointer", None)  # forget the old connection
    yield


@pytest.fixture(autouse=True)
def stand_in_embeddings(tmp_path, monkeypatch):
    """A test never loads a real embedding model (it would be downloaded) and never writes into
    the real vector database: a stand-in turns words into numbers, in a temporary folder."""
    from radar import config as radar_config

    monkeypatch.setattr(radar_config, "EMBEDDINGS", "stand-in")
    monkeypatch.setattr(radar_config, "CASES_PATH", tmp_path / "alert_cases")
    yield


@pytest.fixture(autouse=True)
def guests_off_unless_a_test_switches_them_on(monkeypatch):
    """Every test starts with the guest entry OFF and its standard limits, whatever the .env file
    of this computer says. Found on the author's laptop on 2026-11-30: she had switched guests on,
    as the instructions said, and a test that read the real setting failed."""
    from radar import config

    monkeypatch.setattr(config, "GUESTS_ON", False)
    monkeypatch.setattr(config, "GUEST_LIMIT", 3)
    monkeypatch.setattr(config, "GUEST_IDLE_MINUTES", 20)


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch):
    """A test must NEVER send a trace to LangSmith, whatever the .env of this computer says.

    Without this, one run of the test suite would send thousands of scripted runs to the
    tracing service (found on 2026-11-27, when tracing was set up for the radar).
    """
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    yield


@pytest.fixture
def maria() -> UserContext:
    """A test user who exists in the temporary memory.db."""
    memory.create_user("maria", "Maria Keller", "secret123", "manager")
    return UserContext("maria", "Maria Keller", "manager", "balanced")
