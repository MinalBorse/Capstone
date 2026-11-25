"""
memory.py - everything the app REMEMBERS between visits.

Sprint 3, Part 4 describes two kinds of memory. We use both:

  SHORT-TERM memory (one conversation)
      LangGraph's checkpointer (SqliteSaver) saves every message of a
      conversation in data/threads.db, under a "thread_id".

  LONG-TERM memory (across all conversations)
      Our own database, data/memory.db, with these tables:
        users           -> who can sign in (passwords are hashed)
        conversations   -> which user owns which conversation, and its title
        preferences     -> things a user asked us to always remember
        feedback        -> thumbs up / down ratings on answers
        usage_log       -> tokens and cost of every answer
        settings        -> admin settings (AI model, token prices)
        security_events -> requests the safety guard blocked

Why two database files? threads.db is owned by LangGraph (we never touch
its tables). memory.db is ours: we decide what goes in and how it looks.
(This is the Sprint 3, Part 4 exercise: one database for conversations, one
for long-term memories.)

WHAT THIS FILE DOES
    It is the ONLY door to both databases. Every other file asks memory.py
    to save, read or delete something; none of them opens a database itself.

THE SPRINT 3 CONCEPTS USED HERE
    Checkpointer (short-term memory)  -> get_checkpointer, load_messages   (Parts 3, 4)
    Long-term memory: the ABCs        -> add_preference ("Build") and
                                         list_preferences (for "Connect")  (Part 4)
    Two databases                     -> threads.db and memory.db          (Part 4)
    Learning from feedback            -> feedback_lessons: thumbs-down
                                         comments become rules for the AI  (optional task)
    Choosing models                   -> current_model: the admin's choice (Part 5)
    Audit trail                       -> log_security_event                (Part 5)
    Token usage and cost              -> log_usage, usage_totals           (optional task)
    Authentication and personalisation-> users, hashed passwords, answer style (optional task)

WHERE EACH PART IS USED
    agents/analyst.py   -> get_checkpointer, current_model
    middleware.py       -> list_preferences, feedback_lessons, log_security_event
    tools.py            -> add_preference (via remember_preference)
    service.py          -> load_messages, owns_conversation, save_conversation, log_usage
    views/              -> sign-in, the sidebar, ratings and the Admin page
"""

import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

from langgraph.checkpoint.sqlite import SqliteSaver

from app.config import (
    ADMIN_USERNAME,
    MAX_CONVERSATIONS_LISTED,
    MAX_FEEDBACK_LESSONS,
    MAX_PREFERENCE_CHARS,
    MAX_PREFERENCES,
    MEMORY_DB_PATH,
    MODEL,
    PASSWORD_HASH_ROUNDS,
    THREADS_DB_PATH,
)

# LONG-TERM MEMORY (Part 4): the 7 "drawers" (tables) of memory.db.
# "IF NOT EXISTS" means: create them only once.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id       TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    role          TEXT NOT NULL,
    salt          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    answer_style  TEXT NOT NULL DEFAULT 'balanced',
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    thread_id  TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      TEXT NOT NULL,
    thread_id    TEXT NOT NULL,
    answer_index INTEGER NOT NULL,
    question     TEXT NOT NULL,
    answer       TEXT NOT NULL,
    rating       INTEGER NOT NULL,   -- 1 = thumbs up, 0 = thumbs down
    comment      TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    UNIQUE (thread_id, answer_index)
);
CREATE TABLE IF NOT EXISTS usage_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       TEXT NOT NULL,
    thread_id     TEXT NOT NULL,
    model         TEXT NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd      REAL,              -- NULL when the cost is unknown
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS security_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    happened_at TEXT NOT NULL,
    kind        TEXT NOT NULL,
    detail      TEXT NOT NULL
);
"""


def _now() -> str:
    """The current time as text, e.g. '2026-10-28 14:05'."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _upgrade_old_tables(db: sqlite3.Connection) -> None:
    """Add the user_id column to tables created by the previous app version.

    Version 3 had no users, so its conversations and preferences have no
    owner. We add the column and give old rows to the admin user. This is a
    tiny "migration": changing an existing database without losing data.
    """
    for table in ("conversations", "preferences"):
        # PRAGMA table_info lists the columns of a table: (id, name, type, ...)
        columns = [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
        if "user_id" not in columns:
            db.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id TEXT NOT NULL DEFAULT '{ADMIN_USERNAME}'"
            )


