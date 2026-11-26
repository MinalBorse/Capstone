"""
views/login.py - the sign-in page (the only page shown before signing in).

Optional task (medium 4): user authentication and personalisation.
Each user gets their own conversations, preferences, answer style and
feedback history.

SECURITY
    - Passwords are checked by memory.check_login(): a salted hash, compared
      in constant time. The password itself is never stored.
    - The same message for a wrong name AND a wrong password, so nobody can
      find out which usernames exist.

KNOWN GAPS (2026-11-04)
    No limit on wrong password attempts, and no automatic sign-out yet.
"""

import streamlit as st

from app import memory
from app.config import ADMIN_PASSWORD, ADMIN_USERNAME, APP_TAGLINE
from app.ui.components import page_header
from app.ui.session import sign_in

# Three columns with the middle one wider: a centred sign-in card.
_, middle, _ = st.columns([1, 1.4, 1])

with middle:
    st.write("")  # a little space above the card
    page_header(
        "Welcome to InsightHub",
        APP_TAGLINE,
        eyebrow="Sign in",
        tagline="How AI in ERP is transforming business, supply chain and logistics",
    )

    # No users yet and no admin password in .env: explain how to start.
    if memory.count_users() == 0 and not ADMIN_PASSWORD:
        st.info(
            "No users exist yet. Add INSIGHTHUB_ADMIN_PASSWORD=your-password to the .env "
            f"file and restart the app. Then sign in as '{ADMIN_USERNAME}' and create the "
            "other users on the Admin page.",
            icon=":material/info:",
        )
        st.stop()

    # st.form: the page only reruns when the button is pressed, not on every key.
    with st.form("sign_in", border=True):
        username = st.text_input("Username", placeholder="e.g. maria")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button(
            "Sign in", type="primary", icon=":material/login:", width="stretch"
        )

    if submitted:
        user = memory.check_login(username, password)
        if user is None:
            # The same message for "wrong username" and "wrong password", so the
            # page does not reveal which usernames exist.
            st.error("Wrong username or password.", icon=":material/error:")
        else:
            sign_in(user.user_id)
            st.rerun()  # restart so the full app (all pages) appears

    st.caption("No account yet? Ask your InsightHub admin to create one for you.")
