"""
views/ask.py - the main page: chat with the AI data analyst.

What happens on every rerun of this page:
  1. make sure there is a current conversation (a thread_id)
  2. draw the sidebar: this user's conversations + remembered preferences
  3. draw the conversation so far, with a rating under every answer
  4. if the chat is empty, show example questions
  5. if there is a new question: show it, ask the agent, show the answer

THE CONCEPTS USED HERE
    The agent's front end    -> the chat that calls service.ask_analyst()
    Short-term memory        -> one thread_id per conversation; old ones are
                                rebuilt from the checkpointer           (Sprint 3, Parts 3-4)
    Streaming, on screen     -> on_step writes each tool use into a live
                                progress box while the agent works      (Part 3)
    Transparency             -> every answer shows its steps and evidence
    Long-term memory         -> "What I remember about you", with Forget (Part 4)
    Feedback loop            -> thumbs up / down, and a comment after a thumbs down
                                                                          (optional task)

KNOWN WEAK SPOT (finding R3-9, 2026-11-04)
    If a question is typed while an answer is still running, Streamlit reruns
    the page and the running answer is cut off: its evidence can go missing.
"""

import streamlit as st

from app import analytics, memory
from app.service import ask_analyst, describe_step, load_conversation
from app.ui.components import page_header, show_chat_message
from app.ui.session import current_user

user = current_user()  # streamlit_app.py only shows this page when signed in

# Example questions shown when the chat is empty: (icon, question).
# They show the different kinds of questions the agent handles.
EXAMPLE_QUESTIONS = [
    (":material/trending_down:", "Why did gross margin drop last month?"),
    (":material/map:", "Which territory had the lowest gross margin last month?"),
    (":material/leaderboard:", "What are our top 3 products by revenue this year?"),
    (":material/shopping_cart:", "What was the average order value last month?"),
]


# ===========================================================================
# Callbacks: they run when a widget changes, BEFORE the page reruns.
# ===========================================================================
def start_new_conversation() -> None:
    """Begin an empty conversation with a brand new thread_id."""
    st.session_state.thread_id = memory.new_thread_id()
    st.session_state.chat = []


def open_conversation(thread_id: str) -> None:
    """Switch to one of this user's saved conversations."""
    st.session_state.thread_id = thread_id
    st.session_state.chat = load_conversation(thread_id, user.user_id)


def delete_current_conversation() -> None:
    memory.delete_conversation(user.user_id, st.session_state.thread_id)
    start_new_conversation()


def choose_example(text: str) -> None:
    """Store a clicked example question; it is answered further down."""
    st.session_state.pending = text


def forget_preference(preference_id: int) -> None:
    memory.delete_preference(user.user_id, preference_id)


def save_rating(index: int) -> None:
    """Called when the user clicks thumbs up or down under answer number `index`."""
    rating = st.session_state[f"rating_{st.session_state.thread_id}_{index}"]
    if rating is None:
        return
    chat = st.session_state.chat
    question = chat[index - 1]["content"] if index > 0 else ""  # the question before the answer
    memory.save_feedback(
        user.user_id, st.session_state.thread_id, index, question, chat[index]["content"], rating
    )


def save_comment(index: int) -> None:
    """Save the optional comment written after a thumbs down."""
    comment = st.session_state[f"comment_{st.session_state.thread_id}_{index}"]
    chat = st.session_state.chat
    question = chat[index - 1]["content"] if index > 0 else ""
    memory.save_feedback(
        user.user_id,
        st.session_state.thread_id,
        index,
        question,
        chat[index]["content"],
        0,
        comment,
    )


def show_rating(index: int) -> None:
    """Thumbs up / down under one answer, plus a comment box after thumbs down.

    Optional task (medium 5): the feedback loop. Comments on thumbs-down
    answers are added to this user's AI instructions as "lessons".
    """
    thread_id = st.session_state.thread_id
    saved = memory.get_rating(thread_id, index)
    # st.feedback("thumbs") returns 1 for thumbs up, 0 for thumbs down, None if not clicked
    rating = st.feedback(
        "thumbs",
        key=f"rating_{thread_id}_{index}",
        default=saved,
        on_change=save_rating,
        args=(index,),
    )
    if rating == 0:
        st.text_input(
            "What was wrong? Your comment helps the AI do better next time.",
            key=f"comment_{thread_id}_{index}",
            on_change=save_comment,
            args=(index,),
            placeholder="For example: too long, wrong month, missing the territory",
        )


# ===========================================================================
# 1. Make sure there is a current conversation
#    SHORT-TERM MEMORY: the thread_id is the conversation's "diary page".
# ===========================================================================
if "thread_id" not in st.session_state:
    start_new_conversation()


