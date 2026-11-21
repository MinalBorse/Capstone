# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/agent.py - builds the Risk Radar agent (the same recipe as app/agents/analyst.py).

    create_agent(...)    -> the ReAct loop, built as a LangGraph graph           (Sprint 3, Parts 1 and 3)
    model=...            -> the brain                                           (Part 5: harness)
    tools=...            -> 7 focused tools                                     (Part 1, Sprint 2 Part 4)
    middleware=...       -> guards, department prompt, number check, approval   (Part 2)
    checkpointer=...     -> saves every step; REQUIRED for human approval,
                            because a paused run must be resumable                (Parts 3 and 4)
    context_schema=...   -> who is asking: user, role, department               (Part 2)
"""

import warnings  # to silence one known, harmless library warning (see below)

from langchain.agents import create_agent

from radar.context import RadarContext
from radar.middleware import RADAR_MIDDLEWARE
from radar.tools import RADAR_TOOLS

# LangGraph's tool node serializes the hidden ToolRuntime argument and Pydantic complains about its "context" field.
# The warning appears on EVERY tool call, also in the Sprint 3 app (remember_preference), and changes no result.
# The filter matches only this exact message, so every other warning still shows.
warnings.filterwarnings(
    "ignore",
    message=r"Pydantic serializer warnings:[\s\S]*field_name='context'",
    category=UserWarning,
)


def build_radar_agent(model=None, checkpointer=None):
    """Create the agent. model/checkpointer can be passed in (tests pass a fake model and a memory saver)."""
    if model is None:  # normal use: the real model, like the Sprint 3 app
        from app.llm import get_llm
        from app.memory import current_model

        model = get_llm(current_model())
    if checkpointer is None:  # normal use: the same SQLite diary as the Sprint 3 app
        from app.memory import get_checkpointer

        checkpointer = get_checkpointer()
    return create_agent(
        model=model,
        tools=RADAR_TOOLS,
        middleware=RADAR_MIDDLEWARE,
        checkpointer=checkpointer,
        context_schema=RadarContext,
    )
