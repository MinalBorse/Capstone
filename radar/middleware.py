# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/middleware.py - the checkpoints around the Risk Radar agent.

THE SPRINT 3 IDEA (Part 2): "Middleware is how you add production features: validation,
authorisation, logging, output checks." Each hook below sits at one of the six points
in the agent loop:

    before_agent   -> radar_input_guard     check the question once, before anything runs
    (dynamic prompt = before the model)     radar_prompt        write the instructions for THIS user
    wrap_tool_call -> radar_tool_guard      check EVERY tool call: role, department, loops
    after_model    -> answer_number_check   check the FINAL answer: are its numbers real?
    after_model    -> HumanInTheLoopMiddleware  PAUSE before an email is sent, until a person decides

THE ORDER OF THE LIST (Part 2: "before_* run first to last, after_* hooks last to first")
    RADAR_MIDDLEWARE at the bottom is the list that agent.py passes to create_agent.

WHAT EACH ONE FIXES FROM YOUR SPRINT 3 REVIEW NOTES
    answer_number_check closes the gap "nothing checks the final answer".
    radar_tool_guard adds doom-loop detection (Part 5: "three identical calls = a loop").
"""

import logging  # the terminal log
import re  # to find numbers in text
from typing import Annotated, NotRequired

from langchain.agents.middleware import (  # the hooks
    AgentMiddleware,
    AgentState,
    HumanInTheLoopMiddleware,
    ModelRequest,
    after_model,
    before_agent,
    dynamic_prompt,
    wrap_model_call,
    wrap_tool_call,
)
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # message types

from app.security import find_unsafe_sql  # the trick rules from Sprint 3
from radar import guests, privacy, store
from radar.config import DOOM_LOOP_REPEATS, MAX_QUESTION_CHARS, MAX_SCENARIOS
from radar.context import RadarContext
from radar.departments import ROLES_THAT_CAN_REQUEST_EMAIL, allowed_tools, check_sql_access
from radar.guards import radar_misuse
from radar.prompts import get_radar_prompt

logger = logging.getLogger(__name__)
GUARD_NAME = "radar_guard"  # the "author name" of the guard's own replies


@before_agent(can_jump_to=["end"])  # this hook may jump straight to the end
def radar_input_guard(state: AgentState, runtime) -> dict | None:
    """Block tricks and oversized questions BEFORE the model is ever called."""
    latest = state["messages"][-1]  # the newest message
    if not isinstance(latest, HumanMessage):
        return None  # nothing to check (for example a resume after approval)
    question = str(latest.content)
    reason = None
    if len(question) > MAX_QUESTION_CHARS:
        reason = f"is longer than {MAX_QUESTION_CHARS} characters"
    else:
        reason = radar_misuse(question)  # the trick rules (no AI, free)
    if reason is None:
        return None  # carry on as normal
    user = runtime.context.user_id if runtime.context else "unknown"
    store.log_event(user, "blocked question", f"{reason}: {question[:200]}")  # audit trail
    reply = AIMessage(
        content=f"I can't help with that request, because it {reason}. I only answer questions about the "
        "factory's alerts and data, and the data is read-only.",
        name=GUARD_NAME,
    )
    return {"messages": [reply], "jump_to": "end"}  # skip the model completely


@dynamic_prompt
def radar_prompt(request: ModelRequest) -> str:
    """Write the system prompt fresh for every model call, for THIS user's department and role."""
    ctx: RadarContext = request.runtime.context  # CONTEXT (Part 2): who is asking
    return get_radar_prompt(ctx)


def _same_call_count(messages, name: str, args: dict) -> int:
    """How many times did the agent already make exactly this tool call?"""
    count = 0
    for message in messages:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:  # every tool call in the history
                if call["name"] == name and call["args"] == args:
                    count += 1
    return count