# ===========================================================================
# 2. Sidebar: this user's conversations and preferences
# ===========================================================================
with st.sidebar:
    st.markdown("#### Conversations")
    st.button("New conversation", icon=":material/add:", on_click=start_new_conversation)

    for conversation in memory.list_conversations(user.user_id):
        is_open = conversation.thread_id == st.session_state.thread_id
        st.button(
            conversation.title,
            key=f"conversation_{conversation.thread_id}",
            type="primary" if is_open else "tertiary",  # highlight the open one
            on_click=open_conversation,
            args=(conversation.thread_id,),
        )

    if st.session_state.chat:
        st.button(
            "Delete this conversation",
            icon=":material/delete:",
            type="tertiary",
            on_click=delete_current_conversation,
        )

    # Long-term memory: what the AI remembers in EVERY conversation.
    preferences = memory.list_preferences(user.user_id)
    with st.expander(f"What I remember about you ({len(preferences)})"):
        if not preferences:
            st.caption('Nothing yet. Say for example: "Always show amounts in thousands."')
        for preference in preferences:
            text_col, button_col = st.columns([4, 1], vertical_alignment="center")
            text_col.write(preference.text)
            button_col.button(
                "Forget",
                key=f"forget_{preference.id}",
                type="tertiary",
                on_click=forget_preference,
                args=(preference.id,),
            )


# ===========================================================================
# 3. Header and the conversation so far
# ===========================================================================
first_name = user.display_name.split()[0]
left, right = st.columns([3, 1], vertical_alignment="bottom")
with left:
    page_header(
        f"Ask your data, {first_name}",
        "Ask about sales, margins, products and customers. Every answer shows the steps behind it.",
        eyebrow="AI data analyst",
    )
with right:
    # How recent the data is, so nobody mistakes old numbers for today's.
    latest = analytics.latest_order_date()
    if latest:
        st.badge(f"Data up to {latest:%d %b %Y}", icon=":material/event_available:", color="green")

for index, saved_message in enumerate(st.session_state.chat):
    show_chat_message(saved_message)
    is_rateable = (
        saved_message["role"] == "assistant"
        and saved_message.get("content")
        and not saved_message.get("error")
        and not saved_message.get("blocked")
    )
    if is_rateable:
        show_rating(index)


# ===========================================================================
# 4. Get a new question: typed in the box, or clicked as an example
# ===========================================================================
question = st.chat_input("Ask a question about your company data")
if not question and st.session_state.pending:
    question = st.session_state.pending
    st.session_state.pending = None  # use it only once

if not st.session_state.chat and not question:
    with st.container(border=True):
        st.markdown("**Not sure where to start? Try one of these:**")
        columns = st.columns(2)
        for index, (icon, example) in enumerate(EXAMPLE_QUESTIONS):
            with columns[index % 2]:  # index % 2 -> 0, 1, 0, 1: two columns
                st.button(
                    example,
                    key=f"example_{index}",
                    icon=icon,
                    width="stretch",  # every button as wide as its column: a tidy grid
                    on_click=choose_example,
                    args=(example,),
                )


# ===========================================================================
# 5. Answer the new question
#    The whole agent runs inside ONE call: ask_analyst() (service.py).
# ===========================================================================
if question:
    user_message = {"role": "user", "content": question}
    st.session_state.chat.append(user_message)
    show_chat_message(user_message)

    # st.status shows a live progress box (inside the assistant's chat bubble)
    # while the agent works.
    with (
        st.chat_message("assistant"),
        st.status("Analysing your data...", expanded=True) as status,
    ):

        def on_step(step):
            """Called by the service each time the agent uses a tool."""
            status.write(describe_step(step))

        # No history is sent: the checkpointer loads it by thread_id.
        result = ask_analyst(question, st.session_state.thread_id, user, on_step=on_step)

        if result.error:
            status.update(label="Could not finish the analysis", state="error", expanded=False)
        elif result.blocked:
            status.update(label="Stopped by the safety guard", state="error", expanded=False)
        else:
            status.update(
                label=f"Analysis complete in {result.elapsed_seconds} seconds",
                state="complete",
                expanded=False,
            )

    # Save the answer, then rerun: the page redraws everything from the saved
    # chat (including the new rating buttons and the updated sidebar).
    st.session_state.chat.append(
        {
            "role": "assistant",
            "content": result.answer,
            "steps": result.steps,
            "error": result.error,
            "blocked": result.blocked,
            "seconds": result.elapsed_seconds,
            "tokens": result.input_tokens + result.output_tokens,
            "cost": result.cost_usd,
        }
    )
    st.rerun()
