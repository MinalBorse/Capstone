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
import re
import smtplib  # sending real email (only if you configure it)
import sqlite3  # the small database that ships with Python
from datetime import datetime, timedelta  # timestamps
from email.message import EmailMessage  # to build an email

from radar import (
    config,  # for the store path (tests change it)
    privacy,  # personal data is hidden before anything typed is stored
)

BUSY_SECONDS = 30  # how long to wait for a busy database (SQLite waits 5 by default: too little for several people at once on a busy disk)
SCHEMA = """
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
        CREATE TABLE IF NOT EXISTS answer_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT, rule TEXT, approved_by TEXT, created TEXT, feedback_id INTEGER);
        CREATE TABLE IF NOT EXISTS regression_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, department TEXT, role TEXT, added_by TEXT, created TEXT, feedback_id INTEGER);
    """
TABLES = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA))


def _connect() -> sqlite3.Connection:
    """Open the store and make sure the tables exist."""
    config.RADAR_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)  # the folder must exist
    con = sqlite3.connect(
        config.RADAR_STORE_PATH, timeout=BUSY_SECONDS
    )  # open (or create) the file
    con.row_factory = sqlite3.Row  # rows behave like dictionaries
    have = {
        row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }  # a READ: no write lock
    if not TABLES.issubset(have):  # the tables are only created when they are missing
        con.executescript(SCHEMA)
    for table in (
        "alerts",
        "chase_drafts",
    ):  # when a send was claimed (older stores get the column here)
        if "claimed_at" not in {row[1] for row in con.execute(f"PRAGMA table_info({table})")}:
            try:
                con.execute(f"ALTER TABLE {table} ADD COLUMN claimed_at TEXT")  # noqa: S608  (fixed names)
            except sqlite3.OperationalError as error:  # two threads can both see the column missing; the second one finds it added
                if "duplicate column name" not in str(error):
                    raise
    _recover(
        con
    )  # safe to run from ANY program at ANY time: it only touches sends that have been stuck for many minutes
    return con


STALE_SEND_MINUTES = 10  # a send takes seconds; one that has been "sending" this long was left behind by a program that died


def _recover(con: sqlite3.Connection, max_age_minutes: float = STALE_SEND_MINUTES) -> None:
    """A send left 'sending' by a program that died is not stuck for ever. Only sends claimed MORE THAN `max_age_minutes` ago count: a send that
    began a moment ago belongs to a program that is still working, and must never be disturbed by another program that happens to open the
    store (found by the chaos bots: a reader that started during a send flipped it back to 'approved', and a second window then sent again).
    If the e-mail is in the outbox it was sent; otherwise the item goes back to 'approved' so a person can try again."""
    cutoff = (datetime.now() - timedelta(minutes=max_age_minutes)).isoformat(timespec="seconds")
    for table, key in (("chase_drafts", "draft_id"), ("alerts", "alert_id")):
        stale = "status = 'sending' AND (claimed_at IS NULL OR claimed_at < ?)"
        if not con.execute(f"SELECT 1 FROM {table} WHERE {stale} LIMIT 1", (cutoff,)).fetchone():  # noqa: S608  (fixed names)
            continue  # nothing is stuck: no write, so no write lock (an UPDATE that changes no rows still takes the lock)
        con.execute(
            f"UPDATE {table} SET status = 'sent' WHERE {stale} AND {key} IN (SELECT alert_id FROM outbox)",
            (cutoff,),
        )  # noqa: S608  (fixed names)
        con.execute(
            f"UPDATE {table} SET status = 'approved', claimed_at = NULL WHERE {stale}", (cutoff,)
        )  # noqa: S608  (fixed names)
    con.commit()


def recover_interrupted_sends(max_age_minutes: float = STALE_SEND_MINUTES) -> None:
    """Run the recovery now (it also runs by itself every time the store is opened)."""
    con = _connect()
    _recover(con, max_age_minutes)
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
            "INSERT OR IGNORE INTO alerts (alert_id, department, severity, status, created, body) VALUES (?, ?, ?, ?, ?, ?)",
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


UPLOAD_TAG = re.compile(
    r"UPLOAD-[0-9a-f]{8}"
)  # the name an uploaded file gets (radar/intake/rules.py)


def list_uploads() -> list[dict]:
    """The files that were loaded and still have alerts: {'tag', 'alerts', 'first', 'last'}, the newest first."""
    con = _connect()
    rows = con.execute(
        "SELECT alert_id, created FROM alerts WHERE alert_id LIKE 'UPLOAD-%' ORDER BY created"
    ).fetchall()
    con.close()
    found: dict = {}
    for alert_id, created in rows:
        tag = alert_id.split(":", 1)[0]
        if UPLOAD_TAG.fullmatch(tag):
            item = found.setdefault(
                tag, {"tag": tag, "alerts": 0, "first": created, "last": created}
            )
            item["alerts"] += 1
            item["last"] = created
    return sorted(found.values(), key=lambda item: item["last"], reverse=True)


def remove_upload(tag: str, user_id: str) -> int:
    """Remove the alerts that ONE uploaded file raised. Returns how many. The factory's own alerts cannot be removed this way:
    the tag must be the name of an upload. E-mails that were already sent about such an alert stay in the outbox as a record."""
    if not UPLOAD_TAG.fullmatch(str(tag)):
        return 0
    con = _connect()
    removed = con.execute("DELETE FROM alerts WHERE alert_id LIKE ?", (tag + ":%",)).rowcount
    con.commit()
    con.close()
    if removed:
        log_event(user_id, "upload removed", f"{tag}: {removed} alerts")
    return removed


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
        f"UPDATE {table} SET status = 'sending', claimed_at = ? WHERE {key} = ? AND status = 'approved'",
        (_now(), item_id),
    ).rowcount  # noqa: S608  (fixed names)
    con.commit()
    con.close()
    return changed == 1