BUSY_SECONDS = 30  # how long to wait for a busy database (SQLite waits 5 by default)
SCHEMA_NAMES = set(re.findall(r"CREATE (?:UNIQUE )?(?:TABLE|INDEX) IF NOT EXISTS\s+(\w+)", SCHEMA))


@contextmanager
def _open() -> Iterator[sqlite3.Connection]:
    """Open memory.db, create/upgrade the tables, and ALWAYS close it again.

    Use it with "with":
        with _open() as db:
            db.execute(...)

    The inner "with connection:" saves (commits) the changes when all went
    well, or undoes them (rollback) if an error happened.
    """
    MEMORY_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(MEMORY_DB_PATH, timeout=BUSY_SECONDS)
    try:
        have = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master")
        }  # a READ: no write lock
        if not SCHEMA_NAMES.issubset(
            have
        ):  # the tables and indexes are only created when they are missing
            connection.executescript(SCHEMA)
        _upgrade_old_tables(connection)
        with connection:
            yield connection
    finally:
        connection.close()


# ===========================================================================
# USERS (login and personalisation)
# ===========================================================================
# OPTIONAL TASK "user authentication and personalisation".
# SECURITY: passwords are never stored. Only a salted hash is (PBKDF2, 200,000
# rounds), and logins are compared with hmac.compare_digest (constant time).
@dataclass
class User:
    user_id: str
    display_name: str
    role: str
    answer_style: str


def _hash_password(password: str, salt: str) -> str:
    """Turn a password into a hash that cannot be turned back into the password.

    The salt is a random value per user, so two users with the same password
    still get different hashes.
    """
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PASSWORD_HASH_ROUNDS
    )
    return digest.hex()


def count_users() -> int:
    with _open() as db:
        return db.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def create_user(user_id: str, display_name: str, password: str, role: str) -> str | None:
    """Add a user. Returns an error message, or None if it worked."""
    user_id = user_id.strip().lower()
    if not user_id.isalnum():
        return "Usernames may only contain letters and digits."
    if len(password) < 8:
        return "Passwords must have at least 8 characters."
    salt = secrets.token_hex(16)  # 16 random bytes, written as 32 hex characters
    try:
        with _open() as db:
            db.execute(
                "INSERT INTO users (user_id, display_name, role, salt, password_hash, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    display_name.strip() or user_id,
                    role,
                    salt,
                    _hash_password(password, salt),
                    _now(),
                ),
            )
    except sqlite3.IntegrityError:  # the PRIMARY KEY already exists
        return f"The username '{user_id}' is already taken."
    return None


def check_login(user_id: str, password: str) -> User | None:
    """Return the User if the username and password match, otherwise None."""
    with _open() as db:
        row = db.execute(
            "SELECT user_id, display_name, role, answer_style, salt, password_hash "
            "FROM users WHERE user_id = ?",
            (user_id.strip().lower(),),
        ).fetchone()
    if row is None:
        return None
    *user_fields, salt, stored_hash = row
    # compare_digest: a comparison that does not leak hints through timing
    if hmac.compare_digest(_hash_password(password, salt), stored_hash):
        return User(*user_fields)
    return None


