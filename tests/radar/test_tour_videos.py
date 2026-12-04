# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The video tours on the sign-in page (added 2026-12-04 at the author's request; on the sign-in page only).

Two films recorded by a bot in the safe box, with a voice and subtitles: a one-minute tour for managers and a
full tour of every page. They are folded under the sign-in card, play only when pressed, and come from the
app's own folder, so a visitor's browser contacts no video site before signing in.
"""

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import memory
from app.ui import tour

ROOT = Path(__file__).resolve().parents[2]
LOGIN = str(ROOT / "views" / "login.py")
CODE = (ROOT / "app" / "ui" / "tour.py").read_text(encoding="utf-8")
LOGIN_CODE = (ROOT / "views" / "login.py").read_text(encoding="utf-8")


def videos(at):
    return [e for e in at.get("video")]


def test_both_films_and_their_subtitles_are_in_the_app_folder_and_small_enough_to_load_quickly():
    for name, limit_mb in (("tour_1min", 4), ("tour_full", 10)):
        film = tour.FOLDER / f"{name}.mp4"
        assert film.is_file() and film.stat().st_size < limit_mb * 1024 * 1024, name
        assert film.read_bytes()[4:8] == b"ftyp"  # a real MP4 file
        subs = (tour.FOLDER / f"{name}.vtt").read_text(encoding="utf-8")
        assert subs.startswith("WEBVTT") and subs.count("-->") >= 10, name


def test_the_subtitles_say_what_the_voice_says_and_carry_no_personal_path_or_key():
    for name in ("tour_1min", "tour_full"):
        subs = (tour.FOLDER / f"{name}.vtt").read_text(encoding="utf-8")
        assert "Code checks, AI explains, and you decide." in subs
        assert not re.search(r"[A-Za-z]:\\\\|/home/|/Users/|sk-or-|lsv2_", subs), name


def test_the_sign_in_page_shows_both_films_folded_short_one_first_with_their_subtitles():
    memory.create_user("sam", "Sam", "secret12345", "admin")
    at = AppTest.from_file(LOGIN, default_timeout=60).run()
    assert not at.exception, at.exception
    assert [e.label for e in at.expander] == ["New here? See what the app does"]
    films = videos(at)
    assert len(films) == 2
    text = " ".join(m.value for m in at.markdown)
    assert text.index("In 1 minute") < text.index("The full tour (4 min)")
    assert "made-up data and the AI switched on" in " ".join(
        c.value for c in at.caption
    )  # the recordings say how they were made
    assert [t.label for t in at.text_input] == [
        "Username",
        "Password",
    ]  # the sign-in card is still there


def test_the_films_never_play_by_themselves_and_come_from_the_app_not_a_video_site():
    assert "autoplay=False" in CODE and "st.video(" in CODE
    assert not re.search(r"youtube|vimeo|https?://", CODE + LOGIN_CODE.split("tour.available")[1])


def test_a_missing_film_is_left_out_and_the_sign_in_page_still_works(monkeypatch, tmp_path):
    memory.create_user("sam", "Sam", "secret12345", "admin")
    monkeypatch.setattr(tour, "FOLDER", tmp_path)  # no films at all
    at = AppTest.from_file(LOGIN, default_timeout=60).run()
    assert not at.exception, at.exception
    assert not at.expander and not videos(at)
    assert [t.label for t in at.text_input] == ["Username", "Password"]
    (tmp_path / "tour_1min.mp4").write_bytes(
        (ROOT / "assets" / "tour" / "tour_1min.mp4").read_bytes()
    )
    at = AppTest.from_file(LOGIN, default_timeout=60).run()
    assert (
        not at.exception and len(videos(at)) == 1
    )  # only the short film: the full one is simply left out


def test_the_films_are_on_the_sign_in_page_only():
    for page in [*sorted((ROOT / "views").glob("*.py")), ROOT / "streamlit_app.py"]:
        if page.name != "login.py":
            assert "app.ui import tour" not in page.read_text(encoding="utf-8"), page.name
