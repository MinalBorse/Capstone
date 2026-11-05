"""
styles.py - small style touches that the Streamlit theme cannot do by itself.

Most of the look (colours, fonts, rounded corners, the dark sidebar) is set in
.streamlit/config.toml. This file only styles OUR OWN small HTML pieces:
the page header, the numbered evidence steps and the status pills.

SAFETY NOTE
    The CSS here is fixed text, written by us. It never contains anything
    typed by a user or written by the AI, so unsafe_allow_html is safe here.
"""

import streamlit as st

# The same colours as in .streamlit/config.toml
INK = "#16202B"  # main text
MUTED = "#4A5668"  # secondary text
ACCENT = "#1F4FD1"  # cobalt blue
ACCENT_SOFT = "#E8EEFC"  # light blue background

CSS = f"""
<style>
/* A comfortable reading width on wide screens */
.block-container {{ max-width: 1040px; padding-top: 2rem; }}

/* Page header: a small label, a big title and one line of explanation */
.ih-header {{ margin-bottom: 1.2rem; }}
.ih-eyebrow {{
    font-size: 0.78rem; font-weight: 600; letter-spacing: 0.08em;
    text-transform: uppercase; color: {MUTED}; margin-bottom: 0.2rem;
}}
.ih-header h1 {{
    font-size: 2rem; font-weight: 700; color: {INK};
    margin: 0 0 0.3rem 0; padding: 0;
}}
.ih-header p {{ color: {MUTED}; font-size: 1rem; margin: 0; max-width: 64ch; }}

/* One step of the evidence trail: a numbered circle + a short label */
.ih-step {{ display: flex; align-items: center; gap: 0.7rem; margin: 1rem 0 0.4rem 0; }}
.ih-step-no {{
    flex: none; width: 1.75rem; height: 1.75rem; border-radius: 50%;
    background: {ACCENT_SOFT}; color: {ACCENT};
    display: inline-flex; align-items: center; justify-content: center;
    font-weight: 600; font-size: 0.85rem;
}}
.ih-step-label {{ color: {INK}; font-weight: 500; }}

/* Small status pills (used in the dark sidebar) */
.ih-pill {{
    display: inline-flex; align-items: center; gap: 0.45rem;
    font-size: 0.82rem; padding: 0.25rem 0.7rem; border-radius: 999px;
}}
.ih-pill-ok {{ background: rgba(46, 160, 98, 0.18); color: #9BE3B9; }}
.ih-pill-warn {{ background: rgba(245, 158, 11, 0.20); color: #FCD38D; }}
.ih-dot {{ width: 0.5rem; height: 0.5rem; border-radius: 50%; background: currentColor; }}
</style>
"""


def apply_styles() -> None:
    """Add the CSS to the page. Call once, at the top of the app."""
    st.markdown(CSS, unsafe_allow_html=True)
