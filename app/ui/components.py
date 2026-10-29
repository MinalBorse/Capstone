"""
components.py - small, reusable pieces of the user interface.

Each function draws one thing (a header, an answer, the evidence trail).
Pages call these functions, so every page looks consistent and the page
files stay short and easy to read.
"""

import html

import streamlit as st

from app.service import Step, describe_step

# Results can be long; we only show this many characters per step.
MAX_RESULT_CHARS = 1500


def page_header(title: str, subtitle: str) -> None:
    """Draw the big title and one line of explanation at the top of a page."""
    # html.escape() makes sure text is shown as text, never run as HTML.
    st.markdown(
        f"<div class='ih-header'><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>",
        unsafe_allow_html=True,
    )


def show_answer(text: str) -> None:
    """Show the agent's answer as formatted text.

    Streamlit treats text between two $ signs as a maths formula.
    Putting a backslash before each $ keeps amounts readable.
    """
    st.markdown(text.replace("$", "\\$"))


def show_meta(
    step_count: int,
    seconds: float | None = None,
    tokens: int | None = None,
    cost_usd: float | None = None,
) -> None:
    """Small grey line under an answer, e.g. '6 steps, 14.2 seconds, 8,412 tokens, $0.0123'.

    Parts that are unknown (None) are left out. For example, answers loaded
    from a saved conversation have no stored time.
    """
    word = "step" if step_count == 1 else "steps"
    parts = [f"{step_count} {word}"]
    if seconds is not None:
        parts.append(f"{seconds} seconds")
    if tokens:
        parts.append(f"{tokens:,} tokens")  # :, adds thousands separators
    if cost_usd is not None:
        parts.append(f"${cost_usd:.4f}")
    st.markdown(f"<div class='ih-meta'>{', '.join(parts)}</div>", unsafe_allow_html=True)


def show_blocked(text: str) -> None:
    """Show a reply from the safety guard (the AI was never called)."""
    st.warning(text, icon=":material/shield:")


def show_evidence(steps: list[Step]) -> None:
    """The evidence trail: every step the agent took, in order.

    This makes the agent transparent: a manager can check exactly
    which data each number in the answer came from.
    """
    word = "step" if len(steps) == 1 else "steps"
    with st.expander(f"How I got this answer ({len(steps)} {word})"):
        for number, step in enumerate(steps, start=1):  # numbering starts at 1
            label = html.escape(describe_step(step))
            st.markdown(
                f"<div class='ih-step'><span class='ih-step-no'>{number}</span>"
                f"<span class='ih-step-label'>{label}</span></div>",
                unsafe_allow_html=True,
            )
            # Show the INPUT of the step
            if step.tool == "run_sql":
                st.code(step.args.get("query", ""), language="sql")
            # Show the OUTPUT of the step (what the agent "observed")
            if step.result:
                shown = step.result[:MAX_RESULT_CHARS]
                if len(step.result) > MAX_RESULT_CHARS:
                    shown += "\n... (shortened)"
                st.code(shown, language=None)  # language=None = plain text, keeps columns aligned


def show_chat_message(message: dict) -> None:
    """Draw one saved chat message (user or assistant) in a chat bubble."""
    with st.chat_message(message["role"]):
        if message.get("error"):
            st.error(message["error"])
        elif message.get("blocked"):
            show_blocked(message["content"])
        elif message.get("content"):
            show_answer(message["content"])

        # Only real answers get the "steps, seconds" line
        is_answer = (
            message["role"] == "assistant"
            and not message.get("error")
            and not message.get("blocked")
        )
        if is_answer:
            show_meta(
                len(message.get("steps", [])),
                message.get("seconds"),
                message.get("tokens"),
                message.get("cost"),
            )
        if message.get("steps"):
            show_evidence(message["steps"])
