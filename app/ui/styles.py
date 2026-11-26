# ruff: noqa: E501  (long lines are kept on purpose: the CSS and the skyline are one rule or one shape per line)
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


STEEL = "#1F2830"  # the plant header band and the part tags
YELLOW = "#F2B705"  # safety yellow: the part-number text and the hazard stripe

FACTORY_CSS = """
<style>
/* THE FACTORY LOOK (from the design canvas): a faint blueprint grid, the plant header band, status lamps, a hazard stripe, part tags and the material flow */
[data-testid="stMain"] {
    background-image: linear-gradient(rgba(31, 40, 48, 0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(31, 40, 48, 0.045) 1px, transparent 1px);
    background-size: 24px 24px;
}
.pl-band {
    position: relative; overflow: hidden; background: #1F2830; border-radius: 12px;
    padding: 1.35rem 1.6rem 3.4rem 1.6rem; margin: 0 0 1.2rem 0; min-height: 150px;
}
.pl-band svg { position: absolute; left: 0; top: 0; width: 100%; height: 100%; }
.pl-band .ih-header { position: relative; margin: 0; }
.pl-band .ih-eyebrow { color: #C3CBD3; }
.pl-band h1 { color: #FFFFFF; }
.pl-band p { color: #D5DBE1; }
.rr-kpi-value { font-family: 'JetBrains Mono', ui-monospace, monospace; }
.pl-tag {
    font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: 12px; font-weight: 500;
    padding: 2px 6px; border-radius: 4px; background: #1F2830; color: #F2B705;
}
.pl-hazard {
    height: 8px; border-radius: 8px 8px 0 0; margin-bottom: -6px;
    background: repeating-linear-gradient(-45deg, #F2B705 0px, #F2B705 12px, #1F2830 12px, #1F2830 24px);
}
.pl-lamps {
    display: flex; flex-wrap: wrap; gap: 10px 28px; align-items: center; margin: 0.25rem 0 1rem 0;
    background: #FFFFFF; border-radius: 12px; padding: 12px 20px; box-shadow: inset 0 0 0 1px #E9EAEC, 0 1px 1px rgba(25, 24, 27, 0.04);
}
.pl-lamp { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; color: #19181B; }
.pl-dot { width: 14px; height: 14px; border-radius: 50%; display: inline-block; }
.pl-d-ok { background: #067647; box-shadow: 0 0 0 4px #ECFDF3; }
.pl-d-warn { background: #B54708; box-shadow: 0 0 0 4px #FFFAEB; }
.pl-d-bad { background: #B42318; box-shadow: 0 0 0 4px #FEF3F2; }
.pl-d-neutral { background: #8A949E; box-shadow: 0 0 0 4px #F2F4F7; }
.pl-flow {
    display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; margin: 0.25rem 0 0.5rem 0;
}
.pl-station {
    flex: 1 1 180px; min-width: 0; background: #F7F7F8; border-radius: 10px; padding: 12px 14px;
    box-shadow: inset 0 0 0 1px #E9EAEC; display: flex; flex-direction: column; gap: 6px;
}
.pl-station-label { font-size: 14px; font-weight: 500; color: #19181B; }
.pl-status { font-size: 13px; font-weight: 600; }
.pl-t-ok { color: #067647; }
.pl-t-warn { color: #B54708; }
.pl-t-bad { color: #B42318; }
.pl-t-neutral { color: #5E6470; }
.pl-link { flex: 0 1 56px; min-width: 24px; align-self: center; height: 4px; }
.pl-l-neutral { background: repeating-linear-gradient(90deg, #8A949E 0px, #8A949E 10px, transparent 10px, transparent 16px); }
.pl-l-ok { background: repeating-linear-gradient(90deg, #067647 0px, #067647 10px, transparent 10px, transparent 16px); }
.pl-l-warn { background: repeating-linear-gradient(90deg, #B54708 0px, #B54708 10px, transparent 10px, transparent 16px); }
.pl-l-bad { background: repeating-linear-gradient(90deg, #B42318 0px, #B42318 10px, transparent 10px, transparent 16px); }
</style>
"""


def apply_styles() -> None:
    """Add the CSS to the page. Call once, at the top of the app."""
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(FACTORY_CSS, unsafe_allow_html=True)