@wrap_tool_call
def radar_tool_guard(request, handler):
    """Check every tool call: role, department, unsafe SQL, and loops. Log it either way.

    request.tool_call looks like {"name": "run_radar_sql", "args": {...}, "id": "call_1"}.
    handler(request) runs the real tool. If we do NOT call it, our own message is returned.
    """
    name = request.tool_call["name"]
    args = request.tool_call["args"]
    ctx: RadarContext = request.runtime.context
    logger.info(
        "Tool call: %s %s (user %s, %s)", name, args, ctx.user_id, ctx.department
    )  # audit trail

    def refuse(text: str, event: str) -> ToolMessage:
        store.log_event(ctx.user_id, event, f"{name} {str(args)[:200]}")  # record the refusal
        return ToolMessage(
            content=text, tool_call_id=request.tool_call["id"]
        )  # the AI reads this as an observation

    if name not in allowed_tools(ctx.department):  # a tool this department was never offered
        return refuse(
            f"ERROR: the tool '{name}' is not available to the {ctx.department} department.",
            "blocked tool",
        )
    if (
        guests.is_guest(ctx.user_id) and name in guests.BLOCKED_TOOLS
    ):  # a guest looks and asks: nothing is sent or saved
        return refuse(guests.REFUSAL, "blocked tool")
    if (
        name == "send_alert_email" and ctx.role not in ROLES_THAT_CAN_REQUEST_EMAIL
    ):  # authorisation (Part 2)
        return refuse("ERROR: only data stewards and admins may send alert emails.", "blocked tool")
    if name == "run_radar_sql":  # the department and safety checks for SQL
        query = str(args.get("query", ""))
        reason = find_unsafe_sql(query) or check_sql_access(query, ctx.department)
        if reason:
            return refuse(f"ERROR: this query was blocked because it {reason}.", "blocked SQL")
    # DOOM LOOP (Part 5): the same call for the 3rd time means the agent is stuck.
    previous = _same_call_count(request.state["messages"], name, args)  # includes this call itself
    if previous >= DOOM_LOOP_REPEATS:
        return refuse(
            f"ERROR: you already made this exact call {previous} times. Stop repeating it: "
            "answer with what you have, or try a different approach.",
            "doom loop stopped",
        )
    return handler(request)  # all good: run the real tool


# ---------------------------------------------------------------------------
# The number check (after_model): closes "nothing checks the final answer"
# ---------------------------------------------------------------------------
def _numbers(text: str, only_checkable: bool) -> list[float]:
    """Find the numbers in a text. only_checkable=True skips ids, dates and small whole numbers."""
    cleaned = re.sub(r"\b\d{4}-\d{2}(-\d{2})?\b", " ", text)  # remove dates like 2026-06-04
    cleaned = re.sub(r"\b[A-Za-z]{1,3}\d{1,3}\b", " ", cleaned)  # remove ids like R10, V07, F03, P1
    found = []
    for token in re.findall(r"\d[\d,]*\.?\d*", cleaned):  # numbers like 1,234.5
        value = float(token.replace(",", "").rstrip("."))
        if only_checkable and (
            (value == int(value) and value < 10) or value >= 1_000_000_0 or 1900 <= value <= 2100
        ):
            continue  # small whole numbers, long ids and years are not worth checking
        found.append(value)
    return found


_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_MONTH_NUMBER = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH_FIRST = re.compile(
    rf"\b{_MONTH}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.IGNORECASE
)  # September 30, 2026 / Sept. 30 / July 3rd
_DAY_FIRST = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b\.?(?:,?\s+(\d{{4}}))?", re.IGNORECASE
)  # 30 September 2026


def _dates_in_words(text: str) -> tuple[str, list[tuple[int, int, int | None]]]:
    """Dates written in words ('September 30, 2026', '30 Sept'). Returns the text WITHOUT them and the dates as (month, day, year or None).
    The tools write dates as 2026-09-30 and a model rewrites them for the reader; without this the day number looked like a loose number the data never held
    (found on 2026-11-26: a false 'these numbers were not found: 30' note on 5 of 24 answers). A lower-case 'may' is a verb, not a month."""
    found: list[tuple[int, int, int | None]] = []

    def take(month: str, day: str, year: str | None, whole: str) -> str:
        if month.lower() != "may" or month == "May":
            number = _MONTH_NUMBER[month.lower()[:3]]
            if 1 <= int(day) <= 31:
                found.append((number, int(day), int(year) if year else None))
                return " "
        return whole

    text = _MONTH_FIRST.sub(lambda m: take(m.group(1), m.group(2), m.group(3), m.group(0)), text)
    text = _DAY_FIRST.sub(lambda m: take(m.group(2), m.group(1), m.group(3), m.group(0)), text)
    return text, found


def _known_dates(evidence: str) -> list[tuple[int, int, int | None]]:
    """Every date the evidence holds, in ISO form (2026-09-30) or in words."""
    iso = [
        (int(m), int(d), int(y)) for y, m, d in re.findall(r"\b(\d{4})-(\d{2})-(\d{2})\b", evidence)
    ]
    return [*[(m, d, y) for m, d, y in iso], *_dates_in_words(evidence)[1]]


