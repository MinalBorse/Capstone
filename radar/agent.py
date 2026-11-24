# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/agent.py - builds the Risk Radar agent (the same recipe as the Sprint 3 analyst agent, which is not part of this app any more).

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
from langchain.agents.middleware import SummarizationMiddleware

from radar import config
from radar.context import RadarContext
from radar.middleware import RADAR_MIDDLEWARE, radar_prompt
from radar.tools import RADAR_TOOLS

# LangGraph's tool node serializes the hidden ToolRuntime argument and Pydantic complains about its "context" field.
# The warning appears on EVERY tool call, also in the Sprint 3 app (remember_preference), and changes no result.
# The filter matches only this exact message, so every other warning still shows.
warnings.filterwarnings(
    "ignore",
    message=r"Pydantic serializer warnings:[\s\S]*field_name='context'",
    category=UserWarning,
)


def make_summariser(model, tokens: int, keep: int):
    """The built-in SummarizationMiddleware. An older LangChain names the two options differently; same idea."""
    try:
        return SummarizationMiddleware(
            model=model, trigger=("tokens", tokens), keep=("messages", keep)
        )
    except TypeError:
        return SummarizationMiddleware(
            model=model, max_tokens_before_summary=tokens, messages_to_keep=keep
        )


def build_radar_agent(
    model=None, checkpointer=None, tools=None, summary_model=None, summary_tokens=None
):
    """Create the agent. model/checkpointer can be passed in (tests pass a fake model and a memory saver).

    tools: a different tool list (the agent-versus-graph experiment removes the investigation tool).
    summary_tokens: summarise the conversation when it passes this many tokens (None: the setting in .env, 0 = off).
    summary_model: the model that writes the summary (None: the same model).
    """
    if model is None:  # normal use: the real model, like the Sprint 3 app
        from app.llm import get_llm
        from app.memory import current_model

        model = get_llm(current_model())
    if checkpointer is None:  # normal use: the same SQLite diary as the Sprint 3 app
        from app.memory import get_checkpointer

        checkpointer = get_checkpointer()
    middleware = list(RADAR_MIDDLEWARE)
    trigger = config.SUMMARY_TRIGGER_TOKENS if summary_tokens is None else summary_tokens
    if trigger > 0:  # optional, off by default (see radar/config.py for why)
        summariser = make_summariser(summary_model or model, trigger, config.SUMMARY_KEEP_MESSAGES)
        middleware.insert(middleware.index(radar_prompt), summariser)
    return create_agent(
        model=model,
        tools=RADAR_TOOLS if tools is None else tools,
        middleware=middleware,
        checkpointer=checkpointer,
        context_schema=RadarContext,
    )
