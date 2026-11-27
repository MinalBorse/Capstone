# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The sign-in page has a dark picture behind it (added 2026-11-27 at the author's request). It is an original drawing, it belongs to that page only, and the form and the note stay readable on it."""

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
PICTURE = (ROOT / "assets" / "login_background.svg").read_text(encoding="utf-8")
PAGE = (ROOT / "views" / "login.py").read_text(encoding="utf-8")


def luminance(colour: str) -> float:
    parts = [int(colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_the_picture_is_a_small_drawing_of_our_own_with_no_text_no_script_and_no_link_to_anywhere():
    assert len(PICTURE) < 20_000 and PICTURE.startswith("<svg") and PICTURE.count("<polygon") > 30
    assert (
        "<text" not in PICTURE
        and "<script" not in PICTURE.lower()
        and "<image" not in PICTURE
        and "href" not in PICTURE
    )
    assert (
        PICTURE.count("http") == 1 and 'xmlns="http://www.w3.org/2000/svg"' in PICTURE
    )  # only the mark that says it is an SVG: nothing is fetched


def test_the_middle_of_the_picture_is_left_empty_for_the_sign_in_card():
    """Seen on a screenshot of the first drawing: a small crate peeked out from behind the corner of the card."""
    tops = re.findall(
        r'<polygon points="(\d+),(\d+) [^"]*" fill="#F7A531"/>', PICTURE
    )  # the top face of every crate starts at its highest point
    assert len(tops) == 8 and not [x for x, _ in tops if 480 < int(x) < 960]


def test_the_note_under_the_form_is_readable_on_the_dark_background_and_the_form_has_a_white_card():
    navy = re.search(r'NAVY = "(#[0-9A-Fa-f]{6})"', PAGE).group(1)
    note = re.search(r'NOTE = "(#[0-9A-Fa-f]{6})"', PAGE).group(1)
    assert contrast(note, navy) >= 7.0  # well above the 4.5 that normal text needs
    assert (
        '[data-testid="stForm"]' in PAGE and "background: #FFFFFF" in PAGE and "login-note" in PAGE
    )
    assert 'icon_image="assets/icon_steel.svg"' in PAGE  # the light icon: this page is dark


def test_the_dark_background_belongs_to_the_sign_in_page_only():
    assert "login_background.svg" in PAGE
    for other in [
        *sorted((ROOT / "views").glob("*.py")),
        ROOT / "streamlit_app.py",
        ROOT / "app" / "ui" / "styles.py",
    ]:
        if other.name != "login.py":
            assert "login_background" not in other.read_text(encoding="utf-8"), (
                other.name
            )  # every other page keeps its light background


def test_the_sign_in_page_still_opens_and_still_says_how_to_get_an_account():
    at = AppTest.from_file(str(ROOT / "views" / "login.py"), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "data:image/svg+xml;base64," in page and (
        "No account yet? Ask your admin" in page or len(at.info) == 1
    )
