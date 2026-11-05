"""
views/guide.py - help page: what the app does, how to use it, its limits.

Plain text only. Keeping help inside the app means users never need to
open the README to get started.

THE CONCEPTS USED HERE
    Interactive help   -> optional task "add an interactive help feature"
    Honest limits      -> the page tells users what the app cannot do
"""

import streamlit as st

from app.config import MAX_AGENT_STEPS, MAX_QUESTION_CHARS, MAX_RESULT_ROWS
from app.ui.components import page_header

page_header(
    "How it works",
    "What InsightHub can do, how to read its answers, and what it will never do.",
    eyebrow="Learn",
)

# ---------------------------------------------------------------------------
st.subheader("What it is for")
st.markdown(
    "InsightHub answers questions about the company's sales data without anyone "
    "writing SQL. It is built for managers in sales, finance and operations who need "
    "a number, or an explanation of why a number changed, without waiting for the data team."
)

# ---------------------------------------------------------------------------
st.subheader("Questions it handles well")
st.markdown(
    "- **Why did something change?** *Why did gross margin drop last month?*\n"
    "- **Rankings:** *Which territory had the lowest margin last month?*\n"
    "- **Top lists:** *What are our top 3 products by revenue this year?*\n"
    "- **Trends:** *How did monthly revenue develop over the last 6 months?*\n"
    "- **Follow-ups:** after an answer, ask *and what was its discount rate?*\n"
    "- **Preferences:** say *always show amounts in thousands*, and it is remembered "
    "in every future conversation"
)

# ---------------------------------------------------------------------------
st.subheader("Your account")
st.markdown(
    "- Everyone signs in with their own account, created by an admin.\n"
    "- Your conversations, preferences and ratings are yours: other users never see them.\n"
    "- Choose your **answer style** (balanced, concise, detailed or formal) "
    "under your name in the sidebar."
)

# ---------------------------------------------------------------------------
st.subheader("Rate the answers")
st.markdown(
    "Use the thumbs under each answer. After a thumbs down, write what was wrong. "
    "Your comments are added to the AI's instructions for **your** future questions, "
    "so it learns to avoid the same problem."
)

# ---------------------------------------------------------------------------
st.subheader("What it remembers")
st.markdown(
    "- **Conversations** are saved automatically. Pick one in the sidebar to continue it, "
    "even after closing the browser. You can delete a conversation at any time.\n"
    "- **Preferences** you ask it to keep are listed under *What I remember about you* "
    "in the sidebar. Click *Forget* to remove one."
)

# ---------------------------------------------------------------------------
st.subheader("How an answer is made")
st.markdown(
    "The AI works in a loop, the way an analyst would:\n\n"
    "1. It decides what it needs to know next.\n"
    "2. It uses a tool: list the tables, read a table's structure, run an SQL query, "
    "or compare last month with the month before.\n"
    "3. It reads the result and decides the next step. For business terms like "
    "*active customer*, it looks up the official definition in the **Metric catalog**.\n"
    "4. When it has enough evidence, it writes the answer.\n\n"
    "Open **How I got this answer** under any reply to see every step, every query "
    "and every result. Check it before using a number in an important decision. "
    "The grey line under each answer shows the steps, time, tokens and cost."
)

# ---------------------------------------------------------------------------
st.subheader("Safety and limits")
st.markdown(
    f"- **Safety guard:** questions that try to change the AI's instructions, or to change "
    f"data, are stopped before the AI runs. Admins can see them in the security log.\n"
    f"- **Read-only:** the database is opened in read-only mode. "
    f"The AI cannot change or delete data.\n"
    f"- **Only SELECT queries** are allowed. Every query is checked before it runs.\n"
    f"- **At most {MAX_RESULT_ROWS} rows** per query are sent to the AI, "
    f"to keep answers focused.\n"
    f"- **At most {MAX_AGENT_STEPS} steps** per question, "
    f"so an analysis can never loop forever.\n"
    f"- **Questions up to {MAX_QUESTION_CHARS} characters.**\n"
    "- **No guessing:** if the data cannot answer a question, the AI says so.\n"
    "- **Same question, different path:** the AI may take different steps each time. "
    "The key comparison numbers come from fixed, tested code, so they stay the same."
)

# ---------------------------------------------------------------------------
st.subheader("Setup and troubleshooting")
st.markdown(
    "| Message | What to do |\n"
    "|---|---|\n"
    "| Database not found | Run `uv run python data/seed_mini.py` |\n"
    "| API key missing or invalid "
    "| Add `OPENROUTER_API_KEY=sk-or-...` to the `.env` file and restart |\n"
    "| Model not found | An admin can choose another model on the Admin page |\n"
    "| Too many requests | Wait a moment and ask again |\n"
    "| Analysis needed too many steps "
    "| Ask a more specific question, for example name the month |\n"
    "| No users exist yet "
    "| Add `INSIGHTHUB_ADMIN_PASSWORD=...` to `.env`, restart, sign in as `admin` |\n"
    "| Forgot your password | Ask an admin to reset it on the Admin page |"
)
