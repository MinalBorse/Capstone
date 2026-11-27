# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/departments.py - who may see what: departments, roles and table access.

THE COURSE IDEAS USED HERE
    Context, not state (Sprint 3, Part 2): the department and role of the user are
    IMMUTABLE for a whole run. They travel in the RadarContext, not in the messages,
    so the AI cannot change who it is talking to.
    Authorisation in code (Sprint 3, Part 2: "Example: Tool authorisation"): the rules
    below are checked by middleware and by the tools. The prompt only EXPLAINS them.

THREE DEPARTMENTS, FOUR ROLES
    analyst   reads alerts and asks questions in their own department
    manager   the same, plus the cost bridge
    steward   the department's data steward: may ask for alert emails (still needs approval)
    admin     sees all departments ("All")
"""

import re  # to find table names inside a query

# Every table in the e-bike database.
KNOWN_TABLES = {
    "plants",
    "vendors",
    "materials",
    "bom",
    "info_records",
    "material_plant",
    "material_changes",
    "customers",
    "purchase_orders",
    "inspection_lots",
    "production_orders",
    "consumption",
    "production_costs",
    "sales_orders",
    "deliveries",
    "stock_snapshot",
}

DEPARTMENTS = {
    "Purchasing": {
        "tables": {
            "vendors",
            "info_records",
            "purchase_orders",
            "materials",
            "material_plant",
            "material_changes",
            "inspection_lots",
            "plants",
            "bom",
        },
        "policy": "Price rises above 8 percent must be discussed with the vendor within 10 days [sample policy].",
    },
    "Production": {
        "tables": {
            "production_orders",
            "production_costs",
            "consumption",
            "materials",
            "bom",
            "inspection_lots",
            "plants",
            "material_plant",
        },
        "policy": "A scrap rate above 5 percent for a product needs a quality check of its key batch [sample policy].",
    },
    "Logistics": {
        "tables": {
            "stock_snapshot",
            "material_plant",
            "materials",
            "sales_orders",
            "deliveries",
            "customers",
            "plants",
        },
        "policy": "Stock below half of the safety stock is escalated the same day [sample policy].",
    },
}

ROLES = ("analyst", "manager", "steward", "admin")  # the four radar roles
ROLES_THAT_CAN_REQUEST_EMAIL = {"steward", "admin"}  # only these may ask for an alert email
ROLES_THAT_CAN_SEE_COSTS = {"manager", "steward", "admin"}  # the cost bridge is for these


def allowed_tables(department: str) -> set:
    """The tables a department may query. "All" (admins) may query every table."""
    if department == "All":
        return set(KNOWN_TABLES)  # everything
    return set(DEPARTMENTS[department]["tables"])


def tables_in_query(query: str) -> set:
    """Which known tables does a query mention? (Any word that is a table name counts.)"""
    words = set(re.findall(r"[a-z_]+", query.lower()))  # all lowercase words in the query
    return words & KNOWN_TABLES  # keep only the ones that are tables


def check_sql_access(query: str, department: str) -> str | None:
    """Return a reason if the query touches a table this department may not read, else None."""
    forbidden = tables_in_query(query) - allowed_tables(department)  # mentioned but not allowed
    if forbidden:
        return f"uses tables outside the {department} department: {', '.join(sorted(forbidden))}"
    return None  # fine


# ---------------------------------------------------------------------------
# WHICH TOOLS EACH DEPARTMENT GETS (Sprint 3, Part 2: wrap_model_call "request interception")
# The agent is only OFFERED the tools of its department (fewer tools = fewer wrong choices, and least privilege).
# The tool guard still refuses a call to any other tool, in case a model asks for one it was not offered.
# ---------------------------------------------------------------------------
BASE_TOOLS = {
    "list_open_alerts",
    "find_similar_alerts",
    "get_alert_details",
    "investigate_alert",
    "run_radar_sql",
    "search_glossary",
    "send_alert_email",
}
COST_TOOLS = {"explain_cost_change"}
PURCHASING_TOOLS = {
    "list_overdue_orders",
    "draft_chase_email",
    "send_chase_email",
    "get_vendor_scorecard",
    "add_vendor_note",
}
PLANNING_TOOLS = {"run_what_if", "compare_scenarios", "get_runout_dates"}
IMPACT_TOOLS = {
    "get_impact_chain"
}  # Purchasing sees the product level only, Logistics and admins the whole chain: checked inside the tool
VENDOR_RISK_TOOLS = {"get_vendor_ranking"}  # Purchasing and admins
QUALITY_TOOLS = {"get_quality_view"}  # Production, Purchasing and admins
NOTICE_TOOLS = {
    "draft_customer_notice"
}  # Logistics and admins: a DRAFT only, the app never sends it
DELIVERY_TOOLS = {
    "delivery_summary",
    "explain_delivery_change",
    "worst_delivery_lines",
}  # who may see which side is checked inside the tools
COST_OF_DELAY_TOOLS = {
    "estimate_delay_cost"
}  # Logistics managers, stewards and admins: the role is checked inside the tool
READINESS_TOOLS = {"get_readiness"}  # Production and admins
INVENTORY_TOOLS = {"get_inventory_advice"}  # Logistics and admins: it advises, a person decides
BRIEFING_TOOLS = {"get_daily_briefing"}  # every department: each sees only its own numbers
LOGISTICS_ALERT_TOOLS = {"get_logistics_alerts"}  # Logistics and admins
PLANT_DEMO_TOOLS = {
    "get_maintenance_view",
    "get_safety_view",
}  # Production and admins: DEMONSTRATION data, invented, not connected to production
TOOLS_BY_DEPARTMENT = {
    "Purchasing": (
        BASE_TOOLS
        | COST_TOOLS
        | PURCHASING_TOOLS
        | DELIVERY_TOOLS
        | IMPACT_TOOLS
        | VENDOR_RISK_TOOLS
        | QUALITY_TOOLS
        | BRIEFING_TOOLS
    ),
    "Production": (
        BASE_TOOLS
        | COST_TOOLS
        | QUALITY_TOOLS
        | READINESS_TOOLS
        | BRIEFING_TOOLS
        | PLANT_DEMO_TOOLS
    ),
    "Logistics": (
        BASE_TOOLS
        | PLANNING_TOOLS
        | DELIVERY_TOOLS
        | IMPACT_TOOLS
        | NOTICE_TOOLS
        | COST_OF_DELAY_TOOLS
        | INVENTORY_TOOLS
        | BRIEFING_TOOLS
        | LOGISTICS_ALERT_TOOLS
    ),
}
ALL_TOOLS = (
    BASE_TOOLS
    | COST_TOOLS
    | PURCHASING_TOOLS
    | PLANNING_TOOLS
    | DELIVERY_TOOLS
    | IMPACT_TOOLS
    | VENDOR_RISK_TOOLS
    | QUALITY_TOOLS
    | NOTICE_TOOLS
    | COST_OF_DELAY_TOOLS
    | READINESS_TOOLS
    | INVENTORY_TOOLS
    | BRIEFING_TOOLS
    | LOGISTICS_ALERT_TOOLS
    | PLANT_DEMO_TOOLS
)


def allowed_tools(department: str) -> set:
    """The tool names a department may use. Admins ("All") get everything."""
    return set(ALL_TOOLS) if department == "All" else set(TOOLS_BY_DEPARTMENT[department])
