"""
streamlit_app.py - the starting point of the user interface.

Run it with:
    uv run streamlit run streamlit_app.py

What this file does:
  1. sets up the page (title, layout, styles)
  2. shows ONLY the sign-in page until someone signs in
  3. after sign-in: lists the pages (Admin only for admins) and draws the
     sidebar every page shares
  4. runs the page the user picked

IMPORTANT Streamlit idea: every time the user clicks or types something,
Streamlit runs this whole script again from the top. Anything we want to
remember between those reruns must be stored in st.session_state.
"""

import logging

import streamlit as st

from app import memory
from app.config import (
    ADMIN_PASSWORD,
    ANSWER_STYLES,
    APP_NAME,
    APP_TAGLINE,
    ConfigError,
    get_api_key,
)
from app.database import database_exists
from app.ui.session import current_user, sign_out
from app.ui.styles import apply_styles

# Show log messages (for developers) in the terminal where Streamlit runs.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# ---------------------------------------------------------------------------
# 1. Page setup (must be the first Streamlit command)
# ---------------------------------------------------------------------------
st.set_page_config(page_title=APP_NAME, page_icon=":material/insights:", layout="wide")
apply_styles()

# Memory that survives reruns. setdefault only creates a key the FIRST time.
st.session_state.setdefault("chat", [])  # chat messages on the Ask page
st.session_state.setdefault("pending", None)  # a question picked from an example button

# On the very first start, create the admin user from the .env password.
memory.ensure_admin_user(ADMIN_PASSWORD)

# ---------------------------------------------------------------------------
# 2. Not signed in: show only the sign-in page
# ---------------------------------------------------------------------------
user = current_user()
if user is None:
    st.navigation([st.Page("views/login.py", title="Sign in", icon=":material/login:")]).run()
    st.stop()  # nothing below this line runs until someone signs in

# ---------------------------------------------------------------------------
# 3. Signed in: the pages (Admin only for admins)
# ---------------------------------------------------------------------------
pages = [
    st.Page("views/ask.py", title="Ask", icon=":material/chat:", default=True),
    st.Page("views/overview.py", title="Data overview", icon=":material/monitoring:"),
    st.Page("views/catalog.py", title="Metric catalog", icon=":material/menu_book:"),
    st.Page("views/guide.py", title="How it works", icon=":material/help:"),
]
if user.role == "admin":
    pages.append(st.Page("views/admin.py", title="Admin", icon=":material/admin_panel_settings:"))
current_page = st.navigation(pages)  # draws the page menu in the sidebar


def change_answer_style() -> None:
    """Save the answer style the user picked in the sidebar."""
    memory.set_answer_style(user.user_id, st.session_state.answer_style_choice)


# ---------------------------------------------------------------------------
# 4. Sidebar shared by every page (drawn below the page menu)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"### {APP_NAME}")
    st.caption(APP_TAGLINE)

    # Show at a glance whether the app is ready to use.
    if not database_exists():
        st.error(
            "Database not found. Run: uv run python data/seed_mini.py", icon=":material/error:"
        )
    try:
        get_api_key()  # raises ConfigError if the key is missing
    except ConfigError:
        st.warning("API key missing: the Ask page will not work.", icon=":material/key:")

    # Personalisation: who is signed in, and how they like their answers.
    with st.expander(f"Signed in as {user.display_name}", icon=":material/person:"):
        styles = list(ANSWER_STYLES)
        st.selectbox(
            "Answer style",
            styles,
            index=styles.index(user.answer_style) if user.answer_style in styles else 0,
            format_func=lambda key: ANSWER_STYLES[key].split(":")[
                0
            ],  # show "Concise", not the full text
            key="answer_style_choice",
            on_change=change_answer_style,
        )
        st.caption(f"AI model: {memory.current_model()}")
        if st.button("Sign out", icon=":material/logout:"):
            sign_out()
            st.rerun()

# ---------------------------------------------------------------------------
# 5. Run the page the user selected
# ---------------------------------------------------------------------------
current_page.run()
