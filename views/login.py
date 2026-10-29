"""
views/login.py - the sign-in page (the only page shown before signing in).

Optional task (medium 4): user authentication and personalisation.
Each user gets their own conversations, preferences, answer style and
feedback history.
"""

import streamlit as st

from app import memory
from app.config import ADMIN_PASSWORD, ADMIN_USERNAME
from app.ui.components import page_header
from app.ui.session import sign_in

page_header("Sign in", "Sign in to ask questions about your company data.")

# No users yet and no admin password in .env: explain how to start.
if memory.count_users() == 0 and not ADMIN_PASSWORD:
    st.info(
        "No users exist yet. Add INSIGHTHUB_ADMIN_PASSWORD=your-password to the .env file "
        f"and restart the app. Then sign in as '{ADMIN_USERNAME}' and create the other users "
        "on the Admin page.",
        icon=":material/info:",
    )
    st.stop()

# st.form: the page only reruns when the button is pressed, not on every key.
with st.form("sign_in", border=True):
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    submitted = st.form_submit_button("Sign in", type="primary")

if submitted:
    user = memory.check_login(username, password)
    if user is None:
        # The same message for "wrong username" and "wrong password", so the
        # page does not reveal which usernames exist.
        st.error("Wrong username or password.")
    else:
        sign_in(user.user_id)
        st.rerun()  # restart so the full app (all pages) appears

st.caption("No account yet? Ask your InsightHub admin to create one for you.")
