"""
analyst.py - builds the Analyst agent.

An agent = a model (brain) + tools (hands) + instructions, running in a loop:

    model thinks -> calls a tool -> reads the result -> thinks again -> ... -> answers

This loop is the ReAct pattern (Reason + Act) from Sprint 3, Part 1.
LangChain's create_agent builds the loop for us. We add two things:

  middleware    -> safety checks and fresh instructions   (Sprint 3, Part 2)
  checkpointer  -> saves every conversation to a database (Sprint 3, Part 3)
"""

from langchain.agents import create_agent

from app.context import UserContext
from app.llm import get_llm
from app.memory import current_model, get_checkpointer
from app.middleware import ANALYST_MIDDLEWARE
from app.tools import ANALYST_TOOLS


def build_analyst(model: str | None = None):
    """Create the Analyst agent.

    Args:
        model: optional model slug. If None, the model chosen on the Admin
               page is used (or the default from .env).

    Returns a LangGraph graph. Run it with a thread_id and the user, e.g.:
        agent.stream({"messages": [...]},
                     config={"configurable": {"thread_id": "abc"}},
                     context=UserContext(...))
    The checkpointer then saves the conversation under that thread_id, and
    the next question with the same thread_id continues the same chat.
    """
    return create_agent(
        model=get_llm(model or current_model()),  # the brain       (app/llm.py)
        tools=ANALYST_TOOLS,  # the hands       (app/tools.py)
        middleware=ANALYST_MIDDLEWARE,  # the checkpoints (app/middleware.py)
        checkpointer=get_checkpointer(),  # the memory      (app/memory.py)
        # The type of the "context" passed with every question: who is asking.
        context_schema=UserContext,
        # No system_prompt here: the analyst_prompt middleware builds it
        # fresh before every model call, including saved preferences.
    )
