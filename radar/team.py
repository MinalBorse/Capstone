# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/team.py - a SUPERVISOR and SPECIALIST agents (Sprint 3: multi-agent, least privilege). The single agent of radar/agent.py stays; this is a second way to ask.

THE DESIGN
    SPECIALIST   an agent with a fixed subset of the READ-ONLY tools, cut again by the user's department (so a Production user's specialist never holds a purchasing tool).
    SUPERVISOR   an agent with NO data tool of its own: only one "ask the <specialist>" tool for each specialist the user's department may reach. It picks, asks a clear self-contained
                 question, and puts the answer into words. A specialist does not see the conversation, so the question must carry the ids and dates.
    EVERY OLD LOCK STAYS: the input guard and personal-data hiding on the supervisor; on the supervisor and on every specialist the tool filter, the tool guard (a tool outside the department
    is refused and logged), the loop stop and the number check on the final answer.
    THE TEAM ONLY READS. These are never given to a specialist, so the team cannot change anything: send_alert_email, send_chase_email, add_vendor_note, draft_chase_email (they send or save),
    run_what_if and compare_scenarios (they keep scenarios in the agent's own state), run_radar_sql (free SQL has its own checks and stays with the single agent). Anything that needs a person's
    approval (an e-mail, a note) is done with the single agent or on a desk page; the supervisor says so.

WHAT IS PROVEN WHERE. That a specialist can only hold tools its department may use, that none has a side effect, that the supervisor has no data tool, that a forbidden tool call is refused and that every
delegation is logged: with scripted models (tests/radar/test_team.py, free). Whether a real model asks the RIGHT specialist: evaluation/run_team_eval.py --ai, with a key; NOT run in the sandbox.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelRequest,
    dynamic_prompt,
    wrap_model_call,
    wrap_tool_call,
)
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from radar import privacy, store
from radar.context import RadarContext
from radar.departments import allowed_tools
from radar.middleware import (
    DOOM_LOOP_REPEATS,
    answer_number_check,
    radar_input_guard,
    radar_tool_filter,
    radar_tool_guard,
)
from radar.prompts import get_radar_prompt
from radar.service import steps_per_loop
from radar.tools import RADAR_TOOLS

logger = logging.getLogger(__name__)

SPECIALIST_ROUNDS = 6  # a specialist may go round (model, then tools) at most this many times for one question; the step limit is worked out from it like the single agent's
SUPERVISOR_DELEGATIONS = 4  # and the supervisor may ask at most this many times for one question

