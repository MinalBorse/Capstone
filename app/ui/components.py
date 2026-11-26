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

# The AI ERP Manager banner (from the design canvas). DECORATION ONLY, fixed text written by us, aria-hidden: the flow of material as four stations on a conveyor line (vendor, stock, plant, customer) in blue line art, with an orange warning on the stock, plus small orange and blue squares and a thin steel conveyor line with yellow parts (one is red). The drawing is clearly visible but is only drawn when the banner's own column is wide enough.
_ICONS = {
    "truck": '<path d="M-12 -6 h14 v12 h-14 z M2 -2 h7 l4 4 v4 h-11 z"/><circle cx="-6" cy="8" r="3"/><circle cx="8" cy="8" r="3"/>',
    "factory": '<path d="M-12 10 V-2 l8 -5 v5 l8 -5 v5 l8 -5 V10 Z M6 -10 v-6 h5 v10"/>',
    "package": '<path d="M-11 -6 L0 -12 L11 -6 V6 L0 12 L-11 6 Z M-11 -6 L0 0 L11 -6 M0 0 V12"/>',
    "chart": '<path d="M-10 10 V-2 M-3 10 V-9 M4 10 V2 M11 10 V-5"/>',
    "warehouse": '<path d="M-12 10 V-3 L0 -11 L12 -3 V10 Z M-5 10 V2 h10 v8"/>',
    "users": '<circle cx="-5" cy="-5" r="4"/><circle cx="7" cy="-3" r="3"/><path d="M-13 10 c0 -6 4 -9 8 -9 s8 3 8 9 M4 10 c0 -4 2 -6 5 -6 s5 2 5 6"/>',
}
_STATIONS = (
    (40, "truck", "Vendor"),
    (120, "warehouse", "Stock"),
    (200, "factory", "Plant"),
    (280, "package", "Customer"),
)


def _chain_svg() -> str:
    """The flow of material as four stations on a conveyor line, with a warning on the stock: what the app watches, drawn once."""
    parts = ["<svg aria-hidden='true' viewBox='0 0 320 84'>"]
    parts.append(
        "<line x1='40' y1='38' x2='280' y2='38' stroke='#8FB4EA' stroke-width='2' stroke-dasharray='5 5'/>"
    )
    for x in (80, 160, 240):
        parts.append(
            f"<path d='M{x - 3} 34 L{x + 3} 38 L{x - 3} 42' fill='none' stroke='#2F6FD6' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/>"
        )
    for x, name, label in _STATIONS:
        parts.append(
            f"<circle cx='{x}' cy='38' r='20' fill='#E8F1FD' stroke='#2F6FD6' stroke-width='2'/>"
        )
        parts.append(
            f"<g transform='translate({x} 38)' fill='none' stroke='#0B4DA2' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{_ICONS[name]}</g>"
        )
        parts.append(
            f"<text x='{x}' y='76' text-anchor='middle' font-family='Inter, sans-serif' font-size='11' fill='#3D4A5C'>{label}</text>"
        )
    parts.append(
        "<circle cx='136' cy='21' r='9' fill='#F39A1E' stroke='#FFFFFF' stroke-width='2'/>"
    )
    parts.append(
        "<text x='136' y='25.5' text-anchor='middle' font-family='Inter, sans-serif' font-weight='700' font-size='12' fill='#FFFFFF'>!</text>"
    )
    parts.append("</svg>")
    return "".join(parts)


BAND_SVG = _chain_svg()
BAND_DECOR = (
    "<span class='pl-sq pl-sq1'></span><span class='pl-sq pl-sq2'></span><span class='pl-sq pl-sq3'></span><span class='pl-sq pl-sq4'></span><span class='pl-sq pl-sq5'></span>"
    "<div class='pl-belt'><span class='pl-part pl-p1'></span><span class='pl-part pl-p2'></span><span class='pl-part pl-p3'></span><span class='pl-part pl-p4'></span><span class='pl-part pl-p5'></span></div>"
)


def page_header(title: str, subtitle: str, eyebrow: str = "", tagline: str = "") -> None:
    """Draw the AI ERP Manager banner: the brand line, the page title, an optional tagline and one line of explanation.

    html.escape() makes sure text is shown as text, never run as HTML. The page title stays the main heading (h1).
    """
    brand = "AI ERP Manager" + (f" · {html.escape(eyebrow)}" if eyebrow else "")
    line = f"<div class='pl-tagline'>{html.escape(tagline)}</div>" if tagline else ""
    st.markdown(
        f"<div class='pl-band'>{BAND_DECOR}{BAND_SVG}<div class='ih-header'><div class='ih-eyebrow'>{brand}</div>"
        f"<h1>{html.escape(title)}</h1>{line}<p>{html.escape(subtitle)}</p></div></div>",
        unsafe_allow_html=True,
    )


def status_pill(text: str, ok: bool = True) -> None:
    """A small rounded status label with a coloured dot."""
    kind = "ih-pill-ok" if ok else "ih-pill-warn"
    st.markdown(
        f"<span class='ih-pill {kind}'><span class='ih-dot'></span>{html.escape(text)}</span>",
        unsafe_allow_html=True,
    )
