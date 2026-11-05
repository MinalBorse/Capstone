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

WHAT THIS FILE DOES
    It defines 3 checkpoints and hands them to the agent as one list
    (ANALYST_MIDDLEWARE, at the bottom). analyst.py passes that list to
    create_agent(middleware=...). The 3 functions never call each other:
    LangChain calls each one at its own moment.

THE SPRINT 3 CONCEPTS USED HERE
    Middleware hooks (3 of 6)    -> before_agent, dynamic_prompt, wrap_tool_call (Part 2)
    Guardrails                   -> input_guard and sql_guard                     (Part 2)
    State vs context             -> state["messages"] changes; runtime.context
                                    (who is asking) stays fixed                   (Parts 2, 3)
    Changing the graph's path    -> "jump_to": "end" skips the model node         (Part 3)
    Dynamic prompt               -> instructions written fresh before each call   (Part 2)
    Long-term memory, step C     -> saved preferences put into the prompt:
                                    "Connect"                                     (Part 4)
    Errors as observations       -> a blocked query comes back as a ToolMessage   (Part 1)
    Audit trail                  -> every tool call and every block is logged     (Part 5)

HOW THEY FIT INTO THE GRAPH (see analyst.py)
    input_guard is its own node ("input_guard.before_agent") at the start.
    analyst_prompt runs inside the "model" node, just before the model call.
    sql_guard runs inside the "tools" node, around each tool.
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

# The name we give to the guard's reply ("a stamp"). service.py looks for this
# name to know that a question was blocked (and the UI shows it differently).
GUARD_NAME = "safety_guard"


# ---------------------------------------------------------------------------
# Hook 1: before_agent - runs once, before the agent starts working
# ---------------------------------------------------------------------------
# CONCEPTS: middleware hook "before_agent" (Part 2) + a GUARDRAIL (Part 2).
# can_jump_to=["end"] allows this hook to STOP the run and jump straight to
# the end. The AI is never called, so a blocked question costs nothing.
# In LangGraph terms (Part 3), this hook is a node with a conditional edge:
# to "model" (carry on) or to "__end__" (blocked).
@before_agent(can_jump_to=["end"])
def input_guard(state: AgentState, runtime) -> dict | None:
    """Block prompt-injection attempts and requests to change data."""
    # STATE (Part 3): state["messages"] holds the whole conversation; the newest is last.
    latest = state["messages"][-1]
    if not isinstance(latest, HumanMessage):
        return None  # nothing to check

    question = str(latest.content)
    reason = find_misuse(question)  # the trick rules in security.py (no AI, free)
    if reason is None:
        return None  # None means: carry on as normal

    # CONTEXT (Part 2): runtime.context is the UserContext passed in by the service layer.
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
    # The add_messages reducer (Part 3) ADDS this reply to the saved messages.
    return {"messages": [reply], "jump_to": "end"}


# ---------------------------------------------------------------------------
# Hook 2: dynamic_prompt - runs before EVERY model call
# ---------------------------------------------------------------------------
# CONCEPTS: middleware hook "dynamic_prompt" (Part 2), personalisation,
# long-term memory step C "Connect" (Part 4), and the feedback loop.
# This is why analyst.py has no fixed system_prompt: the prompt is written
# here, fresh, so new preferences and feedback rules work on the next call.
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
    user: UserContext = request.runtime.context  # CONTEXT (Part 2): who is asking
    # LONG-TERM MEMORY (Part 4): read this user's saved preferences from memory.db
    preferences = [p.text for p in memory.list_preferences(user.user_id)]
    # FEEDBACK LOOP + GUARDRAIL: feedback comments are typed by users, so they are
    # checked like questions before they are allowed into the instructions.
    lessons = [text for text in memory.feedback_lessons(user.user_id) if find_misuse(text) is None]
    # prompts.py writes the full instruction card (PROMPT ENGINEERING)
    return get_analyst_prompt(
        preferences=preferences,
        user_name=user.display_name,
        answer_style=user.answer_style,
        feedback_lessons=lessons,
    )


# ---------------------------------------------------------------------------
# Hook 3: wrap_tool_call - runs AROUND every tool call
# ---------------------------------------------------------------------------
# CONCEPTS: middleware hook "wrap_tool_call" (Part 2) + a GUARDRAIL (Part 2)
# + an AUDIT TRAIL (Part 5). "handler" is like a button that runs the real
# tool: this function decides whether to press it.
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
    logger.info("Tool call: %s %s", name, args)  # AUDIT TRAIL: every tool call, in the terminal

    if name == "run_sql":
        query = str(args.get("query", ""))
        reason = find_unsafe_sql(query)  # hidden writes, extra statements, file reading
        if reason:
            memory.log_security_event("blocked SQL", f"{reason}: {query}")
            # The button is NOT pressed, so the tool never runs.
            # Returned as a normal tool result, so the agent can read it and
            # write a safe query instead (the "errors as observations" rule, Part 1).
            return ToolMessage(
                content=f"ERROR: this query was blocked because it {reason}. "
                "Only read-only SELECT queries are allowed.",
                tool_call_id=request.tool_call["id"],
            )

    return handler(request)  # all good: run the real tool


# The list given to the agent (analyst.py: create_agent(middleware=...)).
# The order matters: before_agent hooks run first-to-last, and
# wrap_tool_call hooks wrap around each other (Sprint 3, Part 2).
# input_guard is first, so a blocked question stops before anything else runs.
ANALYST_MIDDLEWARE = [input_guard, analyst_prompt, sql_guard]
