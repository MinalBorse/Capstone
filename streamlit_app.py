"""
streamlit_app.py - the starting point of the user interface.

Run it with:
    uv run streamlit run streamlit_app.py

What this file does:
  1. sets up the page (title, layout, logo, styles)
  2. shows ONLY the sign-in page until someone signs in
  3. after sign-in: lists the pages (Admin only for admins)
  4. runs the page the user picked
  5. draws the signed-in user's card at the bottom of the sidebar

IMPORTANT Streamlit idea: every time the user clicks or types something,
Streamlit runs this whole script again from the top. Anything we want to
remember between those reruns must be stored in st.session_state.

THE CONCEPTS USED HERE
    A front-end library   -> Streamlit: pages, navigation, session state  (evaluation criterion)
    Authentication        -> only the sign-in page until someone signs in  (optional task)
    Roles                 -> the Admin page is only listed for admins     (optional task)
    The first key         -> ensure_admin_user: the first admin, from .env

SECURITY: TWO LOCKS ON THE ADMIN PAGE
    1. Here: the Admin page is only REGISTERED for admins. For a manager it
       does not exist at all, so typing its web address cannot open it
       (tested 2026-11-04: Streamlit knows only the 4 other pages).
    2. views/admin.py checks the role again, as a backup, in case lock 1 is
       ever changed by mistake (defence in depth).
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
from app.ui.components import status_pill
from app.ui.session import current_user, sign_out
from app.ui.styles import apply_styles
from radar.context import context_for  # the user's department and role (capstone)
from radar.nav import GROUP_ORDER, page_specs  # which radar pages a person sees

# Show log messages (for developers) in the terminal where Streamlit runs.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# ---------------------------------------------------------------------------
# 1. Page setup (must be the first Streamlit command)
# ---------------------------------------------------------------------------
st.set_page_config(page_title=APP_NAME, page_icon="assets/icon.svg", layout="wide")
# The logo at the top of the sidebar (the small icon is used when the sidebar is closed)
st.logo("assets/logo.svg", icon_image="assets/icon.svg", size="large")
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
    # AUTHENTICATION: without a signed-in user, no other page even exists.

# ---------------------------------------------------------------------------
# 3. Signed in: the pages, in groups (Admin only for admins)
# ---------------------------------------------------------------------------
# The Risk Radar pages first (the capstone), grouped as in the design canvas:
# Monitor, Desks, Governance. Which pages a person sees depends on their department
# and role (see radar/nav.py). Alerts is the landing page.
pages = {}
radar_specs = page_specs(context_for(user), user.role == "admin")
for group in GROUP_ORDER:
    group_pages = [
        st.Page(
            spec["path"],
            title=spec["title"],
            icon=spec["icon"],
            url_path=spec["url_path"],
            default=(spec["key"] == "alerts"),
        )
        for spec in radar_specs
        if spec["group"] == group
    ]
    if group_pages:
        pages[group] = group_pages
# The InsightHub pages (Sprint 3) after them, unchanged.
pages["Analyse"] = [
    st.Page("views/ask.py", title="Ask", icon=":material/chat:"),
    st.Page("views/overview.py", title="Data overview", icon=":material/monitoring:"),
]
pages["Learn"] = [
    st.Page(
        "views/metric_catalog.py",
        title="Metric catalog",
        icon=":material/menu_book:",
        url_path="catalog",  # keeps the old web address: /catalog
    ),
    st.Page("views/guide.py", title="How it works", icon=":material/help:"),
]
# ROLES, lock 1 of 2: only admins get the "Manage" group (see views/admin.py for lock 2).
if user.role == "admin":
    pages["Manage"] = [
        st.Page("views/admin.py", title="Admin", icon=":material/admin_panel_settings:")
    ]
try:
    # expanded=True shows EVERY page. Without it Streamlit hides all pages after the
    # first 10 behind "View N more", which would hide Metric catalog, How it works and Admin.
    current_page = st.navigation(pages, expanded=True)  # draws the grouped page menu in the sidebar
except TypeError:  # an older Streamlit has no "expanded" option: use the default menu
    current_page = st.navigation(pages)

# ---------------------------------------------------------------------------
# 4. Sidebar status (under the page menu)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.caption(APP_TAGLINE)
    if database_exists():
        status_pill("Company data connected")
    else:
        status_pill("Company data missing: contact your admin", ok=False)
    try:
        get_api_key()  # raises ConfigError if the key is missing
    except ConfigError:
        status_pill("AI service not set up: contact your admin", ok=False)

# ---------------------------------------------------------------------------
# 5. Run the page the user selected (it may add its own sidebar sections)
# ---------------------------------------------------------------------------
current_page.run()


# ---------------------------------------------------------------------------
# 6. The user card, drawn LAST so it sits at the bottom of the sidebar
# ---------------------------------------------------------------------------
def change_answer_style() -> None:
    """Save the answer style the user picked."""
    memory.set_answer_style(user.user_id, st.session_state.answer_style_choice)


with st.sidebar:
    st.divider()
    with st.expander(f"{user.display_name}", icon=":material/account_circle:"):
        st.caption(f"Signed in as {user.user_id} · {user.role}")
        styles = list(ANSWER_STYLES)
        st.selectbox(
            "Answer style",
            styles,
            index=styles.index(user.answer_style) if user.answer_style in styles else 0,
            # show "Concise", not the full instruction text
            format_func=lambda key: ANSWER_STYLES[key].split(":")[0],
            key="answer_style_choice",
            on_change=change_answer_style,
        )
        st.caption(f"AI model: {memory.current_model()}")
        if st.button("Sign out", icon=":material/logout:", width="stretch"):
            sign_out()
            st.rerun()
