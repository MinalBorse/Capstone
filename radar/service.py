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

import time  # to measure how long an answer takes

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError  # raised when the step limit is reached
from langgraph.types import Command  # how a paused run is resumed

from radar import store
from radar.config import MAX_AGENT_STEPS
from radar.context import RadarContext


def _config(thread_id: str) -> dict:
    """The run settings: which conversation, and a hard step limit (Part 5: iteration limit)."""
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_AGENT_STEPS * 2 + 1}


MAX_RESULT_CHARS = 600  # a tool result is shortened to this many characters in the trace
STEP_LIMIT_MESSAGE = (
    f"I stopped because this took more than {MAX_AGENT_STEPS} steps without a clear answer. "
    "Please ask a more specific question."
)


def _invoke(agent, payload, thread_id: str, ctx: RadarContext) -> dict:
    """Run the agent. At the step limit, stop cleanly with a message and an audit entry."""
    try:
        return agent.invoke(payload, config=_config(thread_id), context=ctx)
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
            by_id[message.tool_call_id]["result"] = str(message.content)[:MAX_RESULT_CHARS]
    try:  # the Sprint 3 cost rule: the reported cost, else the admin's token prices, else unknown
        from app.service import calculate_cost

        cost_usd = calculate_cost(tokens_in, tokens_out, reported)
    except Exception:  # noqa: BLE001  the cost is a nice extra: never let it break an answer
        cost_usd = None
    return {"steps": steps, "tokens": tokens_in + tokens_out, "cost_usd": cost_usd}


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


def ask(agent, question: str, thread_id: str, ctx: RadarContext) -> dict:
    """Ask one question. Returns the answer (or pending action) and the trace."""
    started = time.perf_counter()
    result = _invoke(
        agent, {"messages": [{"role": "user", "content": question.strip()}]}, thread_id, ctx
    )
    return _outcome(result, started)


def decide(
    agent, thread_id: str, ctx: RadarContext, approve: bool, reason: str = "Rejected by the user."
) -> dict:
    """Resume a paused run with the person's decision (alert email, chase email or vendor note)."""
    state = agent.get_state(_config(thread_id))  # what was the agent about to do?
    pending = (
        state.tasks[0].interrupts[0].value["action_requests"][0]
        if state.tasks and state.tasks[0].interrupts
        else None
    )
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
    return _outcome(result, started)
