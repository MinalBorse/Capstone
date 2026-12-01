"""
radar/service.py - run the agent, and handle the human's decision.

TWO STEPS FOR AN EMAIL (Sprint 3, Part 4: human-in-the-loop)
    1. ask()      the agent runs. If it asks to send an email, the run PAUSES and ask()
                  returns pending_email=... instead of an answer. Nothing was sent.
    2. decide()   a person clicks Approve or Reject. Approve marks the alert 'approved' (lock 2)
                  and RESUMES the paused run with an "approve" decision (lock 1). Reject
                  resumes with "reject": the email tool never runs.

The same thread_id is used for both steps: the checkpointer remembers where the run stopped.
"""

import re
import time  # to measure how long an answer takes

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError  # raised when the step limit is reached
from langgraph.types import Command  # how a paused run is resumed

from radar import guests, privacy, store
from radar.config import MAX_AGENT_STEPS
from radar.context import RadarContext

DEFAULT_STEPS_PER_LOOP = (
    4  # model, tools, and the two hooks after the model (number check, approval gate)
)


def steps_per_loop(agent) -> int:
    """How many graph steps ONE loop (a model call and its tools) costs for this agent.

    Every middleware hook before or after the model is a graph node, so it is one more
    step per loop. The limit below is counted in graph steps, so it must be computed from
    the real graph: otherwise adding middleware (the four PII layers add 8 steps) would
    silently shrink how many model calls a question may use.
    """
    try:
        hooks = sum(
            1
            for node in agent.get_graph().nodes
            if str(node).endswith((".before_model", ".after_model"))
        )
    except Exception:  # noqa: BLE001  a stand-in agent without a graph: use the Sprint 3 default
        return DEFAULT_STEPS_PER_LOOP
    return hooks + 2  # plus the model node and the tool node


TRACE_NAME = "AI ERP Manager: one question"  # what a run is called in LangSmith


def _config(thread_id: str, agent=None, ctx=None) -> dict:
    """The run settings: which conversation, and a hard step limit (Part 5: iteration limit).

    The limit allows MAX_AGENT_STEPS // 2 loops, however many middleware nodes each loop
    passes through. With a person's context, the run also gets a NAME, TAGS and a THREAD for
    the trace (LangSmith, when it is switched on): the department and the role, never the
    person's name or user id.
    """
    per_loop = DEFAULT_STEPS_PER_LOOP if agent is None else steps_per_loop(agent)
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": (MAX_AGENT_STEPS // 2) * per_loop + 1,
    }
    if ctx is not None:
        config["run_name"] = TRACE_NAME
        config["tags"] = ["ai-erp-manager", f"department:{ctx.department}", f"role:{ctx.role}"]
        config["metadata"] = {
            "thread_id": thread_id,
            "department": ctx.department,
            "role": ctx.role,
        }
    return config


def history(agent, thread_id: str) -> list[dict]:
    """A saved conversation as the Ask page shows it: the questions and the answers, in order.

    The tool calls and their results are left out: they are the steps behind an answer,
    not part of the talk.
    """
    messages = agent.get_state(_config(thread_id)).values.get("messages", [])
    chat = []
    for message in messages:
        text = str(message.content).strip()
        if isinstance(message, HumanMessage) and text:
            chat.append({"role": "user", "content": text})
        elif isinstance(message, AIMessage) and text and not message.tool_calls:
            chat.append({"role": "assistant", "content": text})
    return chat


def saved_answer(agent, thread_id: str, question: str) -> str | None:
    """The answer the assistant SAVED the last time this question was asked here, or None.

    Why this exists: the page shows a question first and then waits. If a person presses a
    switch or a button while the assistant is working, the page starts again and the answer
    never reaches the screen, although the assistant finishes and saves it. The page uses this
    to show it after all.
    """
    # the conversation holds the question with personal data hidden
    asked, _ = privacy.redact_text(question.strip())
    chat = history(agent, thread_id)
    for position in range(len(chat) - 1, -1, -1):
        if chat[position]["role"] == "user" and chat[position]["content"] == asked:
            after = chat[position + 1 :]
            return after[0]["content"] if after and after[0]["role"] == "assistant" else None
    return None


