# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/guests.py - looking around WITHOUT a password: three guest profiles, and at most three guests at the same time.

WHY: a reviewer or a tester should be able to try the app without an account being made for them first.

WHAT A GUEST IS
    One of three ready-made profiles, one per department (Purchasing, Logistics, Production), with the LOWEST of the four roles.
    A guest can look at their department's pages and ask the assistant questions. A guest can NOT send, save or upload anything:
        - the three tools that send or save are never offered to a guest, and are refused if a model asks for them anyway (radar/middleware.py)
        - a pending action can only be rejected by a guest, never approved (radar/service.py)
        - the upload page, the approvals page and the admin page do not exist for a guest (radar/nav.py)
        - a guest's conversations are not kept in a list, because the next guest uses the same profile (views/radar_ask.py)

OFF UNLESS SWITCHED ON
    An entry without a password is a real door into the app. It is closed unless RADAR_GUESTS=on is set in the .env file.

AT MOST THREE AT A TIME
    Each guest takes one of RADAR_GUEST_LIMIT places (3). A place is given back when the guest leaves, or after
    RADAR_GUEST_IDLE_MINUTES (20) without a click. The places are counted in the radar's own database, so the count holds across browser windows.

A guest profile has a password nobody knows (random, made when the profile is created, stored nowhere), and the sign-in form refuses a
guest's username, so the only way in is the guest button, which goes through the count of places.
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app import memory
from radar import config, store

ROLE = "analyst"  # the lowest of the four roles: no alert e-mails, no costs, no approvals page

PROFILES = {
    "guestpurchasing": {
        "name": "Guest (Purchasing)",
        "department": "Purchasing",
        "sees": "vendors, orders and prices",
    },
    "guestlogistics": {
        "name": "Guest (Logistics)",
        "department": "Logistics",
        "sees": "stock, deliveries and customers",
    },
    "guestproduction": {
        "name": "Guest (Production)",
        "department": "Production",
        "sees": "production orders, scrap and batches",
    },
}

# Every tool that sends or saves. A guest is never offered them, and a call for one is refused.
BLOCKED_TOOLS = frozenset({"send_alert_email", "send_chase_email", "add_vendor_note"})
# Pages that act (upload a file, approve) or run the app (admin). They do not exist for a guest.
BLOCKED_PAGES = frozenset({"upload", "approvals", "admin"})
REFUSAL = "ERROR: a guest can look and ask, but cannot send or save anything."


def enabled() -> bool:
    """Is the guest entry switched on? Read each time, so a test or an admin can change it without a restart of the code."""
    return bool(config.GUESTS_ON)


def is_guest(user_id) -> bool:
    return str(user_id or "") in PROFILES


def ensure_accounts() -> None:
    """Make sure the three guest profiles exist, each with its department and the lowest role. Safe to call again and again."""
    for user_id, profile in PROFILES.items():
        if memory.get_user(user_id) is None:
            memory.create_user(
                user_id, profile["name"], secrets.token_urlsafe(32), ROLE
            )  # a password nobody knows
        saved = store.get_profile(user_id)
        if saved is None or saved["department"] != profile["department"] or saved["role"] != ROLE:
            store.set_profile(
                user_id, profile["department"], ROLE
            )  # also undoes a change made by hand


# ---------------------------------------------------------------- the places
def _now() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S")  # one fixed format, so two stamps compare as text


def _open():
    con = store._connect()
    con.execute(
        "CREATE TABLE IF NOT EXISTS guest_sessions (session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, started TEXT NOT NULL, last_seen TEXT NOT NULL)"
    )
    con.commit()
    con.execute(
        "BEGIN IMMEDIATE"
    )  # two guests pressing the button in the same moment are counted one after the other
    return con


def _in_use(con, now: datetime, apart_from: str = "") -> int:
    oldest = _stamp(now - timedelta(minutes=config.GUEST_IDLE_MINUTES))
    return con.execute(
        "SELECT COUNT(*) FROM guest_sessions WHERE last_seen >= ? AND session_id != ?",
        (oldest, apart_from),
    ).fetchone()[0]


def places() -> tuple[int, int]:
    """(places in use, places in all)."""
    con = _open()
    try:
        return _in_use(con, _now()), config.GUEST_LIMIT
    finally:
        con.rollback()
        con.close()


def take_place(user_id: str) -> str | None:
    """Take a guest place. Returns the id of the visit, or None when every place is in use (or the guest entry is off, or this is no guest)."""
    if not enabled() or not is_guest(user_id):
        return None
    now = _now()
    con = _open()
    try:
        if _in_use(con, now) >= config.GUEST_LIMIT:
            con.rollback()
            return None
        visit = uuid.uuid4().hex
        con.execute(
            "INSERT INTO guest_sessions (session_id, user_id, started, last_seen) VALUES (?, ?, ?, ?)",
            (visit, user_id, _stamp(now), _stamp(now)),
        )
        con.commit()
        return visit
    finally:
        con.close()


def keep_place(visit: str) -> bool:
    """Called on every click of a guest. True = the visit goes on. False = it has ended: the guest entry was switched off, the visit is unknown,
    or it was idle too long and its place has been taken by someone else meanwhile."""
    if not enabled() or not visit:
        return False
    now = _now()
    con = _open()
    try:
        row = con.execute(
            "SELECT last_seen FROM guest_sessions WHERE session_id = ?", (visit,)
        ).fetchone()
        if row is None:
            con.rollback()
            return False
        idle_too_long = row[0] < _stamp(now - timedelta(minutes=config.GUEST_IDLE_MINUTES))
        if idle_too_long and _in_use(con, now, apart_from=visit) >= config.GUEST_LIMIT:
            con.execute(
                "DELETE FROM guest_sessions WHERE session_id = ?", (visit,)
            )  # the place went to someone else
            con.commit()
            return False
        con.execute(
            "UPDATE guest_sessions SET last_seen = ? WHERE session_id = ?", (_stamp(now), visit)
        )
        con.commit()
        return True
    finally:
        con.close()


def leave(visit: str) -> None:
    """Give the place back at once (the guest pressed Leave)."""
    if not visit:
        return
    con = _open()
    try:
        con.execute("DELETE FROM guest_sessions WHERE session_id = ?", (visit,))
        con.commit()
    finally:
        con.close()
