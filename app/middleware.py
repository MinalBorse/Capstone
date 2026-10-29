"""
middleware.py - checkpoints that run AROUND the agent (Sprint 3, Part 2).

Middleware lets us inspect and control the agent at fixed moments, without
changing the agent or its tools. We use three of the six hooks:

    question arrives
        |
    [before_agent]  input_guard     -> block misuse BEFORE the AI runs
        |
    [model call]    analyst_prompt  -> fresh instructions + saved preferences
        |
    [tool call]     sql_guard       -> check SQL, log every tool call
        |
    ... loop ...
        |
    answer

Why middleware instead of putting these checks in the tools or the prompt?
  - A prompt rule is only a request: the AI may ignore it.
  - Middleware is code: it ALWAYS runs, for every agent that uses it.
"""

import logging

from langchain.agents.middleware import (
    AgentState,
    ModelRequest,
    before_agent,
    dynamic_prompt,
    wrap_tool_call,
)
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app import memory
from app.context import UserContext
from app.prompts import get_analyst_prompt
from app.security import find_misuse, find_unsafe_sql

logger = logging.getLogger(__name__)

# The name we give to the guard's reply. The service layer looks for this
# name to know that a question was blocked (and the UI shows it differently).
GUARD_NAME = "safety_guard"


# ---------------------------------------------------------------------------
# Hook 1: before_agent - runs once, before the agent starts working
# ---------------------------------------------------------------------------
# can_jump_to=["end"] allows this hook to STOP the run and jump straight to
# the end. The AI is never called, so a blocked question costs nothing.
@before_agent(can_jump_to=["end"])
def input_guard(state: AgentState, runtime) -> dict | None:
    """Block prompt-injection attempts and requests to change data."""
    # state["messages"] holds the whole conversation; the newest is last.
    latest = state["messages"][-1]
    if not isinstance(latest, HumanMessage):
        return None  # nothing to check

    question = str(latest.content)
    reason = find_misuse(question)
    if reason is None:
        return None  # None means: carry on as normal

    # runtime.context is the UserContext passed in by the service layer.
    user = runtime.context.user_id if runtime.context else "unknown"
    # Record it for the Admin page, and in the terminal for developers.
    memory.log_security_event("blocked question", f"{user}: {reason}: {question}")
    logger.warning("Input guard blocked a question (%s)", reason)

    reply = AIMessage(
        content=(
            "I can't help with that request, because it "
            f"{reason}. I only answer questions about the company's sales data, "
            "and the data is read-only. Try asking about revenue, margins, "
            "products or customers."
        ),
        name=GUARD_NAME,
    )
    # Add our reply to the conversation, then jump to the end.
    return {"messages": [reply], "jump_to": "end"}


# ---------------------------------------------------------------------------
# Hook 2: dynamic_prompt - runs before EVERY model call
# ---------------------------------------------------------------------------
@dynamic_prompt
def analyst_prompt(request: ModelRequest) -> str:
    """Build the system prompt fresh each time, personalised for the user.

    request.runtime.context is the UserContext (who is asking). From it we add:
      - the user's name and chosen answer style      (personalisation)
      - the user's saved preferences                 (long-term memory)
      - lessons from the user's "thumbs down" ratings (feedback loop)
    If the user saves a new preference mid-conversation, the very next model
    call already knows about it.
    """
    user: UserContext = request.runtime.context
    preferences = [p.text for p in memory.list_preferences(user.user_id)]
    # Feedback comments are typed by users, so they are checked like questions
    # before they are allowed into the instructions.
    lessons = [text for text in memory.feedback_lessons(user.user_id) if find_misuse(text) is None]
    return get_analyst_prompt(
        preferences=preferences,
        user_name=user.display_name,
        answer_style=user.answer_style,
        feedback_lessons=lessons,
    )


# ---------------------------------------------------------------------------
# Hook 3: wrap_tool_call - runs AROUND every tool call
# ---------------------------------------------------------------------------
@wrap_tool_call
def sql_guard(request, handler):
    """Check every SQL query before it runs, and log every tool call.

    request.tool_call looks like:
        {"name": "run_sql", "args": {"query": "SELECT ..."}, "id": "call_123"}
    handler(request) runs the real tool. If we do NOT call handler, the tool
    never runs and our own message is returned instead.
    """
    name = request.tool_call["name"]
    args = request.tool_call["args"]
    logger.info("Tool call: %s %s", name, args)  # audit trail in the terminal

    if name == "run_sql":
        query = str(args.get("query", ""))
        reason = find_unsafe_sql(query)
        if reason:
            memory.log_security_event("blocked SQL", f"{reason}: {query}")
            # Returned as a normal tool result, so the agent can read it and
            # write a safe query instead (the "errors as observations" rule).
            return ToolMessage(
                content=f"ERROR: this query was blocked because it {reason}. "
                "Only read-only SELECT queries are allowed.",
                tool_call_id=request.tool_call["id"],
            )

    return handler(request)  # all good: run the real tool


# The order matters: before_agent hooks run first-to-last, and
# wrap_tool_call hooks wrap around each other (Sprint 3, Part 2).
ANALYST_MIDDLEWARE = [input_guard, analyst_prompt, sql_guard]