MAX_RESULT_CHARS = 600  # a tool result is shortened to this many characters in the trace
SHORTENED = (
    " … (shortened here; the assistant read all of it)"  # so a cut is never mistaken for the end
)
STEP_LIMIT_MESSAGE = (
    f"I stopped because this took more than {MAX_AGENT_STEPS} steps without a clear answer. "
    "Please ask a more specific question."
)


def _invoke(agent, payload, thread_id: str, ctx: RadarContext) -> dict:
    """Run the agent. At the step limit, stop cleanly with a message and an audit entry."""
    try:
        return agent.invoke(payload, config=_config(thread_id, agent, ctx), context=ctx)
    except GraphRecursionError:
        store.log_event(ctx.user_id, "step limit reached", thread_id)  # audit trail
        messages = agent.get_state(_config(thread_id)).values.get("messages", [])
        return {"messages": [*messages, AIMessage(content=STEP_LIMIT_MESSAGE, name="radar_guard")]}


def _trace(messages: list) -> dict:
    """What happened in the latest turn: tool steps, tokens and cost.

    Everything is plain Python (no numpy, no message objects), so it can be saved and shown.
    """
    start = (
        max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1) + 1
    )  # after the last question
    steps, by_id = [], {}
    tokens_in = tokens_out = 0
    tokens_team = 0  # tokens the team's specialists used for this answer
    reported = None
    for message in messages[start:]:
        if isinstance(message, AIMessage):
            usage = message.usage_metadata or {}
            tokens_in += int(usage.get("input_tokens", 0))
            tokens_out += int(usage.get("output_tokens", 0))
            cost = (message.response_metadata or {}).get("token_usage", {}).get("cost")
            if cost is not None:
                reported = (reported or 0.0) + float(cost)
            for call in message.tool_calls:
                step = {"tool": call["name"], "args": dict(call["args"]), "result": None}
                steps.append(step)
                by_id[call["id"]] = step
        elif isinstance(message, ToolMessage) and message.tool_call_id in by_id:
            text = str(message.content)
            step = by_id[message.tool_call_id]
            step["result"] = (
                text
                if len(text) <= MAX_RESULT_CHARS
                else text[:MAX_RESULT_CHARS].rstrip() + SHORTENED
            )
            # 12. a specialist of the team says in its last line what it used:
            # add that to the answer's own count
            if step["tool"].startswith("ask_") and step["tool"].endswith("_specialist"):
                used = re.search(r"tokens: (\d+)(?:; cost: ([0-9.]+))?\]\s*$", text)
                if used:
                    tokens_team += int(used.group(1))
                    if used.group(2):
                        reported = (reported or 0.0) + float(used.group(2))
    try:  # the Sprint 3 cost rule: the reported cost, else the admin's token prices, else unknown
        from app.costs import calculate_cost

        cost_usd = calculate_cost(tokens_in, tokens_out, reported)
    except Exception:  # noqa: BLE001  the cost is a nice extra: never let it break an answer
        cost_usd = None
    return {
        "steps": steps,
        # the supervisor's own tokens plus those of the specialists it asked
        # (the single assistant has none)
        "tokens": tokens_in + tokens_out + tokens_team,
        "tokens_team": tokens_team,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": cost_usd,
    }


def _outcome(result: dict, started: float | None = None) -> dict:
    """Turn the agent's raw result into a small dictionary the page can use."""
    trace = _trace(result.get("messages", []))
    trace["elapsed_s"] = None if started is None else round(time.perf_counter() - started, 1)
    interrupts = result.get("__interrupt__")  # present only when the run paused
    if interrupts:
        request = interrupts[0].value["action_requests"][0]  # the action the agent wants to take
        return {
            "answer": None,
            "pending_email": {"tool": request["name"], "args": request["args"]},
            **trace,
        }
    last = result["messages"][-1]  # the final message
    return {"answer": str(last.content), "pending_email": None, **trace}


def _log_usage(ctx: RadarContext, thread_id: str, outcome: dict) -> None:
    """Record what one answer cost, so the admin's "AI model and cost" tab has real figures.

    Never breaks an answer: the cost is a nice extra. Runs that report no tokens (the stand-in
    models used in tests) are not recorded.
    """
    if not outcome.get("tokens"):
        return
    try:
        from app import memory  # the Sprint 3 usage table (memory.db)

        memory.log_usage(
            ctx.user_id,
            thread_id,
            memory.current_model(),
            outcome["tokens_in"],
            outcome["tokens_out"],
            outcome["cost_usd"],
        )
    except Exception:  # noqa: BLE001
        pass