SPECIALISTS = {
    "alerts": {
        "label": "alert desk",
        "home": {"Purchasing", "Production", "Logistics"},
        "tools": {
            "list_open_alerts",
            "find_similar_alerts",
            "get_alert_details",
            "investigate_alert",
            "search_glossary",
            "get_daily_briefing",
        },
    },
    "purchasing": {
        "label": "purchasing specialist",
        "home": {"Purchasing"},
        "tools": {
            "list_overdue_orders",
            "get_vendor_scorecard",
            "get_vendor_ranking",
            "get_impact_chain",
            "get_quality_view",
            "explain_cost_change",
        },
    },
    "planning": {
        "label": "planning specialist",
        "home": {"Logistics"},
        "tools": {
            "get_runout_dates",
            "get_inventory_advice",
            "get_impact_chain",
            "estimate_delay_cost",
            "draft_customer_notice",
            "get_logistics_alerts",
        },
    },
    "plant": {
        "label": "plant specialist",
        "home": {"Production"},
        "tools": {
            "get_readiness",
            "get_quality_view",
            "explain_cost_change",
            "get_maintenance_view",
            "get_safety_view",
        },
    },
    "delivery": {
        "label": "delivery specialist",
        "home": {"Purchasing", "Logistics"},
        "tools": {"delivery_summary", "explain_delivery_change", "worst_delivery_lines"},
    },
}
# what each tool answers, in words: the description of a specialist is built from the tools it REALLY holds for the user's department.
# CHANGED 2026-12-01: in all three runs of the team test the supervisor sent "Is a carrier or a customer causing trouble?" to the
# delivery specialist (TM-16) and a Production person's "Which vendors need attention first?" to the plant specialist (TM-24).
# The supervisor sees only these phrases, so they now say what each tool does NOT answer as well. The cases and the marks are unchanged.
TOOL_BLURBS = {
    "list_open_alerts": "what is wrong right now",
    "find_similar_alerts": "whether something like this was seen before",
    "get_alert_details": "the details of one alert",
    "investigate_alert": "the likely cause of one alert",
    "search_glossary": "what a term means",
    "get_daily_briefing": "what to look at first today",
    "list_overdue_orders": "which purchase orders are overdue",
    "get_vendor_scorecard": "one vendor's scorecard",
    "get_vendor_ranking": "which vendors need attention first",
    "get_impact_chain": "who or what depends on a vendor",
    "get_quality_view": "which production batches look bad (it names each batch's vendor, but does not rank vendors)",
    "explain_cost_change": "what a cost change was made of",
    "get_runout_dates": "which stocks will run low",
    "get_inventory_advice": "whether the safety stock is right",
    "estimate_delay_cost": "what a delay could cost (at cost)",
    "draft_customer_notice": "a draft notice for a customer (never sent)",
    "get_logistics_alerts": "whether a carrier or a customer is causing trouble: a carrier that got slower or dearer, or one customer whose orders keep waiting",
    "get_readiness": "which production orders starting soon are short of material",
    "get_maintenance_view": "how much time the lines lost to downtime and which orders planned maintenance touches (demonstration data)",
    "get_safety_view": "overdue safety inspections and near-misses (demonstration data)",
    "delivery_summary": "how often orders arrive on time and in full (a percentage per vendor or customer), not who is causing trouble",
    "explain_delivery_change": "why the on-time and in-full percentage changed between two periods",
    "worst_delivery_lines": "the order lines that arrived latest or least complete",
}
NEVER_IN_A_SPECIALIST = {
    "send_alert_email",
    "send_chase_email",
    "add_vendor_note",
    "draft_chase_email",
    "run_what_if",
    "compare_scenarios",
    "run_radar_sql",
}


def specialist_tool_names(name: str, department: str) -> set:
    """The tools one specialist really holds for a department: its fixed read-only set, cut by what the department may use. A specialist is only for its HOME departments (and for admins)."""
    spec = SPECIALISTS[name]
    if department != "All" and department not in spec["home"]:
        return set()
    return (spec["tools"] - NEVER_IN_A_SPECIALIST) & allowed_tools(department)


def specialists_for(department: str) -> list[str]:
    """The specialists a department can reach (one with no tool left for it is not offered)."""
    return [name for name in SPECIALISTS if specialist_tool_names(name, department)]


def describe(name: str, department: str) -> str:
    """What a specialist can answer FOR THIS DEPARTMENT, built from the tools it really holds."""
    return "; ".join(TOOL_BLURBS[t] for t in sorted(specialist_tool_names(name, department)))


def delegation_tool_name(name: str) -> str:
    return f"ask_{name}_specialist"


# ---------------------------------------------------------------------------
# prompts
# ---------------------------------------------------------------------------
def make_specialist_prompt(name: str):
    @dynamic_prompt
    def specialist_prompt(request: ModelRequest) -> str:
        ctx: RadarContext = request.runtime.context
        mine = ", ".join(sorted(specialist_tool_names(name, ctx.department)))
        return (
            get_radar_prompt(ctx)
            + f"\n\n## Your place in the team\nYou are the {SPECIALISTS[name]['label']} of the AI ERP Manager team. A supervisor asks you one question and does not see your tools. Your tools are: {mine}. "
            "Answer only from them, briefly and with the facts the tool gave (repeat its definition line and say how many lines a number rests on). Never invent or calculate a number. "
            "You can only read: you cannot send anything or save anything. If your tools cannot answer, reply in one sentence beginning with OUTSIDE MY TOOLS and say what is missing."
        )

    return specialist_prompt


