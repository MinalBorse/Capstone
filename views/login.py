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

VIDEO TOURS (2026-12-04)
    A folded section under the card shows two films of the app (app/ui/tour.py). They play only
    when pressed, and they come from the app's own folder, so nothing is fetched from elsewhere.

KNOWN GAPS (2026-11-04)
    No limit on wrong password attempts, and no automatic sign-out yet.
"""

import base64
from pathlib import Path

import streamlit as st

from app import memory
from app.config import ADMIN_PASSWORD, ADMIN_USERNAME, APP_TAGLINE
from app.ui import tour
from app.ui.components import page_header
from app.ui.session import sign_in
from radar import guests, store

# THE BACKGROUND OF THIS PAGE ONLY: an original drawing (assets/login_background.svg) of crates
# on platforms linked by routes, on dark navy. It is put into the page as text, so nothing is
# fetched from anywhere. The style block is written only while this page is shown, so every
# other page keeps its light background. The form gets a white card and the note a light
# colour, so both stay readable.
NAVY = "#0A1030"
NOTE = "#D5DBE1"
# A message box is made for a light page: on the dark picture "Wrong username or password" was
# dark red on dark red, hard to read (the author's screenshot of 2026-12-01). On this page it
# gets a white card, like the form.
ALERT_CSS = (
    '[data-testid="stAlert"] { background: #FFFFFF; border-radius: 12px; '
    "box-shadow: 0 6px 18px rgba(0, 0, 0, 0.3); }"
)
_file = Path(__file__).resolve().parent.parent / "assets" / "login_background.svg"
_picture = base64.b64encode(_file.read_bytes()).decode()
_main = (
    f"background-color: {NAVY} !important; "
    f'background-image: url("data:image/svg+xml;base64,{_picture}") !important; '
    "background-size: cover !important; background-position: center !important; "
    "background-repeat: no-repeat !important;"
)
_card = "background: #FFFFFF; border-radius: 12px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);"
st.markdown(
    "<style>"
    f'[data-testid="stApp"] {{ background: {NAVY}; }} '
    '[data-testid="stHeader"] { background: transparent; } '
    f'[data-testid="stMain"] {{ {_main} }} '
    f'[data-testid="stForm"] {{ {_card} }} '
    f".login-note {{ color: {NOTE}; font-size: 0.875rem; margin: 0.4rem 0 0 0; }} "
    f"{ALERT_CSS}"
    f' [data-testid="stExpander"] {{ {_card} }}'  # the folded video tours: a white card too
    "</style>",
    unsafe_allow_html=True,
)
# the light icon: this page is dark
st.logo("assets/logo_steel.svg", icon_image="assets/icon_steel.svg", size="large")

# Three columns with the middle one wider: a centred sign-in card.
_, middle, _ = st.columns([1, 1.4, 1])

with middle:
    st.write("")  # a little space above the card
    page_header(
        "Sign in",
        APP_TAGLINE,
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
        # A guest profile is entered with its button, never with a password: the button goes
        # through the count of places.
        user = (
            None
            if guests.is_guest(username.strip().lower())
            else memory.check_login(username, password)
        )
        if user is None:
            # The same message for "wrong username" and "wrong password", so the
            # page does not reveal which usernames exist.
            st.error("Wrong username or password.", icon=":material/error:")
        else:
            sign_in(user.user_id)
            st.rerun()  # restart so the full app (all pages) appears

    st.markdown(
        "<p class='login-note'>No account yet? Ask your admin to create one for you.</p>",
        unsafe_allow_html=True,
    )

    # THE VIDEO TOURS (app/ui/tour.py, added 2026-12-04 at the author's request): folded, so
    # the sign-in card stays the main thing; nothing plays until a person presses play, and the
    # films are served by the app itself, so no video site sees who opens this page.
    if tour.available("short") or tour.available("full"):
        st.write("")  # a little space between the note above and the tours
        with st.expander("New here? See what the app does", icon=":material/play_circle:"):
            tour.show_both()

    # GUESTS (radar/guests.py): look around without a password. Shown only when RADAR_GUESTS=on.
    if st.session_state.pop("guest_ended", False):
        st.info(
            "Your guest visit has ended. You can start a new one below, if a place is free.",
            icon=":material/info:",
        )
    if guests.enabled():
        st.write("")  # a little space between the note above and the guest card
        in_use, in_all = guests.places()
        with st.form("guest_entry", border=True):
            st.markdown("**Or look around as a guest**")
            st.caption(
                "No password. A guest can look and ask, but nothing is sent or saved. "
                f"At most {in_all} guests at the same time; "
                f"{in_use} of {in_all} places are in use now."
            )
            chosen = None
            for column, (guest_id, profile) in zip(
                st.columns(len(guests.PROFILES)), guests.PROFILES.items(), strict=True
            ):
                if column.form_submit_button(
                    profile["department"], help=f"See {profile['sees']}.", width="stretch"
                ):
                    chosen = guest_id
        if chosen:
            guests.ensure_accounts()
            visit = guests.take_place(chosen)
            if visit is None:
                store.log_event(chosen, "guest refused", f"all {in_all} guest places were in use")
                st.warning(
                    f"All {in_all} guest places are in use. Please try again in a few minutes.",
                    icon=":material/hourglass:",
                )
            else:
                sign_in(chosen)
                st.session_state.guest_visit = visit
                store.log_event(
                    chosen,
                    "guest signed in",
                    f"{guests.PROFILES[chosen]['department']}; "
                    f"{in_use + 1} of {in_all} places in use",
                )
                st.rerun()
