"""
app/ui/tour.py - the video tours on the sign-in page (added 2026-12-04 at the author's request;
on the sign-in page only, also at the author's request).

Two short films, recorded by a bot that walks through the real app in the safe box (made-up data,
e-mail as a dry run), with the AI switched on, a voice and captions:
    assets/tour/tour_1min.mp4   the one-minute tour of what a manager can do (about 1 minute)
    assets/tour/tour_full.mp4   the full tour of every page, signed in as the admin (about 4 min)
Each has its subtitles next to it (.vtt), from the same text the voice reads. They were recorded
on the author's laptop with the tour kit (kept outside this repository), which hands the real key
to the throwaway server only.

PRIVACY: the files are served by the app itself. Nothing is fetched from a video site, so a
visitor's browser contacts nobody else, not even on the sign-in page before signing in.
A video plays only when a person presses play: never on its own, never with sound by surprise.
A missing file is simply left out, so the page never breaks because of a video.
"""

from pathlib import Path

import streamlit as st

FOLDER = Path(__file__).resolve().parents[2] / "assets" / "tour"
TOURS = {
    "short": ("tour_1min", "**In 1 minute:** what the app does for a manager"),
    "full": ("tour_full", "**The full tour (4 min):** every page, step by step"),
}
NOTE = (
    "Recorded by a bot in a safe copy of the app, with made-up data and the AI switched on. "
    "E-mails in the films are a dry run: nothing was sent."
)


def available(which: str) -> bool:
    name, _ = TOURS[which]
    return (FOLDER / f"{name}.mp4").is_file()


def show(which: str) -> bool:
    """Show one tour with its title and subtitles.

    Returns False, and shows nothing, if the file is missing."""
    if not available(which):
        return False
    name, title = TOURS[which]
    st.markdown(title)
    subtitles = FOLDER / f"{name}.vtt"
    st.video(
        str(FOLDER / f"{name}.mp4"),
        subtitles={"English": str(subtitles)} if subtitles.is_file() else None,
        autoplay=False,
        muted=False,
    )
    return True


def show_both(caption: bool = True) -> int:
    """The short tour first, then the full one. Returns how many were shown."""
    shown = sum(show(which) for which in ("short", "full"))
    if shown and caption:
        st.caption(NOTE)
    return shown