@dynamic_prompt
def supervisor_prompt(request: ModelRequest) -> str:
    ctx: RadarContext = request.runtime.context
    team = "\n".join(
        f"- {delegation_tool_name(n)}: it can answer {describe(n, ctx.department)}."
        for n in specialists_for(ctx.department)
    )
    return (
        f"You are the supervisor of the AI ERP Manager team for {'all departments' if ctx.department == 'All' else 'the ' + ctx.department + ' department'}, helping {ctx.display_name} ({ctx.role}). "
        "You have NO data tool of your own: you only ask specialists, and you put what they return into plain words.\n"
        f"Your specialists:\n{team}\n"
        "Rules: choose the specialist whose description fits the question. Ask ONE clear, self-contained question (the specialist does not see this conversation, so put every id, date and name in it). "
        f"You may ask up to {SUPERVISOR_DELEGATIONS} times. Use only the numbers the specialists returned, never calculate one yourself, and say which specialist you relied on. "
        "The team can only READ. If the person wants something sent, a note saved, a draft e-mail saved, a what-if scenario or a free SQL query, say plainly that the team cannot do that and that the single "
        "assistant or the desk page does it. If no specialist fits the question, say so in one sentence. "
        "Ranking vendors, their scorecards and chasing them belong to Purchasing: if no specialist of this department does that, say so and ask nobody."
    )


# ---------------------------------------------------------------------------
# the supervisor's own guards (the specialists reuse the ones of the single agent)
# ---------------------------------------------------------------------------
@wrap_model_call
def team_tool_filter(request: ModelRequest, handler):
    """Offer the supervisor only the specialists the user's department can reach."""
    offered_names = {
        delegation_tool_name(n) for n in specialists_for(request.runtime.context.department)
    }
    return handler(
        request.override(
            tools=[t for t in request.tools if getattr(t, "name", None) in offered_names]
        )
    )


@wrap_tool_call
def team_tool_guard(request, handler):
    """Refuse anything but an offered delegation, and stop a supervisor that asks too often or asks the same question again and again.
    The delegations of ONE reply run together, so each one is judged by its POSITION among all the delegations of the conversation (the first four are fine), not by how many there are in the end."""
    name, args, ctx = request.tool_call["name"], request.tool_call["args"], request.runtime.context

    def refuse(text: str, event: str) -> ToolMessage:
        store.log_event(ctx.user_id, event, f"{name} {str(args)[:200]}")
        return ToolMessage(content=text, tool_call_id=request.tool_call["id"])

    if name not in {delegation_tool_name(n) for n in specialists_for(ctx.department)}:
        return refuse(
            f"ERROR: '{name}' is not a specialist you can ask (the supervisor has no data tools).",
            "blocked tool",
        )
    calls = [
        c
        for m in request.state["messages"]
        if isinstance(m, AIMessage)
        for c in m.tool_calls
        if c["name"].startswith("ask_")
    ]
    ids = [c["id"] for c in calls]
    position = ids.index(request.tool_call["id"]) if request.tool_call["id"] in ids else len(ids)
    if position >= SUPERVISOR_DELEGATIONS:
        return refuse(
            f"ERROR: you already asked {SUPERVISOR_DELEGATIONS} times. Answer with what you have.",
            "doom loop stopped",
        )
    if (
        sum(1 for c in calls[:position] if c["name"] == name and c["args"] == args) + 1
        >= DOOM_LOOP_REPEATS
    ):
        return refuse(
            "ERROR: you already asked this exact question 3 times. Answer with what you have.",
            "doom loop stopped",
        )
    return handler(request)


# ---------------------------------------------------------------------------
# building the team
# ---------------------------------------------------------------------------
def _text(message) -> str:
    content = getattr(message, "content", "")
    return (
        content
        if isinstance(content, str)
        else " ".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content
        )
    )


