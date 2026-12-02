"""
radar/context.py - who is asking: the signed-in user WITH a department and a role.

CONTEXT VS STATE (Sprint 3, Part 2)
    State changes during a conversation (messages, tool results).
    Context is fixed for the whole run (who the user is). This class is the CONTEXT.
    It is passed to the agent as agent.invoke(..., context=RadarContext(...)), and
    read by the middleware (request.runtime.context) and by tools (ToolRuntime).

WHY A NEW CLASS AND NOT app/context.py?
    UserContext (Sprint 3) has no department. Changing a frozen class that the whole
    Sprint 3 app uses is risky, so the radar has its own, and builds it FROM the
    signed-in user.
"""

from dataclasses import dataclass  # a small record type

from app.context import UserContext  # the Sprint 3 user
from radar import store  # where department and role are stored


@dataclass(frozen=True)  # frozen=True: the values cannot be changed after creation
class RadarContext:
    user_id: str  # the username, e.g. "maria"
    display_name: str  # shown in the app
    role: str  # analyst, manager, steward or admin
    department: str  # Purchasing, Production, Logistics, or All (admins)
    answer_style: str = "short"  # "short" or "detailed"


def trace_config(name: str, ctx: "RadarContext | None" = None, evaluation: bool = False) -> dict:
    """The NAME and TAGS of one model call in LangSmith, named like the assistant's runs.

    "AI ERP Manager: <name>", the tag ai-erp-manager, the department and the role; never the
    person's name or user id. An evaluation run gets the tag "evaluation", so it can be told apart
    from real use. Added 2026-12-02 after the hand test: the calls of the order confirmations,
    price lists and write-ups showed in LangSmith only as "RunnableSequence" and "ChatOpenAI".
    """
    tags = ["ai-erp-manager"]
    if evaluation:
        tags.append("evaluation")
    if ctx is not None:
        tags += [f"department:{ctx.department}", f"role:{ctx.role}"]
    return {"run_name": f"AI ERP Manager: {name}", "tags": tags}


def radar_answer_style(saved: str) -> str:
    """The radar knows two answer lengths: "Detailed answers" gives "detailed", all else "short"."""
    return "detailed" if saved == "detailed" else "short"


def context_for(user: UserContext) -> RadarContext | None:
    """Build the radar context for a signed-in user, or None if they have no department yet."""
    style = radar_answer_style(user.answer_style)  # the user card's choice reaches the radar
    profile = store.get_profile(user.user_id)  # saved by an admin
    if profile is not None:  # an admin assigned a department and role
        return RadarContext(
            user.user_id, user.display_name, profile["role"], profile["department"], style
        )
    if user.role == "admin":  # the Sprint 3 admin may see everything
        return RadarContext(user.user_id, user.display_name, "admin", "All", style)
    return None  # nobody assigned this user: the page tells them to ask an admin