def get_user(user_id: str) -> User | None:
    with _open() as db:
        row = db.execute(
            "SELECT user_id, display_name, role, answer_style FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return User(*row) if row else None


def list_users() -> list[User]:
    with _open() as db:
        rows = db.execute(
            "SELECT user_id, display_name, role, answer_style FROM users ORDER BY user_id"
        ).fetchall()
    return [User(*row) for row in rows]


def delete_user(user_id: str) -> None:
    """Remove a user AND everything that belongs to them.

    Fix for the second AI review (R2-5, 2026-10-29): before, only the login
    was removed. Conversations, preferences and feedback stayed under the
    username, so a NEW account with the same name would inherit them.

    Usage rows are kept for cost reports, but renamed to "(deleted) name",
    so they can never be linked to a new account with the same username.
    """
    with _open() as db:
        thread_ids = [
            row[0]
            for row in db.execute(
                "SELECT thread_id FROM conversations WHERE user_id = ?", (user_id,)
            )
        ]

    # The messages live in threads.db (owned by the checkpointer).
    for thread_id in thread_ids:
        get_checkpointer().delete_thread(thread_id)

    # Everything else lives in memory.db: delete it in ONE transaction,
    # so it is all-or-nothing (no half-deleted user if something fails).
    with _open() as db:
        db.execute("DELETE FROM conversations WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM preferences WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM feedback WHERE user_id = ?", (user_id,))
        db.execute(
            "UPDATE usage_log SET user_id = ? WHERE user_id = ?", (f"(deleted) {user_id}", user_id)
        )
        db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))


def reset_password(user_id: str, new_password: str) -> str | None:
    """Give a user a new password. Returns an error message, or None if it worked.

    The user keeps their conversations and preferences.
    """
    if len(new_password) < 8:
        return "Passwords must have at least 8 characters."
    salt = secrets.token_hex(16)  # a NEW random salt for the new password
    with _open() as db:
        changed = db.execute(
            "UPDATE users SET salt = ?, password_hash = ? WHERE user_id = ?",
            (salt, _hash_password(new_password, salt), user_id),
        ).rowcount  # rowcount = how many rows were changed
    return None if changed else f"There is no user '{user_id}'."


def set_answer_style(user_id: str, style: str) -> None:
    with _open() as db:
        db.execute("UPDATE users SET answer_style = ? WHERE user_id = ?", (style, user_id))


def ensure_admin_user(password: str) -> None:
    """On the very first start, create the admin user from the .env password."""
    if password and count_users() == 0:
        create_user(ADMIN_USERNAME, "Administrator", password, "admin")


# ===========================================================================
# SHORT-TERM memory: the LangGraph checkpointer
# ===========================================================================
# CHECKPOINTER (Part 3) = SHORT-TERM MEMORY (Part 4).
# LangGraph saves the agent's STATE (all messages) after EVERY step, under the
# conversation's thread_id. analyst.py gives it to create_agent(checkpointer=...).
_checkpointer: SqliteSaver | None = None


def get_checkpointer() -> SqliteSaver:
    """Return the ONE shared SqliteSaver that stores every conversation.

    check_same_thread=False: Streamlit can call us from different threads.
    SqliteSaver protects itself with a lock, so this is safe.
    """
    global _checkpointer  # "global" lets us change the variable defined above
    if _checkpointer is None:
        THREADS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(THREADS_DB_PATH, check_same_thread=False)
        _checkpointer = SqliteSaver(connection)
    return _checkpointer


def load_messages(thread_id: str) -> list:
    """Return all saved messages of one conversation (empty list if none)."""
    saved = get_checkpointer().get_tuple({"configurable": {"thread_id": thread_id}})
    if saved is None:
        return []
    return saved.checkpoint["channel_values"].get("messages", [])


# ===========================================================================
# Conversations (each one belongs to one user)
# ===========================================================================
# PRIVACY: these rows link each thread_id (in threads.db) to its OWNER and a
# title, so users only see and open their own conversations.
@dataclass
class Conversation:
    thread_id: str
    title: str
    updated_at: str


def new_thread_id() -> str:
    """A new, unique id for a conversation, e.g. '3f2a9c...'."""
    return uuid.uuid4().hex


def save_conversation(user_id: str, thread_id: str, first_question: str) -> None:
    """Remember a conversation's owner and title, or update its 'last used' time."""
    title = first_question.strip()
    if len(title) > 60:
        title = title[:57] + "..."
    now = _now()
    with _open() as db:
        db.execute(
            """INSERT INTO conversations (thread_id, title, created_at, updated_at, user_id)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(thread_id) DO UPDATE SET updated_at = excluded.updated_at""",
            (thread_id, title, now, now, user_id),
        )