def ask(agent, question: str, thread_id: str, ctx: RadarContext) -> dict:
    """Ask one question. Returns the answer (or pending action) and the trace."""
    started = time.perf_counter()
    # Personal data is hidden BEFORE the agent is called. Middleware alone is too late for storage:
    # the checkpointer saves a copy of the typed question at the very start of a run.
    clean, redacted = privacy.redact_text(question.strip())
    if redacted:
        store.log_event(
            ctx.user_id, "personal data redacted", ", ".join(redacted)
        )  # the kinds, never the values
    result = _invoke(agent, {"messages": [{"role": "user", "content": clean}]}, thread_id, ctx)
    outcome = _outcome(result, started)
    _log_usage(ctx, thread_id, outcome)
    # A GUEST NEVER WAITS FOR AN APPROVAL. A guest is not offered a tool that sends or saves, but a
    # model can ask for one anyway, and the pause for approval comes before the tool is checked.
    # So the request is rejected here at once: the guest sees no approval card, and the model reads
    # the refusal and says so. Checked a few times, in case the model asks again.
    for _ in range(3):
        if not (outcome["pending_email"] and guests.is_guest(ctx.user_id)):
            break
        store.log_event(
            ctx.user_id, "blocked tool", f"{outcome['pending_email']['tool']} (a guest)"
        )
        outcome = decide(agent, thread_id, ctx, approve=False, reason=guests.REFUSAL)
    return {**outcome, "redacted": redacted}


IGNORED = {
    "answer": (
        "Nothing was waiting for a decision, so this one was ignored. The first decision stands."
    ),
    "pending_email": None,
    "ignored": True,
}


def decide(
    agent, thread_id: str, ctx: RadarContext, approve: bool, reason: str = "Rejected by the user."
) -> dict:
    """Resume a paused run with the person's decision (alert email, chase email or vendor note)."""
    if approve and guests.is_guest(
        ctx.user_id
    ):  # a second lock: a guest is never offered these tools in the first place
        store.log_event(ctx.user_id, "blocked tool", "a guest tried to approve an action")
        approve, reason = False, "A guest can look and ask, but cannot send or save anything."
    state = agent.get_state(_config(thread_id))  # what was the agent about to do?
    pending = (
        state.tasks[0].interrupts[0].value["action_requests"][0]
        if state.tasks and state.tasks[0].interrupts
        else None
    )
    if pending is None:
        # NOTHING IS WAITING. A second click (approve, then reject a second later) used to
        # restart the finished run, and the model wrote another answer about it (seen in the
        # author's re-test, 2026-12-01). The first decision stands; this one is noted.
        store.log_event(
            ctx.user_id,
            "decision ignored",
            f"{'approve' if approve else 'reject'}: nothing was waiting",
        )
        return {**IGNORED, "steps": [], "tokens": 0, "cost_usd": None, "elapsed_s": 0.0}
    tool = pending["name"] if pending else None
    label = {
        "send_alert_email": "email",
        "send_chase_email": "chase email",
        "add_vendor_note": "vendor note",
    }.get(tool, str(tool))  # readable audit wording
    args = pending["args"] if pending else {}
    target = args.get("alert_id") or args.get("draft_id")  # what the person is approving
    if approve and tool:
        # LOCK 2: mark it approved in the store (the tool refuses anything not approved)
        if tool == "send_alert_email" and target:
            store.set_status(target, "approved")
        elif tool == "send_chase_email" and target:
            store.set_chase_status(target, "approved")
        store.log_event(
            ctx.user_id, f"{label} approved", str(target or args.get("vendor_id", ""))
        )  # audit trail
        decision = {"type": "approve"}  # LOCK 1: tell the paused run to go ahead
    else:
        if tool:
            store.log_event(
                ctx.user_id, f"{label} rejected", str(target or args.get("vendor_id", ""))
            )
        decision = {"type": "reject", "message": reason}  # the tool never runs
    started = time.perf_counter()
    result = _invoke(agent, Command(resume={"decisions": [decision]}), thread_id, ctx)
    outcome = _outcome(result, started)
    _log_usage(ctx, thread_id, outcome)
    return outcome
