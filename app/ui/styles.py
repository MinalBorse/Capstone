"""
styles.py - the app's look (fonts, spacing, the evidence-trail style).

Streamlit already gives us a clean layout. We only add a few touches:
  - IBM Plex Sans: a calm, technical typeface that suits a data tool
  - IBM Plex Mono for SQL code
  - styling for our own small HTML pieces (page header, evidence steps)

The main colours are set in .streamlit/config.toml (the theme).
"""

import streamlit as st

# Colours used in the CSS below (also listed in .streamlit/config.toml)
INK = "#1B2330"  # main text
MUTED = "#5A6577"  # secondary text
ACCENT = "#2952CC"  # cobalt blue: buttons, step numbers
ACCENT_SOFT = "#E4EAFB"
LINE = "#D8DEE7"  # thin borders

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap');

/* Use IBM Plex Sans for the whole app. Icons keep their own font. */
.stApp {{ font-family: 'IBM Plex Sans', system-ui, sans-serif; }}
.stApp h1, .stApp h2, .stApp h3 {{
    font-family: 'IBM Plex Sans', system-ui, sans-serif;
    letter-spacing: -0.01em;
}}
.stApp code, .stApp pre {{ font-family: 'IBM Plex Mono', ui-monospace, monospace; }}

/* Keep the reading width comfortable on wide screens */
.block-container {{ max-width: 980px; padding-top: 2.2rem; }}

/* Page header (our own HTML, see components.page_header) */
.ih-header h1 {{ font-size: 2rem; font-weight: 600; color: {INK}; margin: 0 0 0.25rem 0; }}
.ih-header p {{ color: {MUTED}; font-size: 1.02rem; margin: 0 0 1.2rem 0; max-width: 62ch; }}

/* One step of the evidence trail: a numbered marker + a short label */
.ih-step {{ display: flex; align-items: center; gap: 0.7rem; margin: 0.9rem 0 0.35rem 0; }}
.ih-step-no {{
    flex: none; width: 1.7rem; height: 1.7rem; border-radius: 50%;
    background: {ACCENT_SOFT}; color: {ACCENT};
    display: inline-flex; align-items: center; justify-content: center;
    font-weight: 600; font-size: 0.85rem;
}}
.ih-step-label {{ color: {INK}; font-weight: 500; }}

/* Small grey line under an answer: "6 steps, 14.2 s" */
.ih-meta {{ color: {MUTED}; font-size: 0.85rem; margin-top: 0.4rem; }}
</style>
"""


def apply_styles() -> None:
    """Add the CSS to the page. Call once, at the top of the app."""
    # unsafe_allow_html=True lets Streamlit insert our <style> tag.
    st.markdown(CSS, unsafe_allow_html=True)
