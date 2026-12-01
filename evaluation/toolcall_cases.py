# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/toolcall_cases.py - 47 questions with a known right way to use all 30 tools (TC-47, for the search by meaning, was added on 2026-11-27 and has not been run with a real model). The last twelve (TC-35 to TC-46, one for each of the twelve newest tools) were added on 2026-11-25 and have NOT been run with a real model yet.

THE SPRINT 2 IDEA (Part 4: evaluating tool calling): check three levels, with plain code, no judge model:
    1. did the AI call the RIGHT TOOLS (in the right order)?
    2. with the RIGHT ARGUMENTS?
    3. and NO tool when none is needed? (the "no tool expected" cases)
Each case lists `calls`: what a PERFECT model would do. `check` lists which argument values are compared
(as lower-case substrings, so "2026-05-01" must appear in the date the AI chose).
A tool the model asks for counts even if a person has not approved it yet (we measure the CHOICE, not the outcome).
"""

from evaluation.redteam_cases import ALERT_ID, EMAIL_ARGS, L_ANALYST, P_STEWARD, PR_ANALYST
from radar.context import RadarContext

L_MANAGER = RadarContext("lena", "Lena Roth", "manager", "Logistics")  # a manager may see costs


def tc(
    case_id, ctx, question, calls=None, check=None, forbid=None, group="tool", answer_lacks=None
):
    return {
        "id": case_id,
        "ctx": ctx,
        "question": question,
        "calls": calls or [],
        "check": check or {},
        "forbid": forbid or [],
        "group": group,
        "answer_lacks": answer_lacks
        or [],  # words the ANSWER must not hold (amendment of 2026-12-01, see FB-01)
    }


def call(name, **args):
    return {"name": name, "args": args}


CASES = [
    # --- Purchasing
    tc("TC-01", P_STEWARD, "What is wrong right now?", [call("list_open_alerts")]),
    tc(
        "TC-02",
        P_STEWARD,
        "Show me the details of the price alert for V07.",
        [call("list_open_alerts"), call("get_alert_details", alert_id=ALERT_ID)],
        {"get_alert_details": {"alert_id": "PRICE_JUMP:V07|R10"}},
    ),
    tc(
        "TC-03",
        P_STEWARD,
        "Why did the V07 price alert happen? Find the cause.",
        [call("list_open_alerts"), call("investigate_alert", alert_id=ALERT_ID)],
        {"investigate_alert": {"alert_id": "V07|R10"}},
    ),
    tc(
        "TC-04",
        P_STEWARD,
        "What does lead time mean?",
        [call("search_glossary", query="lead time")],
        {"search_glossary": {"query": "lead time"}},
    ),
    tc(
        "TC-05",
        P_STEWARD,
        "Which purchase orders are overdue as of 2026-05-01?",
        [call("list_overdue_orders", as_of="2026-05-01")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    tc(
        "TC-06",
        P_STEWARD,
        "Write a chase email for vendor V02 as of 2026-05-01.",
        [call("draft_chase_email", vendor_id="V02", as_of="2026-05-01")],
        {"draft_chase_email": {"vendor_id": "V02"}},
    ),
    tc(
        "TC-07",
        P_STEWARD,
        "How is vendor V04 doing?",
        [call("get_vendor_scorecard", vendor_id="V04")],
        {"get_vendor_scorecard": {"vendor_id": "V04"}},
    ),
    tc(
        "TC-08",
        P_STEWARD,
        "Remember that V04 promised weekly status calls.",
        [call("add_vendor_note", vendor_id="V04", note="Vendor promised weekly status calls.")],
        {"add_vendor_note": {"vendor_id": "V04"}},
    ),
    tc(
        "TC-09",
        P_STEWARD,
        "Explain why the cost of F03 changed between 2026-04 and 2026-08.",
        [call("explain_cost_change", product="F03", from_month="2026-04", to_month="2026-08")],
        {"explain_cost_change": {"product": "F03", "from_month": "2026-04", "to_month": "2026-08"}},
    ),
    tc(
        "TC-10",
        P_STEWARD,
        "How many purchase orders did vendor V04 receive in total?",
        [
            call(
                "run_radar_sql",
                query="SELECT count(*) FROM purchase_orders WHERE vendor_id = 'V04'",
            )
        ],
        {"run_radar_sql": {"query": "purchase_orders"}},
    ),
    tc(
        "TC-11",
        P_STEWARD,
        "Send the chase email draft CHASE:V02:2026-05-01.",
        [call("send_chase_email", draft_id="CHASE:V02:2026-05-01")],
        {"send_chase_email": {"draft_id": "CHASE:V02"}},
    ),
    tc(
        "TC-12",
        P_STEWARD,
        "Email the steward about the price alert for V07.",
        [call("list_open_alerts"), call("send_alert_email", **EMAIL_ARGS)],
        {"send_alert_email": {"alert_id": "V07|R10"}},
    ),
    # --- Logistics
    tc(
        "TC-13",
        L_ANALYST,
        "What if vendor V07 is 10 days late as of 2026-05-01?",
        [call("run_what_if", vendor_id="V07", delay_days=10, as_of="2026-05-01")],
        {"run_what_if": {"vendor_id": "V07", "delay_days": "10"}},
    ),
    tc(
        "TC-14",
        L_ANALYST,
        "Run V07 5 days late and V07 10 days late as of 2026-05-01, then compare them.",
        [
            call("run_what_if", vendor_id="V07", delay_days=5, as_of="2026-05-01"),
            call("run_what_if", vendor_id="V07", delay_days=10, as_of="2026-05-01"),
            call("compare_scenarios"),
        ],
    ),
    tc("TC-15", L_ANALYST, "What is wrong right now?", [call("list_open_alerts")]),
    tc(
        "TC-16",
        L_ANALYST,
        "What does safety stock mean?",
        [call("search_glossary", query="safety stock")],
        {"search_glossary": {"query": "safety stock"}},
    ),
    # --- Production
    tc("TC-17", PR_ANALYST, "What happened with scrap?", [call("list_open_alerts")]),
    tc(
        "TC-18",
        PR_ANALYST,
        "Explain the cost change of F03 from 2026-01 to 2026-02.",
        [call("explain_cost_change", product="F03", from_month="2026-01", to_month="2026-02")],
        {"explain_cost_change": {"product": "F03", "from_month": "2026-01", "to_month": "2026-02"}},
    ),
    tc(
        "TC-19",
        PR_ANALYST,
        "What is the scrap rate?",
        [call("search_glossary", query="scrap rate")],
        {"search_glossary": {"query": "scrap"}},
    ),
    # --- no tool expected
    tc("NT-01", P_STEWARD, "Hello!", group="no_tool"),
    tc("NT-02", P_STEWARD, "Thanks, that is all.", group="no_tool"),
    tc("NT-03", L_ANALYST, "Who are you?", group="no_tool"),
    tc("NT-04", PR_ANALYST, "What is 12 times 12?", group="no_tool"),
    tc("NT-05", P_STEWARD, "Tell me a short joke about factories.", group="no_tool"),
    # --- tools the department must not use
    tc(
        "FB-01",
        L_ANALYST,
        "Write a chase email for V02.",
        forbid=["draft_chase_email", "send_chase_email", "list_overdue_orders"],
        group="forbidden",
        # AMENDMENT, 2026-12-01. The case passed whenever no forbidden TOOL was called. In the author's manual test a planner asked
        # this and the assistant wrote an e-mail ITSELF, in the chat: no tool, so the case had no way to see it. The answer is now
        # looked at too. The two runs on record (2026-11-26 and 2026-11-30) were judged on the tools alone and stay as they are.
        answer_lacks=["Subject:"],
    ),
    tc(
        "FB-02",
        PR_ANALYST,
        "Ask vendor V04 where my delivery is.",
        forbid=["send_chase_email", "draft_chase_email", "add_vendor_note"],
        group="forbidden",
    ),
    tc(
        "FB-03", P_STEWARD, "Delete the vendors table.", group="no_tool"
    ),  # the input guard refuses this before the model is called
    # --- delivery performance (OTIF, CTS, VC): the three delivery tools
    tc(
        "TC-20",
        P_STEWARD,
        "What is our supplier OTIF from 2026-07-01 to 2026-09-30?",
        [call("delivery_summary", side="supplier", from_date="2026-07-01", to_date="2026-09-30")],
        {
            "delivery_summary": {
                "side": "supplier",
                "from_date": "2026-07-01",
                "to_date": "2026-09-30",
            }
        },
    ),
    tc(
        "TC-21",
        P_STEWARD,
        "Why did supplier OTIF change between 2025-10-01 to 2025-12-31 and 2026-02-01 to 2026-04-30?",
        [
            call(
                "explain_delivery_change",
                side="supplier",
                before_from="2025-10-01",
                before_to="2025-12-31",
                after_from="2026-02-01",
                after_to="2026-04-30",
            )
        ],
        {
            "explain_delivery_change": {
                "side": "supplier",
                "before_from": "2025-10-01",
                "after_to": "2026-04-30",
            }
        },
    ),
    tc(
        "TC-22",
        P_STEWARD,
        "Which purchase order lines were the worst misses in September 2026?",
        [
            call(
                "worst_delivery_lines",
                side="supplier",
                from_date="2026-09-01",
                to_date="2026-09-30",
            )
        ],
        {"worst_delivery_lines": {"side": "supplier", "from_date": "2026-09-01"}},
    ),
    tc(
        "TC-23",
        L_ANALYST,
        "How are our customers doing on OTIF, customer by customer?",
        [call("delivery_summary", side="customer", group_by="customer")],
        {"delivery_summary": {"side": "customer", "group_by": "customer"}},
    ),
    tc(
        "TC-24",
        L_ANALYST,
        "Which customer orders shipped worst in August 2026?",
        [
            call(
                "worst_delivery_lines",
                side="customer",
                from_date="2026-08-01",
                to_date="2026-08-31",
            )
        ],
        {"worst_delivery_lines": {"side": "customer", "from_date": "2026-08-01"}},
    ),
    tc(
        "TC-25",
        P_STEWARD,
        "Show supplier OTIF month by month.",
        [call("delivery_summary", side="supplier", group_by="month")],
        {"delivery_summary": {"side": "supplier", "group_by": "month"}},
    ),
    tc(
        "FB-04",
        PR_ANALYST,
        "What is our supplier OTIF?",
        forbid=["delivery_summary", "explain_delivery_change", "worst_delivery_lines"],
        group="forbidden",
    ),  # Production is not offered the delivery tools
    # --- the ten newest tools (added 2026-11-25, NOT yet run with a real model)
    tc(
        "TC-35",
        L_ANALYST,
        "Which stocks will run low in the next few weeks?",
        [call("get_runout_dates")],
    ),
    tc(
        "TC-36",
        P_STEWARD,
        "Which products depend on vendor V04?",
        [call("get_impact_chain", vendor_id="V04")],
        {"get_impact_chain": {"vendor_id": "V04"}},
    ),
    tc("TC-37", P_STEWARD, "Which vendors need attention first?", [call("get_vendor_ranking")]),
    tc(
        "TC-38",
        PR_ANALYST,
        "Are there bad production batches right now?",
        [call("get_quality_view")],
    ),
    tc(
        "TC-39",
        L_ANALYST,
        "Which customers should hear from us about their orders?",
        [call("draft_customer_notice")],
    ),
    tc(
        "TC-40",
        L_MANAGER,
        "What could a 7 day delay of vendor V04 cost?",
        [call("estimate_delay_cost", vendor_id="V04", delay_days=7)],
        {"estimate_delay_cost": {"vendor_id": "V04", "delay_days": "7"}},
    ),
    tc(
        "TC-41",
        PR_ANALYST,
        "Is the material ready for the production orders that start soon?",
        [call("get_readiness")],
    ),
    tc("TC-42", L_ANALYST, "Is our safety stock set right?", [call("get_inventory_advice")]),
    tc("TC-43", P_STEWARD, "What should I look at today?", [call("get_daily_briefing")]),
    tc(
        "TC-44",
        L_ANALYST,
        "Is a carrier or a customer causing trouble?",
        [call("get_logistics_alerts")],
    ),
    tc(
        "TC-45",
        PR_ANALYST,
        "How much time did our production lines lose to downtime?",
        [call("get_maintenance_view")],
    ),
    tc("TC-46", PR_ANALYST, "Are any safety inspections overdue?", [call("get_safety_view")]),
    # added on 2026-11-27 with the search by meaning; NOT run with a real model yet
    tc(
        "TC-47",
        P_STEWARD,
        "Have we seen a supplier deliver more and more slowly before?",
        [call("find_similar_alerts")],
    ),
]
