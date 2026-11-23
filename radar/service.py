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

from langgraph.types import Command  # how a paused run is resumed

from radar import store
from radar.config import MAX_AGENT_STEPS
from radar.context import RadarContext


def _config(thread_id: str) -> dict:
    """The run settings: which conversation, and a hard step limit (Part 5: iteration limit)."""
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_AGENT_STEPS * 2 + 1}


def _outcome(result: dict) -> dict:
    """Turn the agent's raw result into a small dictionary the page can use."""
    interrupts = result.get("__interrupt__")  # present only when the run paused
    if interrupts:
        request = interrupts[0].value["action_requests"][0]  # the email the agent wants to send
        return {"answer": None, "pending_email": {"tool": request["name"], "args": request["args"]}}
    last = result["messages"][-1]  # the final message
    return {"answer": str(last.content), "pending_email": None}


def ask(agent, question: str, thread_id: str, ctx: RadarContext) -> dict:
    """Ask one question. Returns {'answer': text or None, 'pending_email': dict or None}."""
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question.strip()}]},
        config=_config(thread_id),
        context=ctx,
    )
    return _outcome(result)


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
    result = agent.invoke(
        Command(resume={"decisions": [decision]}), config=_config(thread_id), context=ctx
    )
    return _outcome(result)
