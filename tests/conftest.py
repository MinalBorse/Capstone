"""
conftest.py - shared setup for all tests (pytest finds this file automatically).

1. Before any test runs, make sure the practice company database exists.
2. Before EACH test, point the memory databases to a temporary folder, so
   tests never touch your real users, conversations or settings.
"""

import runpy
from pathlib import Path

import pytest

from app import memory
from app.config import DB_PATH
from app.context import UserContext

SEED_SCRIPT = Path(__file__).resolve().parent.parent / "data" / "seed_mini.py"


@pytest.fixture(scope="session", autouse=True)
def practice_database():
    """Create the company database once per test run, if it does not exist yet."""
    if not DB_PATH.exists():
        runpy.run_path(str(SEED_SCRIPT), run_name="__main__")
    yield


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


@pytest.fixture
def maria() -> UserContext:
    """A test user who exists in the temporary memory.db."""
    memory.create_user("maria", "Maria Keller", "secret123", "manager")
    return UserContext("maria", "Maria Keller", "manager", "balanced")
