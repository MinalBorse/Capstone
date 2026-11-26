# ruff: noqa: E501  (long lines are kept on purpose: the CSS and the skyline are one rule or one shape per line)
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

# The factory skyline behind the page title (fixed text, written by us, decoration only: aria-hidden). Sawtooth roofs, two chimneys with safety-yellow bands,
# a crane and a conveyor belt of yellow parts; one part is red. It is drawn in low-contrast steel tones so that it never competes with the title.
BAND_SVG = (
    "<svg aria-hidden='true' viewBox='0 0 1200 184' preserveAspectRatio='xMidYMax slice'>"
    "<rect x='0' y='158' width='1200' height='26' fill='#18202A'/>"
    "<path d='M640 158 V58 H772 M740 58 V92' stroke='#34424F' stroke-width='5' fill='none'/>"
    "<path d='M700 158 V108 L740 82 V108 L780 82 V108 L820 82 V108 L860 82 V158 Z' fill='#2A3540'/>"
    "<rect x='880' y='110' width='190' height='48' fill='#2A3540'/>"
    "<rect x='1086' y='38' width='20' height='120' fill='#2F3C48'/><rect x='1086' y='38' width='20' height='9' fill='#F2B705'/>"
    "<rect x='1120' y='66' width='16' height='92' fill='#2F3C48'/><rect x='1120' y='66' width='16' height='8' fill='#F2B705'/>"
    "<rect x='0' y='146' width='1200' height='7' fill='#33414E'/>"
    "<rect x='150' y='128' width='26' height='18' fill='#F2B705'/><rect x='290' y='128' width='26' height='18' fill='#F2B705'/>"
    "<rect x='430' y='128' width='26' height='18' fill='#F2B705'/><rect x='560' y='128' width='26' height='18' fill='#E5484D'/>"
    "</svg>"
)


def page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Draw a small label, the big title and one line of explanation.

    html.escape() makes sure text is shown as text, never run as HTML.
    """
    label = f"<div class='ih-eyebrow'>{html.escape(eyebrow)}</div>" if eyebrow else ""
    st.markdown(
        f"<div class='pl-band'>{BAND_SVG}<div class='ih-header'>{label}<h1>{html.escape(title)}</h1>"
        f"<p>{html.escape(subtitle)}</p></div></div>",
        unsafe_allow_html=True,
    )


def status_pill(text: str, ok: bool = True) -> None:
    """A small rounded status label with a coloured dot."""
    kind = "ih-pill-ok" if ok else "ih-pill-warn"
    st.markdown(
        f"<span class='ih-pill {kind}'><span class='ih-dot'></span>{html.escape(text)}</span>",
        unsafe_allow_html=True,
    )
