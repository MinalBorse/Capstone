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
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@700&display=swap');  /* the headline font, loaded from Google Fonts like Inter */
[data-testid="stMain"] {
    background-image: linear-gradient(rgba(31, 40, 48, 0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(31, 40, 48, 0.045) 1px, transparent 1px);
    background-size: 24px 24px;
}
.pl-band {
    /* A SLIM strip (2026-11-26, after the author's feedback: the work comes first, the design stays in the background). It reserves NO width for the drawing:
       a first version kept 330px on the right, and in the narrow column of the sign-in page the text was squeezed to one letter per line. */
    position: relative; overflow: hidden; background: #FFFFFF; border-radius: 12px;
    padding: 0.7rem 1.2rem 0.9rem 3.5rem; margin: 0 0 1rem 0;
    box-shadow: inset 0 0 0 1px #E9EAEC, 0 1px 1px rgba(25, 24, 27, 0.04);
    container-type: inline-size;
}
.pl-band svg { display: none; }
.pl-band .ih-header { position: relative; margin: 0; }
.pl-band .ih-eyebrow { color: #0B4DA2; font-family: Poppins, Inter, sans-serif; font-weight: 700; font-size: 0.68rem; letter-spacing: 0.04em; margin: 0; }
.pl-band h1 { font-family: Poppins, Inter, sans-serif; font-weight: 700; color: #0B4DA2; font-size: 1.35rem !important; line-height: 1.25; margin: 0.1rem 0 !important; padding: 0 !important; }
.pl-tagline { font-family: Poppins, Inter, sans-serif; font-weight: 700; color: #1F5FBF; font-size: 0.85rem; margin: 0 0 0.15rem 0; }
.pl-band p { color: #3D4A5C; font-size: 0.88rem; margin: 0; }
.pl-sq { position: absolute; display: block; }
.pl-sq1 { left: 0; top: 0; width: 24px; height: 18px; background: #F39A1E; }
.pl-sq2 { left: 26px; top: 0; width: 10px; height: 10px; background: #FDBB6D; }
.pl-sq3 { left: 0; top: 20px; width: 13px; height: 13px; background: #FDBB6D; }
.pl-sq4 { left: 16px; top: 12px; width: 18px; height: 18px; background: #5B83C2; }
.pl-sq5 { left: 36px; top: 20px; width: 6px; height: 6px; background: #1F5FBF; }
.pl-belt { position: absolute; left: 0; right: 0; bottom: 0; height: 5px; background: #1F2830; }
.pl-part { position: absolute; bottom: 0; width: 14px; height: 5px; background: #F2B705; }
.pl-p1 { left: 12%; }
.pl-p2 { left: 30%; }
.pl-p3 { left: 48%; }
.pl-p4 { left: 70%; background: #E5484D; }
.pl-p5 { left: 88%; }
@container (min-width: 760px) {
    /* The drawing is CLEARLY visible, but only when the banner's own column is wide enough; only then is room kept for it. In a narrow column (the sign-in page) it is simply not drawn. */
    .pl-band svg { display: block; position: absolute; right: 18px; top: 50%; transform: translateY(-54%); width: 300px; height: 79px; pointer-events: none; }
    .pl-band .ih-header { padding-right: 330px; }
}
.rr-kpi-value { font-family: 'JetBrains Mono', ui-monospace, monospace; }
.rr-kpi-good .rr-kpi-value { color: #067647; }
/* THE BRIEFING CARDS: the number large, the level in words, the next step */
.rr-brief { display: flex; gap: 1rem; align-items: flex-start; background: #FFFFFF; border-radius: 10px; padding: 0.85rem 1rem; margin: 0 0 0.35rem 0; border-left: 5px solid #98A2B3; box-shadow: inset 0 0 0 1px #E9EAEC; }
.rr-brief-num { font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: 2rem; font-weight: 600; line-height: 1.1; min-width: 3.2rem; text-align: right; color: #19181B; }
.rr-brief-body { flex: 1; min-width: 0; }
.rr-brief-head { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
.rr-brief-label { font-weight: 600; font-size: 1rem; color: #19181B; }
.rr-brief-level { font-size: 0.72rem; font-weight: 700; letter-spacing: 0.03em; text-transform: uppercase; padding: 0.1rem 0.5rem; border-radius: 999px; background: #F2F4F7; color: #344054; }
.rr-brief-detail { color: #475467; font-size: 0.92rem; margin-top: 0.15rem; }
.rr-brief-next { color: #19181B; font-size: 0.92rem; margin-top: 0.3rem; }
.rr-brief-act { border-left-color: #B42318; }
.rr-brief-act .rr-brief-num { color: #B42318; }
.rr-brief-act .rr-brief-level { background: #FEE4E2; color: #912018; }
.rr-brief-watch { border-left-color: #B54708; }
.rr-brief-watch .rr-brief-num { color: #B54708; }
.rr-brief-watch .rr-brief-level { background: #FEF0C7; color: #93370D; }
.rr-brief-fine { border-left-color: #067647; }
.rr-brief-fine .rr-brief-num { color: #067647; }
.rr-brief-fine .rr-brief-level { background: #D1FADF; color: #05603A; }
.rr-brief-info { border-left-color: #1F5FBF; }
.rr-brief-info .rr-brief-num { color: #0B4DA2; }
.rr-brief-info .rr-brief-level { background: #E8F1FD; color: #0B4DA2; }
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