def owns_conversation(user_id: str, thread_id: str) -> bool:
    """True if this conversation belongs to this user (privacy check)."""
    with _open() as db:
        row = db.execute(
            "SELECT 1 FROM conversations WHERE thread_id = ? AND user_id = ?", (thread_id, user_id)
        ).fetchone()
    return row is not None


def list_conversations(user_id: str, limit: int = MAX_CONVERSATIONS_LISTED) -> list[Conversation]:
    """This user's most recently used conversations first."""
    with _open() as db:
        rows = db.execute(
            "SELECT thread_id, title, updated_at FROM conversations WHERE user_id = ? "
            "ORDER BY updated_at DESC, created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [Conversation(*row) for row in rows]


def delete_conversation(user_id: str, thread_id: str) -> None:
    """Delete one of this user's conversations everywhere."""
    if not owns_conversation(user_id, thread_id):
        return  # never delete someone else's conversation
    get_checkpointer().delete_thread(thread_id)
    with _open() as db:
        db.execute("DELETE FROM conversations WHERE thread_id = ?", (thread_id,))


# ===========================================================================
# LONG-TERM memory: preferences (per user)
# ===========================================================================
# The ABCs of long-term memory (Sprint 3, Part 4):
#   Acquire -> the agent calls the remember_preference tool
#   Build   -> add_preference() stores it here
#   Connect -> the middleware adds list_preferences() to the AI's instructions


@dataclass
class Preference:
    id: int
    text: str
    created_at: str


def add_preference(user_id: str, text: str) -> str:
    """Store a preference. Returns a short message describing what happened."""
    text = text.strip()
    if not text:
        return "Nothing to remember: the preference was empty."
    if len(text) > MAX_PREFERENCE_CHARS:
        return f"Not saved: preferences must be under {MAX_PREFERENCE_CHARS} characters."

    with _open() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM preferences WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        if count >= MAX_PREFERENCES:
            return (
                f"Not saved: there are already {MAX_PREFERENCES} preferences. "
                "Ask the user to remove one in the sidebar first."
            )
        exists = db.execute(
            "SELECT 1 FROM preferences WHERE user_id = ? AND lower(text) = lower(?)",
            (user_id, text),
        ).fetchone()
        if exists:
            return f"Already remembered: {text}"
        db.execute(
            "INSERT INTO preferences (text, created_at, user_id) VALUES (?, ?, ?)",
            (text, _now(), user_id),
        )
    return f"Saved preference: {text}"


def list_preferences(user_id: str) -> list[Preference]:
    with _open() as db:
        rows = db.execute(
            "SELECT id, text, created_at FROM preferences WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    return [Preference(*row) for row in rows]


def delete_preference(user_id: str, preference_id: int) -> None:
    """The 'Forget' button: remove one of this user's preferences."""
    with _open() as db:
        db.execute("DELETE FROM preferences WHERE id = ? AND user_id = ?", (preference_id, user_id))


# ===========================================================================
# FEEDBACK (thumbs up / down on answers)
# ===========================================================================
# OPTIONAL TASKS "feedback loop" and "an agent that learns from feedback".
# feedback_lessons() turns thumbs-down comments into RULES, which the
# analyst_prompt middleware puts into the AI's instructions (long-term memory).
@dataclass
class Feedback:
    user_id: str
    question: str
    answer: str
    rating: int
    comment: str
    created_at: str


def save_feedback(
    user_id: str,
    thread_id: str,
    answer_index: int,
    question: str,
    answer: str,
    rating: int,
    comment: str = "",
) -> None:
    """Store (or replace) the rating of one answer."""
    with _open() as db:
        db.execute(
            """INSERT INTO feedback
                   (user_id, thread_id, answer_index, question, answer, rating, comment, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(thread_id, answer_index) DO UPDATE SET
                   rating = excluded.rating,
                   comment = excluded.comment,
                   created_at = excluded.created_at""",
            (
                user_id,
                thread_id,
                answer_index,
                question[:500],
                answer[:2000],
                rating,
                comment.strip()[:500],
                _now(),
            ),
        )


def get_rating(thread_id: str, answer_index: int) -> int | None:
    """The saved rating of one answer: 1, 0, or None if not rated."""
    with _open() as db:
        row = db.execute(
            "SELECT rating FROM feedback WHERE thread_id = ? AND answer_index = ?",
            (thread_id, answer_index),
        ).fetchone()
    return row[0] if row else None


def feedback_lessons(user_id: str, limit: int = MAX_FEEDBACK_LESSONS) -> list[str]:
    """Recent 'thumbs down' comments of a user, written as lessons for the AI.

    This is the feedback loop: what users disliked is added to the AI's
    instructions, so future answers can avoid the same problem.
    """
    with _open() as db:
        rows = db.execute(
            "SELECT question, comment FROM feedback "
            "WHERE user_id = ? AND rating = 0 AND comment != '' "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    # Written as a general RULE first, with the question only as background.
    # (Finding F5, 2026-11-04: "When asked X, the user said: Y" made the AI think
    # the lesson only applied to question X, so it ignored it for other questions.)
    return [f'{comment} (from feedback on: "{question[:60]}")' for question, comment in rows]


def list_feedback(limit: int = 50) -> list[Feedback]:
    with _open() as db:
        rows = db.execute(
            "SELECT user_id, question, answer, rating, comment, created_at "
            "FROM feedback ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [Feedback(*row) for row in rows]


def feedback_summary() -> tuple[int, int]:
    """(number of thumbs up, number of thumbs down) for the whole app."""
    with _open() as db:
        up, down = db.execute(
            "SELECT COALESCE(SUM(rating = 1), 0), COALESCE(SUM(rating = 0), 0) FROM feedback"
        ).fetchone()
    return up, down


# ===========================================================================
# TOKEN USAGE AND COST
# ===========================================================================
# OPTIONAL TASK "calculate and display token usage and costs".
# service.py logs every answer here; the Admin page shows the totals per user.
def log_usage(
    user_id: str,
    thread_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float | None,
) -> None:
    with _open() as db:
        db.execute(
            "INSERT INTO usage_log "
            "(user_id, thread_id, model, input_tokens, output_tokens, cost_usd, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, thread_id, model, input_tokens, output_tokens, cost_usd, _now()),
        )


def usage_totals() -> list[tuple]:
    """Per user: (user_id, answers, input tokens, output tokens, cost in USD)."""
    with _open() as db:
        return db.execute(
            "SELECT user_id, COUNT(*), SUM(input_tokens), SUM(output_tokens), SUM(cost_usd) "
            "FROM usage_log GROUP BY user_id ORDER BY SUM(input_tokens) DESC"
        ).fetchall()


# ===========================================================================
# SETTINGS (chosen on the Admin page)
# ===========================================================================
# CHOOSING MODELS (Part 5) and the optional tasks "choose an LLM" and
# "multi-model support": the admin picks the model; current_model() returns it.
def get_setting(key: str, default: str = "") -> str:
    with _open() as db:
        row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(key: str, value: str) -> None:
    with _open() as db:
        db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def current_model() -> str:
    """The model chosen on the Admin page, or the default from .env."""
    return get_setting("model", MODEL)


def token_prices() -> tuple[float | None, float | None]:
    """Admin-entered prices in USD per 1 million (input, output) tokens, or None."""

    def as_number(text: str) -> float | None:
        try:
            return float(text)
        except ValueError:
            return None

    return as_number(get_setting("price_input")), as_number(get_setting("price_output"))


# ===========================================================================
# SECURITY LOG (shown on the Admin page)
# ===========================================================================
# AUDIT TRAIL (Part 5): the guards in middleware.py and tools.py write every
# blocked question, SQL query and preference here, for the admin to check.
@dataclass
class SecurityEvent:
    happened_at: str
    kind: str
    detail: str


def log_security_event(kind: str, detail: str) -> None:
    """Record a blocked request. detail is shortened to keep the log tidy."""
    with _open() as db:
        db.execute(
            "INSERT INTO security_events (happened_at, kind, detail) VALUES (?, ?, ?)",
            (_now(), kind, detail[:300]),
        )


def list_security_events(limit: int = 50) -> list[SecurityEvent]:
    with _open() as db:
        rows = db.execute(
            "SELECT happened_at, kind, detail FROM security_events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [SecurityEvent(*row) for row in rows]
