# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/store.py - the radar's own records, in one small SQLite file.

FOUR TABLES
    alerts          every alert the rules raised, with its status
    outbox          every alert email that was actually sent (or would be sent)
    user_profiles   which department and role each user has (for the radar pages)
    audit_log       who did what and when: approvals, rejections, blocked actions

WHY A SEPARATE FILE FROM app/memory.py?
    memory.py already owns users, chats and preferences. The radar adds its own
    tables in its own file (data/radar.db), so the Sprint 3 code is not touched.
    This follows the course's two-database idea (Sprint 3, Part 4): one store
    that YOU control, next to the checkpointer's one.

EMAILS ARE A DRY RUN
    send_email() writes to the outbox table. No real email leaves your computer
    unless you also set the SMTP variables (see send_email below). This keeps the
    demo safe: nobody gets spam while you test.
"""

import json  # to store dictionaries as text
import os  # environment variables
import smtplib  # sending real email (only if you configure it)
import sqlite3  # the small database that ships with Python
from datetime import datetime  # timestamps
from email.message import EmailMessage  # to build an email

from radar import (
    config,  # for the store path (tests change it)
    privacy,  # personal data is hidden before anything typed is stored
)


def _connect() -> sqlite3.Connection:
    """Open the store and make sure the tables exist."""
    config.RADAR_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)  # the folder must exist
    con = sqlite3.connect(config.RADAR_STORE_PATH)  # open (or create) the file
    con.row_factory = sqlite3.Row  # rows behave like dictionaries
    con.executescript("""
        CREATE TABLE IF NOT EXISTS alerts (
            alert_id TEXT PRIMARY KEY, department TEXT, severity TEXT, status TEXT, created TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS outbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT, to_addr TEXT, subject TEXT, body TEXT,
            approved_by TEXT, sent_at TEXT, mode TEXT);
        CREATE TABLE IF NOT EXISTS user_profiles (
            user_id TEXT PRIMARY KEY, department TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS mappings (
            signature TEXT PRIMARY KEY, mapping TEXT, approved_by TEXT, approved_at TEXT, uses INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS chase_drafts (
            draft_id TEXT PRIMARY KEY, vendor_id TEXT, as_of TEXT, subject TEXT, body TEXT, orders INTEGER, status TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS vendor_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, vendor_id TEXT, note TEXT, author TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, thread_id TEXT, question TEXT, answer TEXT, rating TEXT, comment TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user_id TEXT, action TEXT, detail TEXT);
    """)  # IF NOT EXISTS: safe to run every time
    path = str(config.RADAR_STORE_PATH)
    if (
        path not in _RECOVERED
    ):  # once per store file per program start: only THIS program can be sending right now
        _RECOVERED.add(path)
        _recover(con)
    return con


_RECOVERED: set[str] = set()


def _recover(con: sqlite3.Connection) -> None:
    """An item left 'sending' by a program that died mid-send is not stuck for ever. If its e-mail is in the outbox it was sent, otherwise
    it goes back to 'approved' so a person can try again."""
    for table, key in (("chase_drafts", "draft_id"), ("alerts", "alert_id")):
        con.execute(
            f"UPDATE {table} SET status = 'sent' WHERE status = 'sending' AND {key} IN (SELECT alert_id FROM outbox)"
        )  # noqa: S608  (fixed names)
        con.execute(f"UPDATE {table} SET status = 'approved' WHERE status = 'sending'")  # noqa: S608  (fixed names)
    con.commit()


def recover_interrupted_sends() -> None:
    """Run the recovery now (it also runs by itself the first time the store is opened after a start)."""
    con = _connect()
    _recover(con)
    con.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")  # e.g. 2026-11-21T15:30:00


# ---------------------------------------------------------------------------
# alerts
# ---------------------------------------------------------------------------
def save_alerts(alerts: list) -> int:
    """Store alerts (Alert objects). An alert that already exists is left as it is. Returns how many are new."""
    con = _connect()
    new = 0
    for alert in alerts:  # every alert
        cursor = con.execute(
            # ? = safe placeholders, never f-strings
            "INSERT OR IGNORE INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
            (
                alert.alert_id,
                alert.department,
                alert.severity,
                alert.status,
                _now(),
                alert.model_dump_json(),
            ),
        )
        new += cursor.rowcount  # 1 if inserted, 0 if it was already there
    con.commit()
    con.close()
    return new


def list_alerts(department: str | None = None, status: str | None = None) -> list[dict]:
    """Alerts, newest first. department=None means all departments (admins only)."""
    sql, params = (
        "SELECT body, status FROM alerts WHERE 1=1",
        [],
    )  # 1=1 lets us add AND clauses simply
    if department and department != "All":
        sql += " AND department = ?"
        params.append(department)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created DESC, alert_id DESC"
    con = _connect()
    rows = con.execute(sql, params).fetchall()
    con.close()
    result = []
    for row in rows:  # rebuild each alert as a dictionary
        alert = json.loads(row["body"])
        alert["status"] = row["status"]  # the status column is the truth
        result.append(alert)
    return result


def get_alert(alert_id: str) -> dict | None:
    """One alert as a dictionary, or None."""
    con = _connect()
    row = con.execute("SELECT body, status FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
    con.close()
    if row is None:
        return None
    alert = json.loads(row["body"])
    alert["status"] = row["status"]
    return alert


def set_status(alert_id: str, status: str) -> None:
    """Move an alert to a new status (new, approved, sent, rejected). SENT IS FINAL and so is SENDING: an e-mail that went out, or is going out right now, is never approved a second time,
    so a double click or a second visit cannot send the same e-mail twice (found by a browser bot's judge)."""
    con = _connect()
    con.execute(
        "UPDATE alerts SET status = ? WHERE alert_id = ? AND status != 'sent' AND (status != 'sending' OR ? = 'sent')",
        (status, alert_id, status),
    )  # only the one that is sending may finish a "sending" item
    con.commit()
    con.close()


def _claim(table: str, key: str, item_id: str) -> bool:
    """ONE winner: move an APPROVED item to 'sending' in a single step. Two requests that arrive together cannot both win."""
    con = _connect()
    changed = con.execute(
        f"UPDATE {table} SET status = 'sending' WHERE {key} = ? AND status = 'approved'", (item_id,)
    ).rowcount  # noqa: S608  (fixed names)
    con.commit()
    con.close()
    return changed == 1


def _release(table: str, key: str, item_id: str) -> None:
    """A send that failed gives the item back, so a person can try again."""
    con = _connect()
    con.execute(
        f"UPDATE {table} SET status = 'approved' WHERE {key} = ? AND status = 'sending'", (item_id,)
    )  # noqa: S608  (fixed names)
    con.commit()
    con.close()


def claim_alert_send(alert_id: str) -> bool:
    return _claim("alerts", "alert_id", alert_id)


def release_alert_send(alert_id: str) -> None:
    _release("alerts", "alert_id", alert_id)


def claim_chase_send(draft_id: str) -> bool:
    return _claim("chase_drafts", "draft_id", draft_id)


def release_chase_send(draft_id: str) -> None:
    _release("chase_drafts", "draft_id", draft_id)


# ---------------------------------------------------------------------------
# user profiles
# ---------------------------------------------------------------------------
def set_profile(user_id: str, department: str, role: str) -> None:
    """Give a user a department and a radar role (analyst, manager, steward or admin)."""
    con = _connect()
    con.execute(
        "INSERT OR REPLACE INTO user_profiles VALUES (?, ?, ?)", (user_id, department, role)
    )
    con.commit()
    con.close()


def get_profile(user_id: str) -> dict | None:
    """{'department': ..., 'role': ...} or None if the user has no profile yet."""
    con = _connect()
    row = con.execute(
        "SELECT department, role FROM user_profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    con.close()
    return None if row is None else {"department": row["department"], "role": row["role"]}


# ---------------------------------------------------------------------------
# audit log
# ---------------------------------------------------------------------------
def log_event(user_id: str, action: str, detail: str) -> None:
    """Write one line to the audit log."""
    con = _connect()
    con.execute(
        "INSERT INTO audit_log (ts, user_id, action, detail) VALUES (?, ?, ?, ?)",
        (_now(), user_id, action, privacy.redact_text(detail)[0][:500]),
    )  # hide personal data, then cut very long details
    con.commit()
    con.close()


def audit_events(action: str | None = None) -> list[dict]:
    """The audit log, newest first (optionally only one kind of action)."""
    con = _connect()
    if action:
        rows = con.execute(
            "SELECT * FROM audit_log WHERE action = ? ORDER BY id DESC", (action,)
        ).fetchall()
    else:
        rows = con.execute("SELECT * FROM audit_log ORDER BY id DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# email
# ---------------------------------------------------------------------------
def send_email(alert_id: str, to_addr: str, subject: str, body: str, approved_by: str) -> str:
    """Send (or, by default, only RECORD) an approved alert email. Returns 'outbox' or 'smtp'.

    To send for real, set RADAR_SMTP_HOST (and optionally RADAR_SMTP_PORT, RADAR_SMTP_USER,
    RADAR_SMTP_PASSWORD, RADAR_SMTP_FROM) in your .env file. Without them it is a dry run.
    """
    mode = "outbox"  # the safe default
    host = os.getenv("RADAR_SMTP_HOST")  # None if not configured
    if host:  # real sending
        message = EmailMessage()
        message["From"] = os.getenv("RADAR_SMTP_FROM", "radar@example.test")
        message["To"] = to_addr
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(host, int(os.getenv("RADAR_SMTP_PORT", "25"))) as server:
            if os.getenv("RADAR_SMTP_USER"):
                server.starttls()
                server.login(os.getenv("RADAR_SMTP_USER"), os.getenv("RADAR_SMTP_PASSWORD", ""))
            server.send_message(message)
        mode = "smtp"
    con = _connect()
    con.execute(
        "INSERT INTO outbox (alert_id, to_addr, subject, body, approved_by, sent_at, mode) VALUES (?,?,?,?,?,?,?)",
        (alert_id, to_addr, subject, body, approved_by, _now(), mode),
    )
    con.commit()
    con.close()
    set_status(alert_id, "sent")  # the alert is now handled
    return mode


def list_outbox() -> list[dict]:
    """Every email that was sent (or recorded), newest first."""
    con = _connect()
    rows = con.execute("SELECT * FROM outbox ORDER BY id DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# remembered column mappings (long-term memory for the file intake)
# ---------------------------------------------------------------------------
def save_mapping(signature: str, mapping: dict, approved_by: str) -> None:
    """Remember an APPROVED mapping for this file layout (the signature is a fingerprint of the headers)."""
    con = _connect()
    con.execute(
        "INSERT OR REPLACE INTO mappings (signature, mapping, approved_by, approved_at, uses) VALUES (?, ?, ?, ?, "
        "COALESCE((SELECT uses FROM mappings WHERE signature = ?), 0))",
        (signature, json.dumps(mapping), approved_by, _now(), signature),
    )
    con.commit()
    con.close()


def get_mapping(signature: str) -> dict | None:
    """The remembered mapping {field: column} for this layout, or None. Counts the use."""
    con = _connect()
    row = con.execute("SELECT mapping FROM mappings WHERE signature = ?", (signature,)).fetchone()
    if row is not None:
        con.execute("UPDATE mappings SET uses = uses + 1 WHERE signature = ?", (signature,))
        con.commit()
    con.close()
    return None if row is None else json.loads(row["mapping"])


def list_mappings() -> list[dict]:
    """Every remembered mapping (so a person can see and forget them)."""
    con = _connect()
    rows = con.execute(
        "SELECT signature, mapping, approved_by, approved_at, uses FROM mappings ORDER BY approved_at DESC"
    ).fetchall()
    con.close()
    return [{**dict(r), "mapping": json.loads(r["mapping"])} for r in rows]


def forget_mapping(signature: str) -> None:
    """Delete a remembered mapping (the 'forget' button the course suggests for memory)."""
    con = _connect()
    con.execute("DELETE FROM mappings WHERE signature = ?", (signature,))
    con.commit()
    con.close()


# ---------------------------------------------------------------------------
# chase email drafts (written by code; a person approves before anything is sent)
# ---------------------------------------------------------------------------
def save_chase_draft(draft: dict) -> None:
    """Store a draft. A draft that already exists is kept as it is (so an approved or sent status is never reset)."""
    con = _connect()
    con.execute(
        "INSERT OR IGNORE INTO chase_drafts VALUES (?, ?, ?, ?, ?, ?, 'new', ?)",
        (
            draft["draft_id"],
            draft["vendor_id"],
            draft["as_of"],
            draft["subject"],
            draft["body"],
            draft["orders"],
            _now(),
        ),
    )
    con.commit()
    con.close()


def get_chase_draft(draft_id: str) -> dict | None:
    con = _connect()
    row = con.execute("SELECT * FROM chase_drafts WHERE draft_id = ?", (draft_id,)).fetchone()
    con.close()
    return None if row is None else dict(row)


def set_chase_status(draft_id: str, status: str) -> None:
    """new, approved, sent or rejected. SENT IS FINAL: a chase e-mail that went out is never approved a second time, whoever asks
    (the page, or the AI's approval step), so it cannot be sent twice (found by a browser bot's judge)."""
    con = _connect()
    con.execute(
        "UPDATE chase_drafts SET status = ? WHERE draft_id = ? AND status != 'sent' AND (status != 'sending' OR ? = 'sent')",
        (status, draft_id, status),
    )  # only the one that is sending may finish a "sending" item
    con.commit()
    con.close()


def list_chase_drafts() -> list[dict]:
    con = _connect()
    rows = con.execute("SELECT * FROM chase_drafts ORDER BY created DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# vendor notes (long-term memory for the vendor scorecard)
# ---------------------------------------------------------------------------
def add_vendor_note(vendor_id: str, note: str, author: str) -> int:
    """Save a note about a vendor. Returns its id. (The caller has already screened the text.)"""
    con = _connect()
    cursor = con.execute(
        "INSERT INTO vendor_notes (vendor_id, note, author, created) VALUES (?, ?, ?, ?)",
        (vendor_id, note, author, _now()),
    )
    con.commit()
    note_id = cursor.lastrowid
    con.close()
    return int(note_id)


def list_vendor_notes(vendor_id: str) -> list[dict]:
    con = _connect()
    rows = con.execute(
        "SELECT id, vendor_id, note, author, created FROM vendor_notes WHERE vendor_id = ? ORDER BY id",
        (vendor_id,),
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def forget_vendor_note(note_id: int) -> None:
    """Delete one note (the 'forget' button the course suggests for memory)."""
    con = _connect()
    con.execute("DELETE FROM vendor_notes WHERE id = ?", (note_id,))
    con.commit()
    con.close()


# ---------------------------------------------------------------------------
# feedback on answers (thumbs up / down): evidence for the user test and the evaluation
# ---------------------------------------------------------------------------
def save_feedback(
    user_id: str, thread_id: str, question: str, answer: str, rating: str, comment: str = ""
) -> None:
    """Save one rating of an answer. rating is 'up' or 'down'."""
    if rating not in ("up", "down"):
        raise ValueError("rating must be 'up' or 'down'")
    con = _connect()
    con.execute(
        "INSERT INTO feedback (user_id, thread_id, question, answer, rating, comment, created) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            thread_id,
            privacy.redact_text(question)[0][:500],
            privacy.redact_text(answer)[0][:1500],
            rating,
            privacy.redact_text(comment)[0][:500],
            _now(),
        ),
    )
    con.commit()
    con.close()


def list_feedback(limit: int = 200) -> list[dict]:
    con = _connect()
    rows = con.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return [dict(r) for r in rows]


def feedback_summary() -> dict:
    con = _connect()
    rows = con.execute("SELECT rating, COUNT(*) AS n FROM feedback GROUP BY rating").fetchall()
    con.close()
    counts = {r["rating"]: r["n"] for r in rows}
    return {"up": counts.get("up", 0), "down": counts.get("down", 0)}
