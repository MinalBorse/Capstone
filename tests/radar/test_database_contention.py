# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Found on the author's Windows machine, in the third chaos run (2026-11-25): three people acting in the same second gave the admin a RED ERROR BOX
("database is locked") and the new person was never saved.

Cause (reproduced here): my start-up recovery had been changed to run on EVERY opening of the store, and it did UPDATE statements. In SQLite even an
UPDATE that changes no rows takes the write lock, so plain reading started to behave like writing, and several sessions queued behind each other
for longer than SQLite's default five-second wait. The fixes: opening a store changes nothing unless there is something to change; the user
database does the same; both wait up to 30 seconds for a busy database, as a busy disk needs.
"""

import re
import sqlite3
import threading
import time

from app import memory
from radar import store

DML = re.compile(
    r"^\s*(BEGIN|UPDATE|INSERT|DELETE|ALTER|DROP|REPLACE)", re.IGNORECASE
)  # real writes (a CREATE ... IF NOT EXISTS on an existing table takes no lock)


def watch_connections(monkeypatch, timeout=None):
    """Record every statement and every `timeout` that the two modules use when they open a database."""
    statements, timeouts, original = [], [], sqlite3.connect

    def spying_connect(*args, **kwargs):
        timeouts.append(kwargs.get("timeout"))
        if timeout is not None:
            kwargs["timeout"] = timeout
        connection = original(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(sqlite3, "connect", spying_connect)
    return statements, timeouts


def test_opening_the_store_again_changes_nothing_when_there_is_nothing_to_recover(monkeypatch):
    store.list_alerts()  # the first opening may create the tables
    statements, _ = watch_connections(monkeypatch)
    store.list_alerts()
    writes = [s for s in statements if DML.match(s)]
    assert writes == [], f"a plain read took the write lock: {writes[:3]}"


def test_a_reader_is_not_blocked_while_someone_else_is_writing_to_the_store(monkeypatch, tmp_path):
    from radar import config

    store.list_alerts()
    writer = sqlite3.connect(str(config.RADAR_STORE_PATH))
    writer.execute("BEGIN IMMEDIATE")  # someone else holds the write lock for a while
    try:
        watch_connections(
            monkeypatch, timeout=0.3
        )  # a short patience, like a busy disk with many people waiting
        assert store.list_alerts() == []  # reading must still work
        assert store.get_profile("nobody") is None
    finally:
        writer.rollback()
        writer.close()


def test_the_store_and_the_user_database_wait_up_to_thirty_seconds_for_a_busy_database(monkeypatch):
    _, timeouts = watch_connections(monkeypatch)
    store.list_alerts()
    memory.count_users()
    assert timeouts and all(t is not None and t >= 30 for t in timeouts), timeouts


def test_opening_the_user_database_again_changes_nothing_when_only_reading(monkeypatch):
    memory.count_users()
    statements, _ = watch_connections(monkeypatch)
    memory.count_users()
    writes = [s for s in statements if DML.match(s)]
    assert writes == [], f"reading the users took the write lock: {writes[:3]}"


def test_reading_the_users_is_not_blocked_while_someone_is_adding_a_person(monkeypatch):
    memory.count_users()
    writer = sqlite3.connect(str(memory.MEMORY_DB_PATH))
    writer.execute("BEGIN IMMEDIATE")
    try:
        watch_connections(monkeypatch, timeout=0.3)
        assert memory.count_users() == 0
    finally:
        writer.rollback()
        writer.close()


def test_three_people_using_the_stores_at_once_with_a_short_patience_all_succeed(monkeypatch):
    """The burst from the chaos run: an approval, a what-if, a new person, all in the same second, on a busy disk."""
    store.list_alerts()
    memory.count_users()
    watch_connections(
        monkeypatch, timeout=5.0
    )  # still far less patience than the app's 30 seconds, but enough for a loaded laptop running tests in parallel
    errors = []

    def maria():  # approving: many small writes
        for number in range(25):
            store.log_event("maria", "chase email approved", f"draft {number}")
            time.sleep(
                0.005
            )  # a person approving is not a tight loop; one that never pauses can starve the other writer (found on a Windows laptop)

    def lena():  # calculating a what-if: many reads
        for _ in range(60):
            store.list_alerts()
            store.get_profile("lena")
            store.list_outbox()

    def admin():  # adding people: the user database and the store
        for number in range(4):
            memory.create_user(f"person{number}", "Person", "SecretPass123", "manager")
            store.set_profile(f"person{number}", "Purchasing", "manager")
            memory.count_users()

    def guarded(function):
        def run():
            try:
                function()
            except Exception as error:  # noqa: BLE001
                errors.append(f"{function.__name__}: {type(error).__name__}: {error}")

        return run

    threads = [threading.Thread(target=guarded(f)) for f in (maria, lena, admin)]
    started = time.time()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert errors == [], errors
    assert memory.count_users() == 4 and time.time() - started < 60


def test_a_writer_waits_for_a_busy_database_instead_of_failing():
    """Deterministic: someone holds the write lock for about 0.6 seconds, and a writer using the app's own patience gets through AFTER it."""
    from radar import config

    store.list_alerts()
    holding, release = threading.Event(), threading.Event()

    def hold_the_lock():
        connection = sqlite3.connect(str(config.RADAR_STORE_PATH))
        connection.execute("BEGIN IMMEDIATE")
        holding.set()
        release.wait(timeout=0.6)
        connection.rollback()
        connection.close()

    holder = threading.Thread(target=hold_the_lock)
    holder.start()
    assert holding.wait(timeout=5)
    started = time.time()
    store.log_event(
        "maria", "chase email approved", "written while the database was busy"
    )  # must wait, not raise
    waited = time.time() - started
    holder.join(timeout=5)
    assert waited >= 0.3, f"it did not wait for the lock ({waited:.2f} s)"
    assert any(e["detail"] == "written while the database was busy" for e in store.audit_events())
