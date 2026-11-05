"""
components.py - small, reusable pieces of the user interface.

Each function draws one thing (a header, an answer, the evidence trail).
Pages call these functions, so every page looks the same and the page files
stay short and easy to read.

THE CONCEPTS USED HERE
    Transparency         -> show_evidence(): every tool call, its input and
                            its result, as a numbered list under the answer
    The ReAct loop, shown-> the evidence IS the agent's Action -> Observation
                            steps, in order                         (Sprint 3, Part 1)
    Token usage and cost -> show_meta(): steps, seconds, tokens, cost badges
                                                                     (optional task)
    Safety: no HTML tricks -> every text put into HTML goes through html.escape(),
                            so text like "<script>" is SHOWN, never RUN (XSS)
"""

import html

import pandas as pd
import streamlit as st

from app.service import Step, describe_step

# Long results are shortened to this many characters.
MAX_RESULT_CHARS = 1500

# A short, friendly badge for each tool the agent can use.
TOOL_BADGES = {
    "compare_segments": ":blue-badge[:material/compare_arrows: Segment comparison]",
    "search_catalog": ":violet-badge[:material/menu_book: Metric catalog]",
    "run_sql": ":gray-badge[:material/database: SQL]",
    "remember_preference": ":green-badge[:material/bookmark: Preference saved]",
}


def page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Draw a small label, the big title and one line of explanation.

    html.escape() makes sure text is shown as text, never run as HTML.
    """
    label = f"<div class='ih-eyebrow'>{html.escape(eyebrow)}</div>" if eyebrow else ""
    st.markdown(
        f"<div class='ih-header'>{label}<h1>{html.escape(title)}</h1>"
        f"<p>{html.escape(subtitle)}</p></div>",
        unsafe_allow_html=True,
    )


def status_pill(text: str, ok: bool = True) -> None:
    """A small rounded status label with a coloured dot (for the dark sidebar)."""
    kind = "ih-pill-ok" if ok else "ih-pill-warn"
    st.markdown(
        f"<span class='ih-pill {kind}'><span class='ih-dot'></span>{html.escape(text)}</span>",
        unsafe_allow_html=True,
    )


def show_answer(text: str) -> None:
    """Show the agent's answer as formatted text.

    Streamlit treats text between two $ signs as a maths formula.
    Putting a backslash before each $ keeps amounts readable.
    """
    st.markdown(text.replace("$", "\\$"))


def show_meta(
    steps: list[Step],
    seconds: float | None = None,
    tokens: int | None = None,
    cost_usd: float | None = None,
) -> None:
    """A row of small badges under an answer: tools used, steps, time, tokens, cost.

    Parts that are unknown (None) are left out. For example, answers loaded
    from a saved conversation have no stored time.
    """
    badges = []
    for tool in dict.fromkeys(step.tool for step in steps):  # each tool once, in order
        if tool in TOOL_BADGES:
            badges.append(TOOL_BADGES[tool])
    word = "step" if len(steps) == 1 else "steps"
    badges.append(f":gray-badge[{len(steps)} {word}]")
    if seconds is not None:
        badges.append(f":gray-badge[{seconds} s]")
    if tokens:
        badges.append(f":gray-badge[{tokens:,} tokens]")  # :, adds thousands separators
    if cost_usd is not None:
        badges.append(f":gray-badge[\\${cost_usd:.4f}]")
    st.markdown(" ".join(badges))


def show_blocked(text: str) -> None:
    """Show a reply from the safety guard (the AI was never called)."""
    st.warning(text, icon=":material/shield:")


def split_table(text: str) -> tuple[str, pd.DataFrame | None, str]:
    """Find a table inside a tool result. Returns (text before, table, text after).

    The tools send results to the AI as text with " | " between columns, sometimes
    with an explanation line above or a tip below. For people, a real table is much
    easier to read, so we pull the table out and keep the other lines as text.
    If there is no clean table, the table is None and all text is in "before".
    """
    lines = text.splitlines()
    table_lines = [i for i, line in enumerate(lines) if " | " in line]
    if len(table_lines) < 2:
        return text, None, ""

    first = table_lines[0]
    last = first
    while last + 1 < len(lines) and " | " in lines[last + 1]:  # the table is one solid block
        last += 1

    headers = [cell.strip() for cell in lines[first].split(" | ")]
    rows = [[cell.strip() for cell in line.split(" | ")] for line in lines[first + 1 : last + 1]]
    if not rows or any(len(row) != len(headers) for row in rows):
        return text, None, ""  # not a clean table: show it all as text

    before = "\n".join(lines[:first]).strip()
    after = "\n".join(lines[last + 1 :]).strip()
    return before, pd.DataFrame(rows, columns=headers), after


# TRANSPARENCY: the "How I got this answer" panel (the agent's ReAct steps).
def show_evidence(steps: list[Step]) -> None:
    """The evidence trail: every step the agent took, in order.

    This makes the agent transparent: a manager can check exactly which
    data each number in the answer came from.
    """
    word = "step" if len(steps) == 1 else "steps"
    with st.expander(f"How I got this answer ({len(steps)} {word})", icon=":material/fact_check:"):
        for number, step in enumerate(steps, start=1):  # numbering starts at 1
            label = html.escape(describe_step(step))
            st.markdown(
                f"<div class='ih-step'><span class='ih-step-no'>{number}</span>"
                f"<span class='ih-step-label'>{label}</span></div>",
                unsafe_allow_html=True,
            )
            # The INPUT of the step
            if step.tool == "run_sql":
                st.code(step.args.get("query", ""), language="sql")
            # The OUTPUT of the step (what the agent "observed")
            if step.result:
                before, table, after = split_table(step.result)
                if table is None:
                    shown = before[:MAX_RESULT_CHARS]
                    if len(before) > MAX_RESULT_CHARS:
                        shown += "\n... (shortened)"
                    st.code(shown, language=None)  # plain text, keeps columns aligned
                else:
                    if before:
                        st.caption(before)
                    st.dataframe(table, hide_index=True)
                    if after:
                        st.caption(after)


def show_chat_message(message: dict) -> None:
    """Draw one saved chat message (user or assistant) in a chat bubble."""
    avatar = ":material/person:" if message["role"] == "user" else ":material/insights:"
    with st.chat_message(message["role"], avatar=avatar):
        if message.get("error"):
            st.error(message["error"], icon=":material/error:")
        elif message.get("blocked"):
            show_blocked(message["content"])
        elif message.get("content"):
            show_answer(message["content"])

        # Only real answers get the badges line
        is_answer = (
            message["role"] == "assistant"
            and not message.get("error")
            and not message.get("blocked")
        )
        if is_answer:
            show_meta(
                message.get("steps", []),
                message.get("seconds"),
                message.get("tokens"),
                message.get("cost"),
            )
        if message.get("steps"):
            show_evidence(message["steps"])
