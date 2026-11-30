"""
session.py - who is signed in, for the user interface.

Only the username is kept in st.session_state. Everything else (name, role,
answer style) is read fresh from memory.db, so a change (for example a new
answer style) shows up straight away.

THE CONCEPTS USED HERE
    Context (the source)  -> current_user() builds the UserContext that the radar passes
                             to its agent with every question            (Sprint 3, Part 2)
    Authentication        -> sign_in / sign_out                       (optional task)
    Least information     -> only the USERNAME lives in the browser session; the
                             role is read from the database every time, so it
                             cannot be changed from the browser

WHAT DOES NOT SURVIVE A RESTART
    st.session_state lives in the browser session: after a restart, users sign
    in again. Their saved settings and the audit trail are safe in the databases.
"""

import streamlit as st

from app import memory
from app.context import UserContext

# Everything a page keeps in the browser session for ONE person starts with one of these prefixes
# (the radar chat, the file-upload review). They must never survive a sign-out or a new sign-in,
# or the next person on the same screen would see the previous person's conversation.
PERSONAL_KEY_PREFIXES = ("radar_", "intake_")


def _forget_personal_state() -> None:
    for key in [k for k in st.session_state if str(k).startswith(PERSONAL_KEY_PREFIXES)]:
        st.session_state.pop(key, None)


def sign_in(user_id: str) -> None:
    """Remember who signed in, and start them with a clean slate."""
    _forget_personal_state()
    st.session_state.user_id = user_id


def sign_out() -> None:
    """Forget everything about the signed-in user in this browser tab."""
    _forget_personal_state()
    st.session_state.pop("user_id", None)
    st.session_state.pop(
        "guest_visit", None
    )  # the guest's place is given back by the caller; the key must not outlive the visit


def current_user() -> UserContext | None:
    """The signed-in user as a UserContext, or None if nobody is signed in."""
    user_id = st.session_state.get("user_id")
    if not user_id:
        return None
    user = memory.get_user(user_id)
    if user is None:  # the user was deleted by an admin meanwhile
        sign_out()
        return None
    return UserContext(user.user_id, user.display_name, user.role, user.answer_style)