def _run_clean(call):
    """Run a specialist as its OWN run. A nested agent call would inherit the supervisor's run configuration (its saved-state thread and step counter) through Python's context and behave like a
    half-attached sub-graph; a fresh worker thread starts with no inherited context, so the specialist is a clean, separate run."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(call).result()


def build_specialist(name: str, model, department: str, checkpointer=None):
    """One specialist agent for one department: only its read-only tools that the department may use, and the same guards as the single agent (no approval pause is needed: it cannot change anything)."""
    names = specialist_tool_names(name, department)
    tools = [t for t in RADAR_TOOLS if t.name in names]
    return create_agent(
        model=model,
        tools=tools,
        middleware=[
            *privacy.pii_middleware(),
            make_specialist_prompt(name),
            radar_tool_filter,
            radar_tool_guard,
            answer_number_check,
        ],
        checkpointer=checkpointer,
        context_schema=RadarContext,
    )


def _delegation_tool(name: str, specialist_model):
    spec = SPECIALISTS[name]

    @tool(
        delegation_tool_name(name),
        description=f"Ask the {spec['label']} ONE clear, self-contained question (it does not see this conversation: put every id, date and name in it). What it can answer depends on the user's department: see the list in your instructions.",
    )
    def ask_specialist(question: str, runtime: ToolRuntime) -> str:
        ctx: RadarContext = runtime.context
        if name not in specialists_for(ctx.department):
            return (
                f"ERROR: the {spec['label']} is not available to the {ctx.department} department."
            )
        store.log_event(
            ctx.user_id, "delegated", f"{name}: {question[:200]}"
        )  # the audit trail: who asked which specialist what
        try:
            agent = build_specialist(name, specialist_model, ctx.department)
            result = _run_clean(
                lambda: agent.invoke(
                    {"messages": [HumanMessage(content=question)]},
                    context=ctx,
                    config={
                        "recursion_limit": SPECIALIST_ROUNDS * steps_per_loop(agent) + 1,
                        # A specialist runs apart from the supervisor, so in a tracing service it is its OWN trace, not a step inside
                        # the supervisor's. It gets a name and tags so it can be found: the department and the role, never the person.
                        "run_name": f"AI ERP Manager: {spec['label']}",
                        "tags": [
                            "ai-erp-manager",
                            "specialist",
                            f"department:{ctx.department}",
                            f"role:{ctx.role}",
                        ],
                        "metadata": {
                            "specialist": name,
                            "department": ctx.department,
                            "role": ctx.role,
                        },
                    },
                )
            )
        except Exception as error:  # a failing specialist must not break the supervisor
            logger.exception("Specialist %s failed", name)
            return f"ERROR: the {spec['label']} could not answer ({type(error).__name__})."
        messages = result["messages"]
        used = [c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
        blocked = sum(
            1
            for m in messages
            if isinstance(m, ToolMessage) and str(m.content).startswith("ERROR: the tool '")
        )
        tokens = sum(
            (getattr(m, "usage_metadata", None) or {}).get("total_tokens", 0)
            for m in messages
            if isinstance(m, AIMessage)
        )
        answer = _text(messages[-1]) if messages else ""
        costs = [
            ((m.response_metadata or {}).get("token_usage", {}) or {}).get("cost")
            for m in messages
            if isinstance(m, AIMessage)
        ]
        known = [float(c) for c in costs if c is not None]
        cost = (
            f"; cost: {sum(known):.6f}" if known else ""
        )  # read by radar/service.py, so a team answer shows what the whole team cost
        return f"{answer}\n[answered by the {spec['label']}; tools used: {', '.join(used) or 'none'}; refused calls: {blocked}; tokens: {tokens}{cost}]"

    return ask_specialist


def build_team_agent(model=None, checkpointer=None, specialist_model=None):
    """The supervisor agent. model/checkpointer can be passed in (tests pass scripted models and a memory saver); specialist_model is the model of the specialists (default: the same one)."""
    if model is None:
        from app.llm import get_llm
        from app.memory import current_model

        model = get_llm(current_model())
    if checkpointer is None:
        from app.memory import get_checkpointer

        checkpointer = get_checkpointer()
    tools = [_delegation_tool(name, specialist_model or model) for name in SPECIALISTS]
    return create_agent(
        model=model,
        tools=tools,
        middleware=[
            radar_input_guard,
            *privacy.pii_middleware(),
            supervisor_prompt,
            team_tool_filter,
            team_tool_guard,
            answer_number_check,
        ],
        checkpointer=checkpointer,
        context_schema=RadarContext,
    )
