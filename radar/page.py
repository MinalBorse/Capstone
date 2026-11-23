# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/page.py - the start of every Risk Radar page: who is this, do they have a department, is the data there.

Every radar page calls start() first. It draws the page title and returns (user, ctx), or stops the page with a
plain message. The checks live in ONE place so that all seven pages behave the same.
"""

import streamlit as st

from app.ui.components import page_header
from app.ui.session import current_user
from radar import config
from radar.context import RadarContext, context_for


def start(title: str, subtitle: str, need_data: bool = True, admin_only: bool = False):
    """Draw the page title. Returns (user, ctx). Stops the page (st.stop) if the person may not be here."""
    user = current_user()  # streamlit_app.py only shows pages when someone is signed in
    page_header(title, subtitle, eyebrow="Risk Radar")
    if (
        admin_only and user.role != "admin"
    ):  # lock 2 (lock 1 is the menu): a typed address must not open an admin page
        st.error("This page is for admins.")
        st.stop()
    ctx = context_for(user)  # the user WITH a department and a role
    if ctx is None and not admin_only:  # a normal user nobody has assigned yet
        st.info(
            "You have no department yet. Ask an admin to assign one on the Departments and roles page."
        )
        st.stop()
    if ctx is not None:
        with st.sidebar:
            st.caption(f"Risk Radar: **{ctx.department}**, role **{ctx.role}**")
    if (
        need_data and not config.EBIKE_DB_PATH.exists()
    ):  # the practice data has not been created yet
        st.error(
            "The e-bike data is missing. Create it with: `uv run python datasets/ebike/generate.py`"
        )
        st.stop()
    return user, ctx


def require_department(ctx: RadarContext, allowed: tuple[str, ...], message: str) -> None:
    """Stop the page with a message if this department may not use it (lock 2 of 2, after the menu)."""
    if ctx.department not in allowed:
        st.info(message)
        st.stop()
