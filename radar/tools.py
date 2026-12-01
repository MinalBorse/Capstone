# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/tools.py - the seven tools of the Risk Radar agent.

THE COURSE IDEAS USED HERE
    Function calling   (Sprint 2 Part 4, Sprint 3 Part 1): the agent can only touch data through tools.
    Focused tools      (Sprint 2 Part 4: "keep tools focused"): one job each, clear docstring.
    ToolRuntime        (Sprint 3 Part 2): every tool receives the user (RadarContext) through a
                       HIDDEN parameter. The AI cannot see it and cannot change it.
    Errors as text     (Sprint 3 Part 1: observation): a blocked or failed call returns a message the
                       agent can read and react to. Tools never raise.

TWO LAYERS PER TOOL (the same pattern as the Sprint 3 tools)
    Layer 1: xxx_impl(ctx, ...)  plain Python: does the work, easy to test with no AI
    Layer 2: @tool xxx(...)      a thin wrapper: what the AI sees (its docstring is the AI's manual)

THE SEVEN TOOLS
    list_open_alerts      what is wrong right now (own department)
    get_alert_details     the numbers behind one alert
    investigate_alert     run the 3-specialist graph: the likely cause
    run_radar_sql         a read-only question about the data (masked, department-limited)
    search_glossary       business definitions (agentic RAG, department-limited)
    explain_cost_change   the cost bridge between two months
    send_alert_email      PREPARE an email. Needs a person's approval (see middleware + service)
"""

import re  # to check formats
from functools import lru_cache  # remember expensive results

import duckdb  # for the database error type
from langchain.tools import ToolRuntime, tool  # the tool decorator and the hidden runtime

from app.database import rows_to_text  # the shared text-table format
from app.security import find_unsafe_sql  # hidden writes, extra statements, file reading
from radar import config, cost_bridge, db, delivery_tools, desk, glossary, privacy, store
from radar import investigation_graph as graph_module
from radar.context import RadarContext
from radar.departments import (
    ROLES_THAT_CAN_REQUEST_EMAIL,
    ROLES_THAT_CAN_SEE_COSTS,
    check_sql_access,
)


@lru_cache  # the tables and the graph are built once per database file
def _investigator(db_path: str):
    """The cleaned tables (shared with the desk tools) and the investigation graph."""
    tables = desk.get_tables(db_path)
    return tables, graph_module.build_investigation_graph(tables)


def _visible(ctx: RadarContext, alert: dict) -> bool:
    """May this user see this alert? Their own department only (admins: all)."""
    return ctx.department == "All" or alert["department"] == ctx.department


def _load_alert(ctx: RadarContext, alert_id: str):
    """Return (alert, error). Exactly one of them is None."""
    alert = store.get_alert(alert_id)  # look it up
    if alert is None:
        return (
            None,
            f"ERROR: there is no alert with id '{alert_id}'. Use list_open_alerts to see the ids.",
        )
    if not _visible(ctx, alert):
        store.log_event(ctx.user_id, "blocked alert access", alert_id)  # audit trail
        return None, "ERROR: this alert belongs to another department. You may only see your own."
    return alert, None


# ---------------------------------------------------------------------------
# LAYER 1: the cooks
# ---------------------------------------------------------------------------
def list_open_alerts_impl(ctx: RadarContext) -> str:
    alerts = [
        a for a in store.list_alerts(ctx.department) if a["status"] in ("new", "approved")
    ]  # still open
    if not alerts:
        return "No open alerts for your department."
    lines = [
        f"{a['alert_id']} | {a['severity']} | {a['department']} | {a['message']}"
        for a in alerts[:20]
    ]
    if len(alerts) > 20:
        lines.append(f"(showing 20 of {len(alerts)})")
    return "\n".join(lines)


def get_alert_details_impl(ctx: RadarContext, alert_id: str) -> str:
    alert, error = _load_alert(ctx, alert_id)
    if error:
        return error
    evidence = "\n".join(f"  {k}: {v}" for k, v in alert["evidence"].items())  # one line per number
    return (
        f"Alert {alert['alert_id']} ({alert['severity']}, {alert['department']}, status {alert['status']})\n"
        f"{alert['message']}\nFirst detected: {alert['first_detected']}\nEvidence:\n{evidence}"
    )


# THE CAUSE FINDER READS THE FACTORY'S OWN DATA. An alert that a loaded file raised was worked out from the rows of that file, and
# those rows are not kept. Until 2026-12-01 the cause finder ran for such an alert all the same, on the factory's data for the same
# vendor and material, and gave a cause that had nothing to do with the file (found when one answer said 14% and 15% for one alert).
NO_CAUSE_FOR_A_LOADED_FILE = (
    "No cause can be worked out for this alert. It comes from a loaded file, and the cause finder reads the factory's own data: "
    "the rows of a loaded file are not kept. The numbers behind the alert are in its details."
)


def from_a_loaded_file(alert: dict) -> bool:
    return str(alert.get("alert_id", "")).startswith("UPLOAD-")


def investigate_alert_impl(ctx: RadarContext, alert_id: str) -> str:
    alert, error = _load_alert(ctx, alert_id)
    if error:
        return error
    if from_a_loaded_file(alert):
        return NO_CAUSE_FOR_A_LOADED_FILE
    _, graph = _investigator(str(config.EBIKE_DB_PATH))  # the cached graph
    run = graph_module.investigate(
        graph, alert
    )  # three specialists in parallel, then the supervisor
    lines = [run["summary"], "All findings, most likely first:"]
    for f in run["ranking"][:4]:  # the top four
        lines.append(f"  {f['cause']} (confidence {f['confidence']:.2f}) - {f['detail']}")
    if not run["ranking"]:
        lines.append("  (no specialist found anything)")
    return "\n".join(lines)


def run_radar_sql_impl(ctx: RadarContext, query: str) -> str:
    cleaned = query.strip().rstrip(";")  # remove spaces and a final semicolon
    if not cleaned.lower().startswith(("select", "with")):  # only reading
        return "ERROR: only read-only SELECT queries are allowed."
    reason = find_unsafe_sql(cleaned)  # hidden writes, extra statements, file reading
    if reason:
        return f"ERROR: this query was blocked because it {reason}."
    reason = check_sql_access(cleaned, ctx.department)  # department table allow-list
    if reason:
        store.log_event(ctx.user_id, "blocked SQL", f"{reason}: {cleaned}")  # audit trail
        return f"ERROR: this query was blocked because it {reason}."
    try:
        headers, rows = db.run_query(cleaned, config.EBIKE_DB_PATH)  # run it, read-only
    except duckdb.Error as error:  # a typo, an unknown column ...
        return f"ERROR: {error}. Check table and column names."
    if not rows:
        return "Query returned no rows. Check your filters (dates, spelling of names)."
    shown = rows[: config.MAX_SQL_ROWS]
    masked, columns = privacy.mask_rows(headers, shown)  # hide personal values
    text = rows_to_text(headers, masked)
    if columns:
        text += f"\n(personal data was masked in: {', '.join(columns)})"
    if len(rows) > config.MAX_SQL_ROWS:
        text += (
            f"\n(showing first {config.MAX_SQL_ROWS} rows; aggregate with GROUP BY or add LIMIT)"
        )
    return text


def search_glossary_impl(ctx: RadarContext, query: str) -> str:
    hits = glossary.search(query, ctx.department)  # only entries this department may read
    if not hits:
        return "No glossary entry found. Try other words (the search matches exact words)."
    return "\n\n".join(f"## {entry.title}\n{entry.text}" for entry, _ in hits)


def find_similar_alerts_impl(ctx: RadarContext, question: str) -> str:
    from radar import case_memory

    if not case_memory.available():
        return "The search by meaning is not installed on this computer (an admin has to add it). Use list_open_alerts instead."
    try:
        everything = store.list_alerts()
        if case_memory.count() != len(everything):  # new alerts since the last search: put them in
            case_memory.rebuild(everything)
        return case_memory.as_text(case_memory.search(question, ctx.department), question)
    except Exception as error:  # noqa: BLE001  the search needs a model on this computer: if it cannot load, say so and name the tool that works
        return f"ERROR: the search by meaning could not run ({type(error).__name__}). Use list_open_alerts instead."


def explain_cost_change_impl(
    ctx: RadarContext, product: str, from_month: str, to_month: str
) -> str:
    if ctx.role not in ROLES_THAT_CAN_SEE_COSTS:
        return "ERROR: cost analysis is for managers, stewards and admins."
    if ctx.department not in ("Production", "Purchasing", "All"):
        return "ERROR: cost analysis is available to Production and Purchasing only."
    if not re.fullmatch(r"F\d{2}", product) or not all(
        re.fullmatch(r"\d{4}-\d{2}", m) for m in (from_month, to_month)
    ):
        return "ERROR: use a product id like F03 and months like 2026-04."
    tables, _ = _investigator(str(config.EBIKE_DB_PATH))
    return cost_bridge.bridge_as_text(
        cost_bridge.cost_bridge(tables, product, from_month, to_month)
    )


def send_alert_email_impl(ctx: RadarContext, alert_id: str, subject: str, body: str) -> str:
    """Send the email for one alert. TWO LOCKS: the human approval (middleware) AND status 'approved'."""
    if ctx.role not in ROLES_THAT_CAN_REQUEST_EMAIL:
        return "ERROR: only data stewards and admins may send alert emails."
    alert, error = _load_alert(ctx, alert_id)
    if error:
        return error
    if alert["status"] == "sent":
        return "ERROR: an email for this alert was already sent."
    if alert["status"] != "approved":  # LOCK 2: a person must have approved it in the app
        store.log_event(
            ctx.user_id, "email blocked", f"{alert_id}: not approved (status {alert['status']})"
        )
        return "ERROR: this email is not approved yet. A person must approve it first."
    if len(subject) > 120 or len(body) > 1500:
        return "ERROR: subject (max 120 characters) or body (max 1500) is too long."
    if privacy.contains_personal_data(subject + " " + body):
        store.log_event(ctx.user_id, "email blocked", f"{alert_id}: personal data in the text")
        return (
            "ERROR: the email contains personal data (an email address or phone number). Remove it."
        )
    recipient = config.DEPARTMENT_EMAILS[
        alert["department"]
    ]  # CODE chooses the recipient, never the AI
    if not store.claim_alert_send(
        alert_id
    ):  # LOCK 3: only ONE of several simultaneous requests may send
        return "ERROR: an email for this alert is already being sent or was already sent."
    try:
        mode = store.send_email(alert_id, recipient, subject, body, approved_by=ctx.user_id)
    except Exception:
        store.release_alert_send(
            alert_id
        )  # the send failed: give it back so a person can try again
        raise
    store.log_event(ctx.user_id, "email sent", f"{alert_id} -> {recipient} ({mode})")
    return desk.sent_sentence("Email", recipient, mode)


# ---------------------------------------------------------------------------
# LAYER 2: what the AI sees. The docstring is the AI's manual: it says WHEN to use the tool.
# runtime: ToolRuntime is hidden from the AI; it carries the signed-in user.
# ---------------------------------------------------------------------------
@tool
def list_open_alerts(runtime: ToolRuntime) -> str:
    """List the open risk alerts of the user's department (id, severity, one-line message).
    Use this first when the user asks what is wrong, what to look at, or for a status."""
    return list_open_alerts_impl(runtime.context)


@tool
def get_alert_details(alert_id: str, runtime: ToolRuntime) -> str:
    """Show the full numbers behind ONE alert. Use it after list_open_alerts, with an exact alert id."""
    return get_alert_details_impl(runtime.context, alert_id)


@tool
def investigate_alert(alert_id: str, runtime: ToolRuntime) -> str:
    """Find the likely CAUSE of one alert. Three specialists (supplier, production, stock) check it in
    parallel and a supervisor ranks the causes. Use this whenever the user asks WHY an alert happened."""
    return investigate_alert_impl(runtime.context, alert_id)


@tool
def run_radar_sql(query: str, runtime: ToolRuntime) -> str:
    """Run ONE read-only SELECT query on the factory database and return a small text table.
    Use it only for questions the other tools cannot answer. Only the user's department tables are allowed;
    personal data is masked. Call it with a new query; do not repeat the same query."""
    return run_radar_sql_impl(runtime.context, query)


@tool
def find_similar_alerts(question: str, runtime: ToolRuntime) -> str:
    """Find PAST alerts that mean the same as a description in plain words, for example 'a supplier keeps delivering later'.
    Use it for 'have we seen this before?' or when the person describes a problem without naming an alert.
    It searches by meaning (embeddings), only among this department's alerts. For the alerts that are open today use list_open_alerts."""
    return find_similar_alerts_impl(runtime.context, question)


@tool
def search_glossary(query: str, runtime: ToolRuntime) -> str:
    """Look up business definitions and rules (lead time, scrap rate, safety stock, alert thresholds ...).
    Use it when unsure what a term means. If nothing is found, search again with other words."""
    return search_glossary_impl(runtime.context, query)


@tool
def explain_cost_change(product: str, from_month: str, to_month: str, runtime: ToolRuntime) -> str:
    """Explain why the cost of one good unit of a product changed between two months, split into price,
    scrap and efficiency effects. product like 'F03', months like '2026-04'. Compare months far enough
    apart: a price rise reaches costs weeks later. For managers, stewards and admins."""
    return explain_cost_change_impl(runtime.context, product, from_month, to_month)


@tool
def send_alert_email(alert_id: str, subject: str, body: str, runtime: ToolRuntime) -> str:
    """PREPARE an email about one alert to the department's data steward. A person must approve it before it
    is sent. You write only the subject and body (plain facts, no personal data); the recipient is fixed."""
    return send_alert_email_impl(runtime.context, alert_id, subject, body)


RADAR_TOOLS = [
    list_open_alerts,
    get_alert_details,
    investigate_alert,
    run_radar_sql,
    search_glossary,
    find_similar_alerts,
    explain_cost_change,
    send_alert_email,
    *desk.DESK_TOOLS,
    *delivery_tools.DELIVERY_TOOLS,
]  # agent.py passes this list
