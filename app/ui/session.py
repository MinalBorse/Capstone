"""
session.py - who is signed in, for the user interface.

Only the username is kept in st.session_state. Everything else (name, role,
answer style) is read fresh from memory.db, so a change (for example a new
answer style) shows up straight away.
"""

import streamlit as st

from app import memory
from app.context import UserContext


def sign_in(user_id: str) -> None:
    """Remember who signed in, and start them with an empty chat."""
    st.session_state.user_id = user_id
    st.session_state.pop("thread_id", None)  # pop = remove if present
    st.session_state.chat = []


def sign_out() -> None:
    """Forget everything about the signed-in user in this browser tab."""
    for key in ("user_id", "thread_id", "chat", "pending"):
        st.session_state.pop(key, None)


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
