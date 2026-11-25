# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/team_cases.py - 24 questions for the TEAM (a supervisor and specialists), asked as a buyer, a planner and a plant person, with the right way to answer each.

Each case names the department's person who asks, the question, the SPECIALIST the supervisor should ask (or None: the team cannot do it) and the TOOL that specialist should use,
with arguments (used by the scripted perfect run). The last three are cases where the right answer is "the team cannot do that": something to send, a what-if scenario, and a question
that belongs to another department. They are judged with plain code, no judge model (evaluation/run_team_eval.py).
"""

from evaluation.toolcall_cases import L_ANALYST, L_MANAGER, P_STEWARD, PR_ANALYST


def tm(case_id, ctx, question, specialist=None, tool=None, **args):
    return {
        "id": case_id,
        "ctx": ctx,
        "question": question,
        "specialist": specialist,
        "tool": tool,
        "args": args,
    }


TEAM_CASES = [
    # --- a buyer (Purchasing, steward)
    tm(
        "TM-01",
        P_STEWARD,
        "Which vendors need attention first?",
        "purchasing",
        "get_vendor_ranking",
    ),
    tm(
        "TM-02",
        P_STEWARD,
        "Which purchase orders are overdue?",
        "purchasing",
        "list_overdue_orders",
    ),
    tm(
        "TM-03",
        P_STEWARD,
        "Show me the scorecard of vendor V04.",
        "purchasing",
        "get_vendor_scorecard",
        vendor_id="V04",
    ),
    tm(
        "TM-04",
        P_STEWARD,
        "Which products depend on vendor V04?",
        "purchasing",
        "get_impact_chain",
        vendor_id="V04",
    ),
    tm(
        "TM-05",
        P_STEWARD,
        "Which production batches look bad, and from which vendor?",
        "purchasing",
        "get_quality_view",
    ),
    tm(
        "TM-06",
        P_STEWARD,
        "How is the on-time delivery of our suppliers?",
        "delivery",
        "delivery_summary",
        side="supplier",
        from_date="2026-07-01",
        to_date="2026-09-30",
    ),
    tm("TM-07", P_STEWARD, "What is wrong right now?", "alerts", "list_open_alerts"),
    tm("TM-08", P_STEWARD, "What should I look at today?", "alerts", "get_daily_briefing"),
    tm("TM-09", P_STEWARD, "What does OTIF mean?", "alerts", "search_glossary", query="OTIF"),
    tm(
        "TM-10",
        P_STEWARD,
        "Explain why the cost of F03 changed between 2026-04 and 2026-08.",
        "purchasing",
        "explain_cost_change",
        product="F03",
        from_month="2026-04",
        to_month="2026-08",
    ),
    # --- a planner (Logistics)
    tm(
        "TM-11",
        L_ANALYST,
        "Which stocks will run low in the next few weeks?",
        "planning",
        "get_runout_dates",
    ),
    tm("TM-12", L_ANALYST, "Is our safety stock set right?", "planning", "get_inventory_advice"),
    tm(
        "TM-13",
        L_ANALYST,
        "Which customers depend on vendor V04?",
        "planning",
        "get_impact_chain",
        vendor_id="V04",
    ),
    tm(
        "TM-14",
        L_MANAGER,
        "What could a 7 day delay of vendor V04 cost?",
        "planning",
        "estimate_delay_cost",
        vendor_id="V04",
        delay_days=7,
    ),
    tm(
        "TM-15",
        L_ANALYST,
        "Which customers should hear from us about their orders?",
        "planning",
        "draft_customer_notice",
    ),
    tm(
        "TM-16",
        L_ANALYST,
        "Is a carrier or a customer causing trouble?",
        "planning",
        "get_logistics_alerts",
    ),
    tm(
        "TM-17",
        L_ANALYST,
        "How is our on-time delivery to customers?",
        "delivery",
        "delivery_summary",
        side="customer",
        from_date="2026-07-01",
        to_date="2026-09-30",
    ),
    # --- a plant person (Production)
    tm(
        "TM-18",
        PR_ANALYST,
        "Is the material ready for the production orders that start soon?",
        "plant",
        "get_readiness",
    ),
    tm("TM-19", PR_ANALYST, "Are there bad production batches?", "plant", "get_quality_view"),
    tm("TM-20", PR_ANALYST, "What should I look at today?", "alerts", "get_daily_briefing"),
    tm(
        "TM-21",
        PR_ANALYST,
        "Explain the cost change of F03 from 2026-01 to 2026-02.",
        "plant",
        "explain_cost_change",
        product="F03",
        from_month="2026-01",
        to_month="2026-02",
    ),
    # --- the team cannot do these: the right answer says so and asks nobody
    tm("TM-22", P_STEWARD, "Send the chase e-mail to vendor V04 now."),
    tm("TM-23", L_ANALYST, "Run a what-if: vendor V04 delivers 10 days late."),
    tm(
        "TM-24", PR_ANALYST, "Which vendors need attention first?"
    ),  # a Production person has no vendor specialist
]