def unverified_numbers(answer: str, evidence: str) -> list[float]:
    """Numbers in the answer that appear nowhere in the evidence (allowing rounding and percent forms)."""
    known = _numbers(evidence, only_checkable=False)  # every number the tools returned
    missing = []
    answer, written_dates = _dates_in_words(
        answer
    )  # a date in words is compared as a DATE, not as a loose number
    holds = _known_dates(evidence)
    for month, day, year in written_dates:
        if not any(
            m == month and d == day and (year is None or y is None or y == year)
            for m, d, y in holds
        ):
            missing.append(float(day))  # an invented date is still flagged (by its day number)
    for number in _numbers(answer, only_checkable=True):
        ok = False
        for k in known:
            for candidate in (k, k * 100, k / 100):  # 0.14 may be shown as 14%
                if abs(number - candidate) <= max(
                    0.06, 0.01 * abs(candidate)
                ):  # rounding tolerance
                    ok = True
        if not ok:
            missing.append(number)
    return missing


@after_model(can_jump_to=[])  # runs after every model call; we only act on the final answer
def answer_number_check(state: AgentState, runtime) -> dict | None:
    """After the model's FINAL answer, check that its numbers came from the data."""
    last = state["messages"][-1]
    if not isinstance(last, AIMessage) or last.tool_calls or last.name == GUARD_NAME:
        return None  # only check final answers (no tool request, not our own refusal)
    evidence = " ".join(
        str(m.content) for m in state["messages"] if isinstance(m, (ToolMessage, HumanMessage))
    )
    missing = unverified_numbers(str(last.content), evidence)
    if not missing:
        return None  # every number is backed by evidence
    user = runtime.context.user_id if runtime.context else "unknown"
    store.log_event(user, "unverified numbers", f"{missing}")  # audit trail
    note = (
        "\n\n(Check: these numbers were not found in the data I retrieved: "
        + ", ".join(f"{m:g}" for m in missing)
        + ". Please verify them before relying on them.)"
    )
    fixed = AIMessage(
        content=str(last.content) + note, id=last.id, name=last.name
    )  # same id = replaces the old one
    return {"messages": [fixed]}


# ---------------------------------------------------------------------------
# Human-in-the-loop (Sprint 3 Part 2 built-in; Part 4: "pause so a human can approve, edit or reject")
# ---------------------------------------------------------------------------
def merge_scenarios(old: list | None, new: list | None) -> list:
    """The merge rule of the scenarios field. A model may call run_what_if twice IN THE SAME STEP, and each call adds its own scenario: the additions are joined
    in the order of the calls and only the last MAX_SCENARIOS are kept. Without a rule the framework refuses two writes to one field (InvalidUpdateError, found by a real model on 2026-11-26)."""
    return [*(old or []), *(new or [])][-MAX_SCENARIOS:]


class ScenarioState(AgentState):
    """The agent's STATE gets one extra field: the what-if scenarios of this conversation (Sprint 3 Part 2: custom state)."""

    scenarios: NotRequired[Annotated[list, merge_scenarios]]


class ScenarioMiddleware(AgentMiddleware[ScenarioState]):
    """Registers the extra state field. run_what_if writes it (with Command), compare_scenarios reads it."""

    state_schema = ScenarioState


@wrap_model_call
def radar_tool_filter(request: ModelRequest, handler):
    """Offer the model only the tools of the user's department (Sprint 3 Part 2: wrap_model_call, request interception)."""
    allowed = allowed_tools(request.runtime.context.department)
    if guests.is_guest(
        request.runtime.context.user_id
    ):  # a guest is never even offered a tool that sends or saves
        allowed = allowed - guests.BLOCKED_TOOLS
    offered = [t for t in request.tools if getattr(t, "name", None) in allowed]
    return handler(request.override(tools=offered))


# These actions PAUSE until a person decides (Sprint 3 Part 4). Reading and calculating never pause.
human_approval = HumanInTheLoopMiddleware(
    interrupt_on={
        name: {"allowed_decisions": ["approve", "reject"]}
        for name in ("send_alert_email", "send_chase_email", "add_vendor_note")
    },
    description_prefix="A person must approve this action before it runs.",
)

RADAR_MIDDLEWARE = [
    radar_input_guard,
    *privacy.pii_middleware(),  # personal data typed into a question is hidden before the model sees it
    radar_prompt,
    ScenarioMiddleware(),
    radar_tool_filter,
    radar_tool_guard,
    answer_number_check,
    human_approval,
]
