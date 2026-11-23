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
INK = "#19181B"  # main text (Radian ink)
MUTED = "#5E6470"  # secondary text (4.5:1 or better on white)
ACCENT = "#623DF5"  # Radian violet
ACCENT_SOFT = "#F1EEFE"  # light violet background

CSS = f"""
<style>
/* A comfortable reading width on wide screens */
.block-container {{ max-width: 1200px; padding-top: 2rem; }}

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

/* Small status pills (used in the light sidebar) */
.ih-pill {{
    display: inline-flex; align-items: center; gap: 0.45rem;
    font-size: 0.82rem; padding: 0.25rem 0.7rem; border-radius: 999px;
}}
.ih-pill-ok {{ background: #ECFDF3; color: #067647; }}
.ih-pill-warn {{ background: #FFFAEB; color: #B54708; }}
.ih-dot {{ width: 0.5rem; height: 0.5rem; border-radius: 50%; background: currentColor; }}

/* Summary tiles (the Risk Radar page): a white card, a small label, a big number */
.rr-kpis {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 16px; margin: 0.25rem 0 1.25rem 0;
}}
.rr-kpi {{
    background: #FFFFFF; border-radius: 12px; padding: 16px 20px;
    box-shadow: inset 0 0 0 1px #E9EAEC, 0 1px 1px rgba(25, 24, 27, 0.04);
}}
.rr-kpi-label {{ font-size: 12px; line-height: 16px; color: {MUTED}; }}
.rr-kpi-value {{ font-size: 28px; line-height: 36px; font-weight: 500; color: {INK}; }}
.rr-kpi-caption {{ font-size: 12px; line-height: 16px; color: {MUTED}; }}
.rr-kpi-urgent .rr-kpi-value {{ color: #B42318; }}

/* Delivery tiles: a bar with a target tick, and a status WORD (colour is never the only signal) */
.rr-bar {{
    position: relative; height: 8px; background: #E9EAEC;
    border-radius: 4px; margin: 8px 0 8px 0;
}}
.rr-bar-fill {{ height: 8px; border-radius: 4px; }}
.rr-bar-target {{ position: absolute; top: -3px; width: 2px; height: 14px; background: {INK}; }}
.rr-status {{ font-weight: 600; }}
.rr-s-good {{ color: #067647; }}
.rr-s-warn {{ color: #B54708; }}
.rr-s-bad {{ color: #B42318; }}
.rr-s-none {{ color: {MUTED}; }}
.rr-bar-fill.rr-s-good {{ background: #067647; }}
.rr-bar-fill.rr-s-warn {{ background: #B54708; }}
.rr-bar-fill.rr-s-bad {{ background: #B42318; }}
.rr-bar-fill.rr-s-none {{ background: #9AA0A6; }}
</style>
"""


def apply_styles() -> None:
    """Add the CSS to the page. Call once, at the top of the app."""
    st.markdown(CSS, unsafe_allow_html=True)
