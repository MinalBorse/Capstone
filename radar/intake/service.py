# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/service.py - start an upload, and apply the person's decision.

TWO STEPS (the same idea as radar/service.py for emails)
    start()    runs the graph until it PAUSES at the human review. Nothing is loaded yet.
    decide()   resumes the paused graph with the person's answer (approve, edit or reject).
The same thread_id is used for both: the checkpointer remembers where the graph stopped.
"""

from langgraph.types import Command


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _outcome(result: dict) -> dict:
    """The graph's raw result as a small dictionary: either a review to show, or a final status."""
    interrupts = result.get("__interrupt__")
    if interrupts:  # paused: a person must decide
        return {"status": "needs_review", "review": interrupts[0].value, "state": result}
    return {
        "status": result.get("status"),
        "error": result.get("error"),
        "report": result.get("report"),
        "alerts": result.get("alerts", []),
        "rules_run": result.get("rules_run", []),
        "validation": result.get("validation"),
        "state": result,
    }


def start(graph, filename: str, raw: bytes, thread_id: str, user_id: str) -> dict:
    """Upload a file: inspect it, propose a mapping, and pause for review."""
    return _outcome(
        graph.invoke(
            {"filename": filename, "raw": raw, "user_id": user_id}, config=_config(thread_id)
        )
    )


def decide(
    graph,
    thread_id: str,
    action: str,
    user_id: str,
    mapping: dict | None = None,
    date_choice: dict | None = None,
) -> dict:
    """Resume with the decision. action: 'approve', 'edit' (needs mapping {field: column}) or 'reject'."""
    decision = {
        "action": action,
        "approved_by": user_id,
        "mapping": mapping or {},
        "date_choice": date_choice or {},
    }
    return _outcome(graph.invoke(Command(resume=decision), config=_config(thread_id)))
