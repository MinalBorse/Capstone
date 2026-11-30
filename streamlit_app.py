"""
streamlit_app.py - the starting point of the user interface.

Run it with:
    uv run streamlit run streamlit_app.py

What this file does:
  1. sets up the page (title, layout, logo, styles)
  2. shows ONLY the sign-in page until someone signs in
  3. after sign-in: lists the pages this person may use (see radar/nav.py)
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
    1. Here: the Admin page is only REGISTERED for admins (radar/nav.py). For anybody else it does
       not exist at all, so typing its web address cannot open it.
    2. views/radar_admin.py checks the role again, as a backup, in case lock 1 is ever changed
       by mistake (defence in depth).
"""

import logging

import streamlit as st

from app import memory
from app.config import ADMIN_PASSWORD, APP_NAME, ConfigError, get_api_key, langsmith_enabled
from app.ui.components import status_pill
from app.ui.session import current_user, sign_out
from app.ui.styles import apply_styles
from radar import guests  # looking around without a password (off unless switched on)
from radar.config import EBIKE_DB_PATH  # the practice factory data the radar reads
from radar.context import context_for  # the user's department and role (capstone)
from radar.nav import GROUP_ORDER, page_specs  # which radar pages a person sees

# Show log messages (for developers) in the terminal where Streamlit runs.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# ---------------------------------------------------------------------------
# 1. Page setup (must be the first Streamlit command)
# ---------------------------------------------------------------------------
st.set_page_config(page_title=APP_NAME, page_icon="assets/icon.svg", layout="wide")
# The logo at the top of the sidebar (the small icon is used when the sidebar is closed)
st.logo(
    "assets/logo_steel.svg", icon_image="assets/icon.svg", size="large"
)  # light wordmark on the steel sidebar; violet icon on the light page
apply_styles()

# On the very first start, create the admin user from the .env password.
memory.ensure_admin_user(ADMIN_PASSWORD)

# ---------------------------------------------------------------------------
# 2. Not signed in: show only the sign-in page
# ---------------------------------------------------------------------------
user = current_user()
if (
    user is not None
    and guests.is_guest(user.user_id)
    and not guests.keep_place(st.session_state.get("guest_visit", ""))
):
    # The guest entry was switched off, or this visit was idle so long that its place
    # went to someone else.
    sign_out()
    st.session_state.guest_ended = True
    user = None
if user is None:
    st.navigation([st.Page("views/login.py", title="Sign in", icon=":material/login:")]).run()
    st.stop()  # nothing below this line runs until someone signs in
    # AUTHENTICATION: without a signed-in user, no other page even exists.

# ---------------------------------------------------------------------------
# 3. Signed in: the pages, in groups (which ones depends on department and role)
# ---------------------------------------------------------------------------
# Grouped as in the design canvas: Monitor, Performance, Desks, Governance, Help.
# Which pages a person sees depends on their department and role (see radar/nav.py).
# Alerts is the landing page.
radar_ctx = context_for(user)
pages = {}
radar_specs = page_specs(radar_ctx, user.role == "admin")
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
try:
    # expanded=True shows EVERY page. Without it Streamlit hides all pages after the
    # first 10 behind "View N more".
    current_page = st.navigation(pages, expanded=True)  # draws the grouped page menu in the sidebar
except TypeError:  # an older Streamlit has no "expanded" option: use the default menu
    current_page = st.navigation(pages)

# ---------------------------------------------------------------------------
# 4. Sidebar status (under the page menu): ONE short row, and only when something needs attention
# ---------------------------------------------------------------------------
with st.sidebar:
    if EBIKE_DB_PATH.exists():
        status_pill("Factory data connected")
    else:
        status_pill("Factory data missing: ask your admin", ok=False)
    try:
        get_api_key()  # raises ConfigError if the key is missing
    except ConfigError:
        status_pill("AI service not set up: ask your admin", ok=False)
    if langsmith_enabled():  # a person should know when their questions go to a tracing service
        status_pill("Tracing on: questions are recorded", ok=False)

# ---------------------------------------------------------------------------
# 5. Run the page the user selected (it may add its own sidebar sections)
# ---------------------------------------------------------------------------
current_page.run()


# ---------------------------------------------------------------------------
# 6. The user card, drawn LAST so it sits at the bottom of the sidebar
# ---------------------------------------------------------------------------
# The radar knows two answer lengths. The values are saved in the same place as before
# ("concise" and "detailed"); radar/context.py turns them into "short" and "detailed".
ANSWER_LENGTHS = {"concise": "Short answers", "detailed": "Detailed answers"}


def change_answer_length() -> None:
    """Save the answer length the user picked."""
    memory.set_answer_style(user.user_id, st.session_state.answer_length_choice)


with st.sidebar:
    st.divider()
    with st.expander(f"{user.display_name}", icon=":material/account_circle:"):
        # ONE identity line: who you are for the radar.
        is_guest = guests.is_guest(user.user_id)
        if is_guest and radar_ctx is not None:
            st.caption(f"Guest · {radar_ctx.department}")
            st.caption("You can look and ask. Nothing is sent or saved.")
        elif radar_ctx is not None:
            st.caption(f"{radar_ctx.department} · {radar_ctx.role}")
        else:
            st.caption("No department yet")
        # A guest profile is shared by everyone who uses it: a guest does not change its settings.
        if not is_guest:
            lengths = list(ANSWER_LENGTHS)
            st.selectbox(
                "Answer length",
                lengths,
                index=lengths.index("detailed") if user.answer_style == "detailed" else 0,
                format_func=lambda key: ANSWER_LENGTHS[key],
                key="answer_length_choice",
                on_change=change_answer_length,
                help="How long the radar's written answers are.",
            )
        if user.role == "admin":  # only the people who run the app need to know the model
            st.caption(f"AI model: {memory.current_model()}")
        if st.button(
            "Leave" if is_guest else "Sign out", icon=":material/logout:", width="stretch"
        ):
            if is_guest:
                guests.leave(
                    st.session_state.get("guest_visit", "")
                )  # the place is free for the next guest at once
            sign_out()
            st.rerun()
