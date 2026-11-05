"""
service.py - the layer between the user interface and the agent.

Think of it as a receptionist:
    the UI hands over a question  ->  service.py talks to the agent
    the UI gets back a simple AnalystResult (answer, steps, error)

Its ONE promise: ask_analyst() never crashes the UI.
Whatever goes wrong, it returns a result with a clear error message.

What it adds around the agent:
  - Conversations are saved by the checkpointer, so we only send the NEW
    question plus a thread_id. The agent loads the earlier messages itself.
  - The signed-in user is passed as CONTEXT (who is asking).
  - Questions blocked by the safety guard are marked as "blocked".
  - Tokens and cost of every answer are counted and logged.
  - Each run is labelled for LangSmith (name, tags, metadata).

THE SPRINT 3 CONCEPTS USED HERE
    Short-term memory          -> thread_id: the checkpointer loads and saves
                                  the conversation                          (Parts 3, 4)
    Context                    -> context=user: who is asking               (Part 2)
    Streaming                  -> agent.stream(..., stream_mode="updates")  (Part 3)
    The ReAct cycle            -> _collect sorts Action / Observation /
                                  Answer messages                           (Part 1)
    Function calling           -> tool_call_id matches a result to its call (Part 1)
    Recursion limit            -> recursion_limit + GraphRecursionError     (Parts 3, 5)
    Reading and changing state -> get_state / update_state repair a run     (Part 3)
    Harness: readable errors   -> one clear message per kind of problem     (Part 5)
    Tracing                    -> run_name, tags, metadata for LangSmith    (Part 1)
    Token usage and cost       -> counted from usage_metadata               (optional task)

WHERE IT SITS
    views/ask.py (the screen)  ->  ask_analyst() here  ->  the agent (agents/analyst.py)
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import openai
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from app import memory
from app.agents.analyst import build_analyst
from app.config import MAX_AGENT_STEPS, MAX_QUESTION_CHARS, ConfigError
from app.context import UserContext
from app.database import database_exists
from app.middleware import GUARD_NAME

# A logger writes messages for DEVELOPERS (in the terminal), not for users.
logger = logging.getLogger(__name__)


# ===========================================================================
# Result objects (simple data containers)
# ===========================================================================
@dataclass
class Step:
    """One tool call the agent made, plus what the tool returned."""

    tool: str  # e.g. "run_sql"
    args: dict  # e.g. {"query": "SELECT ..."}
    result: str = ""  # filled in later, when the tool's answer arrives


@dataclass
class AnalystResult:
    """Everything the UI needs to show one answer."""

    answer: str = ""
    # default_factory=list -> every result gets its OWN new empty list.
    steps: list[Step] = field(default_factory=list)
    error: str | None = None  # None means "no error"
    blocked: bool = False  # True if the safety guard stopped the question
    elapsed_seconds: float = 0.0  # how long the answer took
    input_tokens: int = 0  # tokens sent to the AI (all calls added up)
    output_tokens: int = 0  # tokens the AI wrote
    reported_cost: float | None = None  # cost in USD if OpenRouter reported it
    cost_usd: float | None = None  # final cost (reported, or calculated from prices)


# ===========================================================================
# Input checks (cheap, run BEFORE the expensive AI call)
# ===========================================================================
# HARNESS (Part 5): simple checks in code first, so the AI is only called
# when it is worth it. They cost nothing and answer instantly.
def check_question(question: str) -> str | None:
    """Return a problem description for the user, or None if all is fine."""
    if not question or not question.strip():
        return "Please type a question."
    if len(question) > MAX_QUESTION_CHARS:
        return f"Please keep your question under {MAX_QUESTION_CHARS} characters."
    if not database_exists():
        # Managers cannot fix this themselves, so we do not show developer commands.
        logger.error("Database missing. Create it with: uv run python data/seed_mini.py")
        return (
            "InsightHub is not set up yet: the company data is missing. Please contact your admin."
        )
    return None


# ===========================================================================
# The main function
# ===========================================================================
def ask_analyst(
    question: str,
    thread_id: str,
    user: UserContext,
    on_step: Callable[[Step], None] | None = None,
) -> AnalystResult:
    """Ask the Analyst one question inside one conversation.

    Args:
        question:  the user's question
        thread_id: which conversation this belongs to (the checkpointer
                   uses it to load and save the earlier messages)
        user:      who is asking (passed to the agent as context)
        on_step:   optional function called each time the agent uses a tool,
                   so the UI can show live progress

    Never raises: any problem ends up in result.error.
    """
    result = AnalystResult()
    started = time.perf_counter()  # a precise stopwatch

    # --- 1. Check the input first (free and instant) -----------------------
    problem = check_question(question)
    if problem:
        result.error = problem
        return result  # "guard clause": stop early when something is wrong

    # PRIVACY (a guardrail): a user may only continue their OWN conversations.
    # (A brand-new, empty thread belongs to nobody yet, so it is allowed.)
    if memory.load_messages(thread_id) and not memory.owns_conversation(user.user_id, thread_id):
        result.error = "This conversation belongs to another user."
        return result

    # --- 2. The run's settings ---------------------------------------------
    model = memory.current_model()
    config = {
        # SHORT-TERM MEMORY (Parts 3, 4): thread_id tells the checkpointer which
        # conversation to load/save
        "configurable": {"thread_id": thread_id},
        # RECURSION LIMIT (Parts 3, 5): stop runaway loops
        "recursion_limit": MAX_AGENT_STEPS,
        # TRACING (Part 1): labels that make runs easy to find in LangSmith
        # (ignored if tracing is off)
        "run_name": "InsightHub question",
        "tags": ["insighthub", "analyst"],
        "metadata": {"thread_id": thread_id, "model": model, "user": user.user_id},
    }

    # FUNCTION CALLING (Part 1): every tool call has a unique id ("a ticket").
    # This notebook remembers each call by its id, so results can be matched to it
    steps_by_id: dict[str, Step] = {}
    agent = None

    # --- 3. Run the agent and collect what it does ------------------------
    try:
        agent = build_analyst(model)  # a missing API key raises ConfigError here
        memory.save_conversation(user.user_id, thread_id, question)  # owner + title

        # STREAMING (Part 3): agent.stream gives us each step AS IT HAPPENS,
        # so the screen can show live progress.
        # STATE + REDUCER (Part 3): only the NEW question is sent. The
        # checkpointer adds the history, and the add_messages reducer
        # ADDS the new messages to it instead of replacing it.
        for update in agent.stream(
            {"messages": [{"role": "user", "content": question.strip()}]},
            config=config,
            context=user,  # CONTEXT (Part 2): who is asking (read by middleware and tools)
            stream_mode="updates",  # give us each step as it happens
        ):
            # An update looks like {"model": {"messages": [...]}}
            #                   or {"tools": {"messages": [...]}}
            for node_output in update.values():
                if not isinstance(node_output, dict):
                    continue  # some hooks report None: nothing to collect
                for message in node_output.get("messages", []):
                    _collect(message, result, steps_by_id, on_step)

    # HARNESS: READABLE ERRORS (Part 5).
    # Errors are checked from MOST specific to LEAST specific: Python uses
    # the FIRST "except" that matches. Each kind of problem gets its own
    # message, so the user knows what happened and what to do.
    #
    # 1) Our own setup problem
    except ConfigError as error:
        logger.error("Setup problem: %s", error)  # the exact fix, for developers
        result.error = (
            "InsightHub is not set up yet: the AI service's API key is missing "
            "or invalid. Please contact your admin."
        )

    # 2) The agent took too many steps (runaway loop protection).
    #    LangGraph raises this when recursion_limit is reached (Part 3).
    except GraphRecursionError:
        result.error = (
            f"The analysis needed more than {MAX_AGENT_STEPS} steps and was stopped. "
            "Try a more specific question, for example by naming the month or territory."
        )

    # 3) Problems talking to the AI provider (OpenRouter). LangChain raises
    #    subclasses of the official OpenAI error types, so we catch those.
    except openai.AuthenticationError:
        result.error = "The AI service rejected the API key. Please contact your InsightHub admin."
    except openai.RateLimitError:
        result.error = "The AI service is busy right now. Please wait a moment and try again."
    except openai.NotFoundError:
        result.error = (
            "The selected AI model is not available. Please contact your InsightHub admin."
        )
    except openai.APITimeoutError:  # must come BEFORE APIConnectionError (it is a kind of it)
        result.error = "The AI service took too long to respond. Please try again."
    except openai.APIConnectionError:
        result.error = (
            "Could not reach the AI service. Check your internet connection and try again."
        )
    except openai.BadRequestError:  # e.g. the conversation became too long for the model
        result.error = (
            "The AI service could not process this request. "
            "Try a shorter question, or start a new conversation."
        )
    except openai.APIStatusError as error:  # any other HTTP error from the provider
        logger.warning("AI provider returned HTTP %s", error.status_code)
        result.error = "The AI service had a problem. Please try again in a moment."

    # 4) Anything else is a bug in OUR code. This is the app's boundary
    #    (ask_analyst promises never to crash the UI), so we catch it here,
    #    log the full details for developers, and show a short message.
    except Exception:  # noqa: BLE001 - deliberate last safety net, always logged
        logger.exception("Unexpected error while answering a question")
        result.error = "Something went wrong on our side. The problem was logged; please try again."

    # --- 4. Clean up after a failed run -------------------------------------
    # READING AND CHANGING STATE (Part 3): see _close_open_tool_calls below.
    if result.error and agent is not None:
        _close_open_tool_calls(agent, config)

    if not result.error and not result.answer:
        result.error = "The analysis finished without an answer. Please rephrase your question."

    # --- 5. Tokens and cost -------------------------------------------------
    # OPTIONAL TASK "token usage and costs": shown as badges under the answer,
    # and saved in memory.db for the Admin page's totals.
    result.cost_usd = calculate_cost(
        result.input_tokens, result.output_tokens, result.reported_cost
    )
    if result.input_tokens or result.output_tokens:
        memory.log_usage(
            user.user_id,
            thread_id,
            model,
            result.input_tokens,
            result.output_tokens,
            result.cost_usd,
        )

    result.elapsed_seconds = round(time.perf_counter() - started, 1)
    return result


def calculate_cost(input_tokens: int, output_tokens: int, reported: float | None) -> float | None:
    """The cost of one answer in USD.

    1. If OpenRouter reported the real cost, use it.
    2. Otherwise, if an admin entered token prices, calculate it:
       tokens / 1,000,000 * price per million tokens
    3. Otherwise the cost is unknown (None) and only tokens are shown.
    """
    if reported is not None:
        return round(reported, 5)
    price_in, price_out = memory.token_prices()
    if price_in is None or price_out is None:
        return None
    return round(input_tokens / 1_000_000 * price_in + output_tokens / 1_000_000 * price_out, 5)


# ===========================================================================
# Loading a saved conversation (for the sidebar's conversation list)
# ===========================================================================
# SHORT-TERM MEMORY (Part 4): the checkpointer saved every message of the
# conversation (threads.db). Here we READ them back and group them into chat
# bubbles. It uses the same three "trays" as _collect below.
def load_conversation(thread_id: str, user_id: str) -> list[dict]:
    """Rebuild the chat bubbles of a saved conversation from the checkpointer.

    Returns the same dicts the UI uses for new messages:
        {"role": "user", "content": "..."}
        {"role": "assistant", "content": "...", "steps": [...], "blocked": bool, "tokens": int}
    Returns an empty list if the conversation belongs to someone else.
    """
    if not memory.owns_conversation(user_id, thread_id):
        return []
    chat: list[dict] = []
    assistant: dict | None = None  # the answer we are currently building
    steps_by_id: dict[str, Step] = {}

    def finish_assistant() -> None:
        """Close the current answer and add it to the chat."""
        nonlocal assistant  # "nonlocal": change the variable of the outer function
        if assistant is not None:
            if not assistant["content"] and not assistant["error"]:
                assistant["error"] = "This analysis did not finish."
            chat.append(assistant)
            assistant = None

    for message in memory.load_messages(thread_id):
        if isinstance(message, HumanMessage):
            finish_assistant()
            chat.append({"role": "user", "content": str(message.content)})
            continue

        if assistant is None:  # first message after a question: start an answer
            assistant = {
                "role": "assistant",
                "content": "",
                "steps": [],
                "error": None,
                "blocked": False,
                "seconds": None,
                "tokens": 0,
            }

        # Every AI message carries its token counts (usage_metadata).
        if isinstance(message, AIMessage) and message.usage_metadata:
            assistant["tokens"] += message.usage_metadata.get("total_tokens", 0)

        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                step = Step(tool=call["name"], args=call["args"])
                assistant["steps"].append(step)
                steps_by_id[call["id"]] = step
        elif isinstance(message, ToolMessage):
            step = steps_by_id.get(message.tool_call_id)
            if step:
                step.result = str(message.content)
        elif isinstance(message, AIMessage):
            assistant["content"] = _text(message.content)
            assistant["blocked"] = message.name == GUARD_NAME
            finish_assistant()

    finish_assistant()
    return chat


# ===========================================================================
# Helpers
# ===========================================================================
def _collect(
    message,
    result: AnalystResult,
    steps_by_id: dict[str, Step],
    on_step: Callable[[Step], None] | None,
) -> None:
    """Look at ONE message from the agent and store what it means.

    THE REACT CYCLE (Part 1), as messages. There are three kinds:
      AIMessage WITH tool calls  -> the AI chose an ACTION
      ToolMessage                -> a tool's result: the OBSERVATION
      AIMessage WITHOUT tools    -> the FINAL ANSWER (or the guard's reply)
    Every AIMessage also tells us how many tokens that model call used.
    """
    if isinstance(message, AIMessage):
        _add_usage(message, result)

    if isinstance(message, AIMessage) and message.tool_calls:
        for call in message.tool_calls:
            step = Step(tool=call["name"], args=call["args"])
            result.steps.append(step)
            steps_by_id[call["id"]] = step  # remember it by its unique id
            if on_step:
                on_step(step)  # tell the UI (live progress)

    elif isinstance(message, ToolMessage):
        # FUNCTION CALLING (Part 1): several tools can run at once and their
        # results can arrive in any order. The shared id (tool_call_id) tells
        # us which step this result belongs to, like a coat-check ticket.
        step = steps_by_id.get(message.tool_call_id)
        if step:
            step.result = str(message.content)

    elif isinstance(message, AIMessage):
        result.answer = _text(message.content)
        result.blocked = message.name == GUARD_NAME  # the guard names its reply


def _add_usage(message: AIMessage, result: AnalystResult) -> None:
    """Add one model call's tokens (and cost, if reported) to the result."""
    usage = message.usage_metadata or {}  # {"input_tokens": 120, "output_tokens": 30, ...}
    result.input_tokens += usage.get("input_tokens", 0)
    result.output_tokens += usage.get("output_tokens", 0)
    # OpenRouter may include the real cost in the response's usage data.
    cost = (message.response_metadata or {}).get("token_usage", {}).get("cost")
    if isinstance(cost, (int, float)):
        result.reported_cost = (result.reported_cost or 0.0) + cost


# READING AND CHANGING STATE (Part 3): get_state reads the saved state of a
# conversation; update_state writes into it from outside the graph.
def _close_open_tool_calls(agent, config: dict) -> None:
    """Repair a conversation after a run stopped half-way.

    If a run stops right after the AI asked for tools (for example when it hits
    the step limit), the saved conversation ends with tool calls that never got
    a result. AI providers refuse such a history, so the NEXT question in this
    conversation would fail too. We add a short "not run" result for each open
    tool call, so the conversation stays usable.
    """
    try:
        messages = agent.get_state(config).values.get("messages", [])
        answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
        open_calls = [
            call["id"]
            for m in messages
            if isinstance(m, AIMessage)
            for call in m.tool_calls
            if call["id"] not in answered
        ]
        if open_calls:
            fixes = [
                ToolMessage(content="Not run: the analysis was stopped.", tool_call_id=call_id)
                for call_id in open_calls
            ]
            agent.update_state(config, {"messages": fixes}, as_node="tools")
    except Exception:  # noqa: BLE001 - a clean-up step must never cause a second error
        logger.exception("Could not repair the conversation after an error")


def _text(content) -> str:
    """Model content can be plain text OR a list of content blocks. Return plain text."""
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block) for block in content
    )


def describe_step(step: Step) -> str:
    """A short, human-friendly label for a step (used in the UI)."""
    if step.tool == "list_tables":
        return "Looked up which tables exist"
    if step.tool == "describe_table":
        return f"Read the structure of the {step.args.get('table_name', '?')} table"
    if step.tool == "run_sql":
        return "Ran an SQL query"
    if step.tool == "compare_segments":
        dimension = step.args.get("dimension", "?")
        territory = step.args.get("territory")
        month = step.args.get("month")
        inside = f" inside {territory}" if territory else ""
        which = month if month else "last month"
        return f"Compared {which} with the month before, by {dimension}{inside}"
    if step.tool == "remember_preference":
        return "Saved a preference for future answers"
    if step.tool == "search_catalog":
        return f'Searched the metric catalog for "{step.args.get("query", "?")}"'
    return f"Used the {step.tool} tool"
