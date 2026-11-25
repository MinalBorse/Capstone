# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Several tool calls of one reply run AT THE SAME TIME (the team's supervisor asks several specialists together). The store must open safely from many threads at once, also when it is an OLDER
store that still has to be given the claimed_at column: two threads used to both see the column missing, and the second one failed with 'duplicate column name' (found on 2026-11-25).
"""

import sqlite3
import threading

from radar import config, store


def test_many_threads_can_open_an_older_store_at_the_same_time(tmp_path, monkeypatch):
    path = tmp_path / "older_radar.db"
    monkeypatch.setattr(config, "RADAR_STORE_PATH", path)
    older = sqlite3.connect(
        path
    )  # an older store: the tables exist but they have no claimed_at column
    older.executescript(store.SCHEMA)
    older.commit()
    older.close()
    barrier, errors = threading.Barrier(8), []

    def open_it():
        try:
            barrier.wait()
            store._connect().close()
        except Exception as error:  # noqa: BLE001  (the test reports whatever went wrong)
            errors.append(repr(error))

    threads = [threading.Thread(target=open_it) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    con = sqlite3.connect(path)
    assert all(
        "claimed_at" in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for table in ("alerts", "chase_drafts")
    )
    con.close()


def test_a_failed_migration_that_is_not_a_duplicate_column_is_still_an_error(tmp_path, monkeypatch):
    path = tmp_path / "broken.db"
    monkeypatch.setattr(config, "RADAR_STORE_PATH", path)
    con = sqlite3.connect(path)
    con.executescript(store.SCHEMA)
    con.execute("DROP TABLE alerts")
    con.execute(
        "CREATE VIEW alerts AS SELECT 1 AS alert_id"
    )  # a view cannot take a new column: the ALTER fails for another reason
    con.commit()
    con.close()
    try:
        store._connect().close()
    except sqlite3.OperationalError as error:
        assert "duplicate column name" not in str(error)
    else:
        raise AssertionError("an ALTER that fails for another reason must not be hidden")
