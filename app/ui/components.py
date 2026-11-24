"""
components.py - the two small pieces of the user interface that every page shares.

page_header()  draws a small label, the big title and one line of explanation.
status_pill()  draws a small rounded status label with a coloured dot.

THE CONCEPTS USED HERE
    Safety: no HTML tricks -> every text put into HTML goes through html.escape(),
                              so text like "<script>" is SHOWN, never RUN (XSS)
"""

import html

import streamlit as st


def page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Draw a small label, the big title and one line of explanation.

    html.escape() makes sure text is shown as text, never run as HTML.
    """
    label = f"<div class='ih-eyebrow'>{html.escape(eyebrow)}</div>" if eyebrow else ""
    st.markdown(
        f"<div class='ih-header'>{label}<h1>{html.escape(title)}</h1>"
        f"<p>{html.escape(subtitle)}</p></div>",
        unsafe_allow_html=True,
    )


def status_pill(text: str, ok: bool = True) -> None:
    """A small rounded status label with a coloured dot."""
    kind = "ih-pill-ok" if ok else "ih-pill-warn"
    st.markdown(
        f"<span class='ih-pill {kind}'><span class='ih-dot'></span>{html.escape(text)}</span>",
        unsafe_allow_html=True,
    )