def _release(table: str, key: str, item_id: str) -> None:
    """A send that failed gives the item back so a person can try again, UNLESS its e-mail was already recorded: then it was sent (a
    send that failed after recording must not be sent a second time)."""
    con = _connect()
    con.execute(
        f"UPDATE {table} SET status = 'sent' WHERE {key} = ? AND status = 'sending' AND {key} IN (SELECT alert_id FROM outbox)",
        (item_id,),
    )  # noqa: S608  (fixed names)
    con.execute(
        f"UPDATE {table} SET status = 'approved', claimed_at = NULL WHERE {key} = ? AND status = 'sending'",
        (item_id,),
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

    A TEST ADDRESS (added 2026-12-07 at the author's request, to see a real e-mail arrive): with RADAR_TEST_RECIPIENT set as
    well, every e-mail goes to that one address instead, its subject says who it was meant for, and the mode is 'smtp-test'.
    The outbox keeps the intended recipient. The address lives only in the person's own .env, never in the code or in git.
    """
    mode = "outbox"  # the safe default
    host = os.getenv("RADAR_SMTP_HOST")  # None if not configured
    test_to = os.getenv(
        "RADAR_TEST_RECIPIENT", ""
    ).strip()  # one address that receives every e-mail instead
    if host:  # real sending
        message = EmailMessage()
        message["From"] = os.getenv("RADAR_SMTP_FROM", "radar@example.test")
        message["To"] = test_to or to_addr
        message["Subject"] = f"[TEST, meant for {to_addr}] {subject}" if test_to else subject
        message.set_content(body)
        with smtplib.SMTP(host, int(os.getenv("RADAR_SMTP_PORT", "25"))) as server:
            if os.getenv("RADAR_SMTP_USER"):
                server.starttls()
                server.login(os.getenv("RADAR_SMTP_USER"), os.getenv("RADAR_SMTP_PASSWORD", ""))
            server.send_message(message)
        mode = "smtp-test" if test_to else "smtp"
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
        "INSERT OR IGNORE INTO chase_drafts (draft_id, vendor_id, as_of, subject, body, orders, status, created) VALUES (?, ?, ?, ?, ?, ?, 'new', ?)",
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


# ---------------------------------------------------------------------------
# FROM FEEDBACK TO RULES (2026-11-27). A "Not helpful" rating changes nothing by itself. An ADMIN reads it and may write ONE short
# rule for the assistant; the rule is added to the assistant's instructions only after that approval. A comment of a user is
# untrusted text, so it never reaches the instructions by itself. The rated question can join a test set that is asked again later.
# ---------------------------------------------------------------------------
MAX_ANSWER_RULES = (
    5  # a long list of rules is followed worse, and each one must stay readable for a person
)


def list_answer_rules() -> list[dict]:
    con = _connect()
    rows = con.execute(
        "SELECT id, rule, approved_by, created, feedback_id FROM answer_rules ORDER BY id"
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def add_answer_rule(
    rule: str, approved_by: str, feedback_id: int | None = None
) -> tuple[bool, str]:
    """Add one rule for the assistant, approved by an admin. Returns (was it added, what to tell the person)."""
    text = " ".join(str(rule).split())  # one line
    if not 10 <= len(text) <= 200:
        return False, "A rule is one sentence of 10 to 200 characters."
    if privacy.redact_text(text)[1]:
        return False, "A rule must not hold personal data."
    rules = list_answer_rules()
    if any(r["rule"].lower() == text.lower() for r in rules):
        return False, "This rule is already there."
    if len(rules) >= MAX_ANSWER_RULES:
        return (
            False,
            f"There are already {MAX_ANSWER_RULES} rules. Remove one first: a long list of rules is followed worse.",
        )
    con = _connect()
    con.execute(
        "INSERT INTO answer_rules (rule, approved_by, created, feedback_id) VALUES (?, ?, ?, ?)",
        (text, approved_by, _now(), feedback_id),
    )
    con.commit()
    con.close()
    log_event(approved_by, "answer rule approved", text)
    return True, "The rule is added. The assistant follows it from the next question on."


def remove_answer_rule(rule_id: int, removed_by: str) -> None:
    con = _connect()
    row = con.execute("SELECT rule FROM answer_rules WHERE id = ?", (rule_id,)).fetchone()
    con.execute("DELETE FROM answer_rules WHERE id = ?", (rule_id,))
    con.commit()
    con.close()
    if row:
        log_event(removed_by, "answer rule removed", row["rule"])


def list_regression_questions() -> list[dict]:
    con = _connect()
    rows = con.execute(
        "SELECT id, question, department, role, added_by, created, feedback_id FROM regression_questions ORDER BY id"
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def add_regression_question(
    question: str, department: str, role: str, added_by: str, feedback_id: int | None = None
) -> bool:
    """Keep a question that a person rated, so it is asked again after a change. Personal data is hidden; the same question is kept once."""
    text = privacy.redact_text(" ".join(str(question).split()))[0]
    if not text or any(
        q["question"].lower() == text.lower() and q["department"] == department
        for q in list_regression_questions()
    ):
        return False
    con = _connect()
    con.execute(
        "INSERT INTO regression_questions (question, department, role, added_by, created, feedback_id) VALUES (?, ?, ?, ?, ?, ?)",
        (text, department, role, added_by, _now(), feedback_id),
    )
    con.commit()
    con.close()
    return True
