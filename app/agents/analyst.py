"""
analyst.py - builds the Analyst agent.

WHAT THIS FILE DOES
    It has ONE job: snap the agent's parts together into one working agent.
    It does no thinking, no tool work and no checking itself: the parts do that.
    service.py calls build_analyst() for every question.

WHAT AN AGENT IS (Sprint 3, Part 1)
    An agent = a model (the brain) + tools (the hands) + instructions,
    running in a loop until it can answer:

        model thinks -> asks for a tool -> reads the result -> thinks again -> ... -> answers

    This loop is the ReAct pattern (Reason + Act). Unlike a pipeline (fixed steps,
    like the Data overview page), the agent decides its next step from what the
    last step found.

THE SPRINT 3 CONCEPTS USED HERE (one per argument of create_agent)
    create_agent(...)    -> the ReAct loop, built as a LangGraph graph   (Parts 1 and 3)
    model=...            -> the brain, with time limits and retries        (Part 5: harness)
    tools=...            -> function calling: 6 tools                      (Part 1)
    middleware=...       -> 3 hooks around the brain: guards and prompt    (Part 2)
    checkpointer=...     -> saves every step: short-term memory            (Parts 3 and 4)
    context_schema=...   -> who is asking, sent with every question        (Part 2)
    (no system_prompt)   -> a dynamic prompt instead, written by middleware (Part 2)

THE GRAPH THAT create_agent BUILDS (print it with build_analyst().get_graph())
    __start__                -> input_guard.before_agent
    input_guard.before_agent -> model   or  __end__      (a trick goes straight to the end)
    model                    -> tools   or  __end__      (a tool request, or the final answer)
    tools                    -> model                    (the loop: back to the brain)
"""

# create_agent is LangChain's ready-made agent builder (LangChain v1).
# It returns a LangGraph graph, so we get the loop, state and saving for free.
from langchain.agents import create_agent

# The parts, each made in its own file (one job per file = good code organisation):
from app.context import UserContext  # the "name tag" shape: who is asking (Part 2: context)
from app.llm import get_llm  # makes the brain, connected to OpenRouter (Part 5: harness)
from app.memory import current_model, get_checkpointer  # admin's model choice + the diary
from app.middleware import ANALYST_MIDDLEWARE  # the 3 hooks (Part 2: middleware)
from app.tools import ANALYST_TOOLS  # the 6 tools (Part 1: function calling)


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
    # create_agent builds the ReAct loop as a LangGraph graph (Parts 1 and 3):
    # nodes "model" and "tools", a loop between them, plus our middleware nodes.
    return create_agent(
        # THE BRAIN (Part 5: harness, and choosing models)
        # get_llm() returns a chat model with temperature 0, a time limit and
        # automatic retries, so a slow or flaky AI service never hangs the app.
        # "model or current_model()" = use the model passed in (the evaluation
        # does this with --model), otherwise the one the admin chose in the app.
        model=get_llm(model or current_model()),
        # THE HANDS (Part 1: function calling)
        # A list of 6 @tool functions. LangChain turns each one's name, docstring
        # and typed settings into a schema for the model. The model never runs
        # code: it only ASKS for a tool by name, and the "tools" node runs it.
        tools=ANALYST_TOOLS,
        # THE CHECKPOINTS (Part 2: middleware and guardrails)
        # 3 hooks, in this order:
        #   input_guard    (@before_agent)    once, before the brain: stops tricks
        #   analyst_prompt (@dynamic_prompt)  before EVERY brain call: writes the prompt
        #   sql_guard      (@wrap_tool_call)  around EVERY tool call: checks SQL, logs
        # A prompt rule is only a request; middleware is code, so it always runs.
        middleware=ANALYST_MIDDLEWARE,
        # THE MEMORY (Part 3: checkpointer; Part 4: short-term memory)
        # A SqliteSaver that saves the state after EVERY step into data/threads.db,
        # under the conversation's thread_id. That is why a follow-up question
        # ("and their margin?") knows what was said before.
        checkpointer=get_checkpointer(),
        # THE NAME TAG (Part 2: context)
        # The type of the "context" passed with every question: who is asking.
        # Context is FIXED during a run (the user); state CHANGES (the messages).
        # Middleware reads it (request.runtime.context) and so do tools
        # (ToolRuntime), so the AI never has to be told who the user is.
        context_schema=UserContext,
        # NO system_prompt HERE, on purpose (Part 2: dynamic prompt)
        # The analyst_prompt middleware writes the instructions fresh before
        # EVERY model call, with the user's name, answer style, saved preferences
        # and feedback rules. So a new preference works on the very next call.
    )
