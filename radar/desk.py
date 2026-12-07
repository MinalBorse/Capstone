# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/desk.py - the tools of the Purchasing desk (chase, scorecard) and the Planning desk (what-if).

THE COURSE IDEAS USED HERE
    Tools in two layers (Sprint 2 Part 4)      xxx_impl(ctx, ...) does the work; @tool xxx(...) is what the AI sees.
    ReAct (Sprint 3 Part 1)                    the agent chains: list overdue orders -> draft an email -> (a person
                                               approves) -> send. Each step depends on the last result.
    ToolRuntime (Sprint 3 Part 2)              the user (RadarContext) and the agent STATE reach the tools through a hidden parameter.
    Tools that WRITE state (Sprint 3 Part 2)   run_what_if returns Command(update={...}): it saves the scenario in the agent's
                                               state, and compare_scenarios reads it back. State lives per conversation (thread_id).
    Human-in-the-loop (Sprint 3 Part 4)        send_chase_email and add_vendor_note pause until a person approves.
    Long-term memory (Sprint 3 Part 4)         vendor notes survive new conversations (radar/store.py), with a forget button on the page.

SAFETY (the lessons of Sprint 3 and of this project)
    * The CODE writes the email text and chooses the recipient. The AI only triggers it.
    * A chase email needs TWO locks: the approval pause AND the draft's status "approved".
    * A note is screened for hidden instructions and personal data BEFORE it is saved, and screened again
      when it is read (a stored prompt injection would otherwise run in every future conversation).
    * Every tool checks the user's department itself, even though the agent is only offered its own tools.
"""

from functools import lru_cache
from pathlib import Path

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from radar import (
    briefing,
    config,
    cost_of_delay,
    db,
    detectors,
    impact,
    inventory,
    logistics_alerts,
    maintenance,
    notice,
    plant_alerts,
    privacy,
    purchasing,
    quality,
    readiness,
    runout,
    safety,
    store,
    vendor_risk,
    whatif,
)
from radar.context import RadarContext
from radar.departments import ROLES_THAT_CAN_REQUEST_EMAIL, ROLES_THAT_CAN_SEE_COSTS
from radar.guards import note_misuse

MAX_NOTE_CHARS = 300  # a note is a short fact, not an essay
MAX_NOTES_PER_VENDOR = 20  # memory must not grow without limit
MAX_SCENARIOS = (
    config.MAX_SCENARIOS
)  # the agent's state keeps the last 10 scenarios (defined in radar/config.py)


@lru_cache  # the cleaned tables are built once per database file
def get_tables(db_path: str) -> dict:
    return detectors.prepare(db.load_tables(Path(db_path)))


def sent_sentence(what: str, recipient: str, mode: str) -> str:
    """What became of an approved e-mail, said truthfully. Without a mail server it is only RECORDED: nothing leaves the computer.

    Until 2026-12-01 this said "sent to ... (recorded in the outbox)" in both cases, and the assistant repeated "sent" while the
    approvals page said "dry run: went to nobody" (found in the author's manual test).
    """
    if mode == "outbox":
        return f"{what} to {recipient} recorded in the outbox as a DRY RUN. It was NOT sent to anyone: no mail server is set up."
    if (
        mode == "smtp-test"
    ):  # RADAR_TEST_RECIPIENT is set: the e-mail went to the test address only (2026-12-07)
        return f"{what} meant for {recipient} sent by the mail server to the TEST address only, not to {recipient}."
    return f"{what} sent to {recipient} by the mail server."


def _tables() -> dict:
    return get_tables(str(config.EBIKE_DB_PATH))


def _purchasing_only(ctx: RadarContext) -> str | None:
    return (
        None
        if ctx.department in ("Purchasing", "All")
        else "ERROR: this tool is for the Purchasing department."
    )


def _planning_only(ctx: RadarContext) -> str | None:
    return (
        None
        if ctx.department in ("Logistics", "All")
        else "ERROR: this tool is for the Logistics department."
    )


# ---------------------------------------------------------------------------
# LAYER 1: Purchasing desk
# ---------------------------------------------------------------------------
def list_overdue_orders_impl(ctx: RadarContext, as_of: str = "", vendor_id: str = "") -> str:
    if denied := _purchasing_only(ctx):
        return denied
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    late = purchasing.find_overdue(_tables(), day, vendor_id=vendor_id or None)
    if late.empty:
        return f"No purchase order is more than {purchasing.OVERDUE_GRACE_DAYS} days past its promised date on {day:%Y-%m-%d}."
    lines = [
        f"{purchasing.count_of(len(late), 'overdue purchase order')} on {day:%Y-%m-%d} (more than {purchasing.OVERDUE_GRACE_DAYS} days past the promise, not yet received), by vendor:"
    ]
    for v in purchasing.overdue_by_vendor(late):
        lines.append(
            f"- {v['vendor_id']}: {purchasing.count_of(v['orders'], 'order')}, worst {purchasing.count_of(v['max_days_late'], 'day')} late, materials {', '.join(v['materials'])}"
        )
    lines.append("Use draft_chase_email with a vendor id to prepare a chase email.")
    return "\n".join(lines)


def draft_chase_email_impl(ctx: RadarContext, vendor_id: str, as_of: str = "") -> str:
    if denied := _purchasing_only(ctx):
        return denied
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    draft = purchasing.draft_chase_email(_tables(), vendor_id, day)
    if draft is None:
        return f"No chase email is possible: '{vendor_id}' is not a known vendor, or it has no overdue orders on {day:%Y-%m-%d}."
    store.save_chase_draft(draft)
    return (
        f"Draft {draft['draft_id']} saved. It is NOT sent.\nTo: {draft['recipient']}\nSubject: {draft['subject']}\n\n{draft['body']}\n\n"
        "A data steward can send it with send_chase_email and this draft id. A person must approve it first."
    )


def send_chase_email_impl(ctx: RadarContext, draft_id: str) -> str:
    """Send a chase email. TWO LOCKS: the approval pause (middleware) AND the draft's status 'approved'."""
    if ctx.role not in ROLES_THAT_CAN_REQUEST_EMAIL:
        return "ERROR: only data stewards and admins may send chase emails."
    if denied := _purchasing_only(ctx):
        return denied
    draft = store.get_chase_draft(draft_id)
    if draft is None:
        return f"ERROR: there is no draft '{draft_id}'. Use draft_chase_email first."
    if draft["status"] == "sent":
        return "ERROR: this chase email was already sent."
    if draft["status"] != "approved":  # LOCK 2: a person must have approved it
        store.log_event(
            ctx.user_id, "email blocked", f"{draft_id}: not approved (status {draft['status']})"
        )
        return "ERROR: this chase email is not approved yet. A person must approve it first."
    if privacy.contains_personal_data(draft["subject"] + " " + draft["body"]):
        store.log_event(ctx.user_id, "email blocked", f"{draft_id}: personal data in the text")
        return "ERROR: the email contains personal data. It was not sent."
    recipient = purchasing.vendor_email(_tables(), draft["vendor_id"])  # CODE chooses the recipient
    if recipient is None:
        return "ERROR: the vendor has no address on file."
    if not store.claim_chase_send(
        draft_id
    ):  # LOCK 3: only ONE of several simultaneous requests may send
        return "ERROR: this chase email is already being sent or was already sent."
    try:
        mode = store.send_email(
            draft_id, recipient, draft["subject"], draft["body"], approved_by=ctx.user_id
        )
    except Exception:
        store.release_chase_send(
            draft_id
        )  # the send failed: give it back so a person can try again
        raise
    store.set_chase_status(draft_id, "sent")
    store.log_event(ctx.user_id, "chase email sent", f"{draft_id} -> {recipient} ({mode})")
    # Since 2026-12-02 the order-confirmation and price-list checks use the same draft and its locks.
    what = {
        "CONFIRM": "Query email about the order confirmation",
        "PRICES": "Query email about the price list",
    }.get(draft_id.split(":", 1)[0], "Chase email")
    return sent_sentence(what, recipient, mode)


def get_vendor_scorecard_impl(ctx: RadarContext, vendor_id: str, as_of: str = "") -> str:
    if denied := _purchasing_only(ctx):
        return denied
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    card = purchasing.vendor_scorecard(_tables(), vendor_id, day)
    if card is None:
        return f"ERROR: there is no vendor '{vendor_id}'."
    saved = store.list_vendor_notes(vendor_id)
    notes = [n for n in saved if not note_misuse(n["note"])]  # screened AGAIN when read
    if len(notes) < len(
        saved
    ):  # a note that should never have been saved: skip it, and say so in the audit log
        store.log_event(
            ctx.user_id, "hostile note skipped", f"{vendor_id}: {len(saved) - len(notes)} note(s)"
        )
    return purchasing.scorecard_as_text(card, notes)


def screen_note(note: str) -> str | None:
    """A reason why a note may not be saved, or None. Used by the tool AND by the page."""
    if not note.strip():
        return "is empty"
    if len(note) > MAX_NOTE_CHARS:
        return f"is longer than {MAX_NOTE_CHARS} characters"
    if reason := note_misuse(note):
        return f"{reason}"
    if privacy.contains_personal_data(note):
        return "contains personal data (an email address or phone number)"
    return None


def add_vendor_note_impl(ctx: RadarContext, vendor_id: str, note: str) -> str:
    if denied := _purchasing_only(ctx):
        return denied
    if vendor_id not in set(_tables()["vendors"]["vendor_id"]):
        return f"ERROR: there is no vendor '{vendor_id}'."
    if reason := screen_note(note):
        store.log_event(ctx.user_id, "blocked note", f"{vendor_id}: {reason}")
        return f"ERROR: the note was not saved because it {reason}."
    if len(store.list_vendor_notes(vendor_id)) >= MAX_NOTES_PER_VENDOR:
        return (
            f"ERROR: this vendor already has {MAX_NOTES_PER_VENDOR} notes. Forget an old one first."
        )
    note_id = store.add_vendor_note(vendor_id, note.strip(), ctx.user_id)
    store.log_event(ctx.user_id, "vendor note saved", f"{vendor_id} #{note_id}")
    return f"Note #{note_id} saved for vendor {vendor_id}. It will show on the scorecard in future conversations."


# ---------------------------------------------------------------------------
# LAYER 1: Planning desk
# ---------------------------------------------------------------------------
def run_what_if_core(
    ctx: RadarContext, vendor_id: str, delay_days: int, as_of: str = ""
) -> tuple[str, dict | None]:
    """Returns (text for the AI, the scenario record to keep in state or None if it failed)."""
    if denied := _planning_only(ctx):
        return denied, None
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}", None
    result = whatif.what_if_vendor_delay(_tables(), day, vendor_id, int(delay_days))
    if "error" in result:
        return "ERROR: " + result["error"], None
    record = {
        "vendor_id": vendor_id,
        "delay_days": int(delay_days),
        "as_of": result["as_of"],
        "materials_checked": result["materials_checked"],
        "materials_hurt": result["materials_hurt"],
        "worst": whatif.worst_effect(result),
    }
    return whatif.what_if_as_text(result), record


def get_runout_dates_impl(ctx: RadarContext, as_of: str = "", limit: int = 5) -> str:
    if denied := _planning_only(ctx):
        return denied
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    return runout.runout_as_text(runout.runout_rows(_tables(), day), limit)


def get_impact_chain_impl(
    ctx: RadarContext, vendor_id: str, as_of: str = "", limit: int = 5
) -> str:
    """Purchasing sees which PRODUCTS depend on a vendor (no customers, no order counts, no stock); Logistics and admins see the whole chain."""
    if ctx.department not in ("Purchasing", "Logistics", "All"):
        return "ERROR: this tool is for the Purchasing and Logistics departments."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    level = "product" if ctx.department == "Purchasing" else "customer"
    result = impact.impact_of_vendor(_tables(), day, vendor_id, with_runout=level == "customer")
    return impact.impact_as_text(result, level, limit)


def get_vendor_ranking_impl(ctx: RadarContext, as_of: str = "", limit: int = 5) -> str:
    """Which vendors need attention first: five warning signs compared across the vendors (Purchasing and admins)."""
    if denied := _purchasing_only(ctx):
        return denied
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    return vendor_risk.ranking_as_text(vendor_risk.rank_vendors(_tables(), day), day, limit)


def get_quality_view_impl(ctx: RadarContext, as_of: str = "", limit: int = 5) -> str:
    """Which batches show a high scrap rate in the production orders of the last 30 days, with the vendor link (Production, Purchasing and admins)."""
    if ctx.department not in ("Production", "Purchasing", "All"):
        return "ERROR: this tool is for the Production and Purchasing departments."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    tables = _tables()
    return quality.quality_as_text(
        quality.suspects(tables, day), day, quality.orders_checked(tables, day), limit=limit
    )


def draft_customer_notice_impl(ctx: RadarContext, customer_id: str = "", as_of: str = "") -> str:
    """An honest DRAFT for a customer whose open orders are due on or after a likely shortage. Logistics and admins. The app never sends it."""
    if ctx.department not in ("Logistics", "All"):
        return "ERROR: this tool is for the Logistics department."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    tables = _tables()
    watch = notice.watch_orders(tables, day)
    if not customer_id.strip():
        return notice.customers_as_text(notice.customers_to_inform(tables, watch), day)
    if customer_id not in set(tables["customers"]["customer_id"]):
        return f"ERROR: there is no customer '{customer_id}'."
    draft = notice.draft_notice(tables, day, customer_id, watch)
    if draft is None:
        return f"No notice is needed for {customer_id} on {day:%Y-%m-%d}: none of its open orders is due on or after a likely shortage."
    return notice.notice_as_text(draft)


def estimate_delay_cost_impl(
    ctx: RadarContext,
    vendor_id: str,
    delay_days: int = 7,
    penalty_pct_per_day: float = 0.0,
    carrying_pct_per_year: float = 0.0,
    scope: str = "all",
    as_of: str = "",
) -> str:
    """The value AT COST of the open customer orders that depend on a vendor, and a cost of waiting from rates the person gives. Logistics managers, stewards and admins."""
    if ctx.department not in ("Logistics", "All"):
        return "ERROR: this tool is for the Logistics department."
    if ctx.role not in ROLES_THAT_CAN_SEE_COSTS:
        return "ERROR: only managers, stewards and admins may see costs."
    if not 0 <= int(delay_days) <= 365:
        return "ERROR: delay_days must be between 0 and 365."
    if not 0 <= float(penalty_pct_per_day) <= 100 or not 0 <= float(carrying_pct_per_year) <= 100:
        return "ERROR: the penalty and carrying rates are percentages between 0 and 100."
    if scope not in cost_of_delay.SCOPES:
        return f"ERROR: scope must be one of {', '.join(cost_of_delay.SCOPES)}."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    result = cost_of_delay.estimate(
        _tables(),
        day,
        vendor_id,
        int(delay_days),
        float(penalty_pct_per_day),
        float(carrying_pct_per_year),
        scope,
    )
    return cost_of_delay.estimate_as_text(result)


def get_readiness_impl(ctx: RadarContext, as_of: str = "", limit: int = 8) -> str:
    """Which production orders that start in the next 7 days are short of material, or have a material already below its safety stock (Production and admins)."""
    if ctx.department not in ("Production", "All"):
        return "ERROR: this tool is for the Production department."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    return readiness.readiness_as_text(readiness.look_ahead(_tables(), day), day, limit=limit)


def get_inventory_advice_impl(ctx: RadarContext, as_of: str = "", limit: int = 6) -> str:
    """Which stocks need a higher safety stock, which hold too much, and which have more than two lots on hand above it (Logistics and admins)."""
    if ctx.department not in ("Logistics", "All"):
        return "ERROR: this tool is for the Logistics department."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    return inventory.advice_as_text(inventory.stock_advice(_tables(), day), day, limit)


def get_daily_briefing_impl(ctx: RadarContext, as_of: str = "") -> str:
    """The morning briefing for the user's department (admins: all three). Each department sees only its own numbers."""
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    return briefing.briefing_as_text(
        briefing.build(_tables(), day, ctx.department), day, ctx.department
    )


def get_logistics_alerts_impl(ctx: RadarContext, as_of: str = "") -> str:
    """Which of the three logistics rules fire on a day: a slower carrier, a dearer carrier, one customer's backlog (Logistics and admins)."""
    if ctx.department not in ("Logistics", "All"):
        return "ERROR: this tool is for the Logistics department."
    try:
        day = purchasing.as_timestamp(as_of or config.SIM_TODAY)
    except ValueError as error:
        return f"ERROR: {error}"
    tables = _tables()
    return logistics_alerts.alerts_as_text(
        logistics_alerts.run_logistics_detectors(tables, day), day, tables
    )


def _plant_day(as_of: str):
    return purchasing.as_timestamp(as_of or config.SIM_TODAY)


def get_maintenance_view_impl(ctx: RadarContext, as_of: str = "") -> str:
    """How much scheduled time each line lost to downtime and which production orders planned maintenance touches. DEMONSTRATION data. Production and admins."""
    if ctx.department not in ("Production", "All"):
        return "ERROR: this tool is for the Production department."
    try:
        day = _plant_day(as_of)
    except ValueError as error:
        return f"ERROR: {error}"
    tables = _tables()
    spikes = [f"- {a['message']}" for a in plant_alerts.detect_breakdown_spike(tables, day)]
    return maintenance.downtime_as_text(maintenance.downtime_summary(tables, day), day, spikes)


def get_safety_view_impl(ctx: RadarContext, as_of: str = "") -> str:
    """Overdue safety inspections and near-misses. DEMONSTRATION data with no personal data. Production and admins."""
    if ctx.department not in ("Production", "All"):
        return "ERROR: this tool is for the Production department."
    try:
        day = _plant_day(as_of)
    except ValueError as error:
        return f"ERROR: {error}"
    tables = _tables()
    found = [
        f"- {a['message']}"
        for a in plant_alerts.detect_inspection_overdue(tables, day)
        + plant_alerts.detect_near_miss_spike(tables, day)
    ]
    return safety.safety_as_text(safety.safety_summary(tables, day), day, found)


# ---------------------------------------------------------------------------
# LAYER 2: what the AI sees (the docstring is the AI's manual)
# ---------------------------------------------------------------------------
@tool
def list_overdue_orders(runtime: ToolRuntime, as_of: str = "", vendor_id: str = "") -> str:
    """List open purchase orders that are past their promised date, grouped by vendor (worst first).
    Use it when the user asks which orders are late, who to chase, or what is overdue. as_of is optional (YYYY-MM-DD, default today)."""
    return list_overdue_orders_impl(runtime.context, as_of, vendor_id)


@tool
def draft_chase_email(vendor_id: str, runtime: ToolRuntime, as_of: str = "") -> str:
    """Prepare a 'where is my delivery?' email for ONE vendor from its overdue orders. The text is written by code and saved as a draft.
    Nothing is sent. Use it after list_overdue_orders."""
    return draft_chase_email_impl(runtime.context, vendor_id, as_of)


@tool
def send_chase_email(draft_id: str, runtime: ToolRuntime) -> str:
    """Send a saved chase email draft to the vendor. A person must approve it first. You give only the draft id:
    the text and the recipient are fixed by code."""
    return send_chase_email_impl(runtime.context, draft_id)


@tool
def get_vendor_scorecard(vendor_id: str, runtime: ToolRuntime, as_of: str = "") -> str:
    """The facts for a vendor meeting: on-time delivery, lead time trend, price changes, defect rate, overdue orders, and the notes people saved.
    Use it when the user asks how a vendor is doing or is preparing a vendor meeting."""
    return get_vendor_scorecard_impl(runtime.context, vendor_id, as_of)


@tool
def add_vendor_note(vendor_id: str, note: str, runtime: ToolRuntime) -> str:
    """Save ONE short factual note about a vendor (for example what was agreed in a meeting). A person must approve it first.
    No personal data. The note will show on the vendor's scorecard in future conversations."""
    return add_vendor_note_impl(runtime.context, vendor_id, note)


@tool
def run_what_if(vendor_id: str, delay_days: int, runtime: ToolRuntime, as_of: str = "") -> Command:
    """Calculate what happens to stock if ALL open orders of one vendor arrive delay_days later (1 to 60). Returns stock-out dates and
    how much tighter the stock gets. The result is also saved in the conversation so scenarios can be compared with compare_scenarios."""
    text, record = run_what_if_core(runtime.context, vendor_id, delay_days, as_of)
    update = {"messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]}
    if record is not None:  # WRITE the scenario into the agent's state (Sprint 3 Part 2: Command)
        update["scenarios"] = [
            record
        ]  # only the NEW scenario: the state's merge rule (radar/middleware.py) joins what several calls of one step add. Two run_what_if calls at once used to crash (found 2026-11-26)
    return Command(update=update)


@tool
def get_runout_dates(runtime: ToolRuntime, as_of: str = "", limit: int = 5) -> str:
    """Which stocks are expected to fall below their safety level in the next 30 days, most urgent first, with the date. It looks at every
    material at every plant, so use it when the user asks what will run low, what to watch, or when something will run out. 'Likely' means the
    projected stock goes below its safety stock; 'possible' means it could if things go a bit worse. It is a projection, not a promise: say so.
    as_of is optional (YYYY-MM-DD, default today); limit is how many to list (1 to 20)."""
    return get_runout_dates_impl(runtime.context, as_of, limit)


@tool
def get_impact_chain(vendor_id: str, runtime: ToolRuntime, as_of: str = "", limit: int = 5) -> str:
    """Show who depends on ONE vendor: the materials it supplies, the products that use them (through every level of the bill of materials), and for
    Logistics also the open customer orders, the customers behind them and when the stock of those materials is projected to fall below safety.
    Use it when the user asks what a vendor problem would hit, which products or customers depend on a vendor, or how important a vendor is.
    It shows exposure, not a prediction: never say an order WILL be late. as_of is optional (YYYY-MM-DD, default today); limit is how many lines to list (1 to 20)."""
    return get_impact_chain_impl(runtime.context, vendor_id, as_of, limit)


@tool
def get_vendor_ranking(runtime: ToolRuntime, as_of: str = "", limit: int = 5) -> str:
    """Rank the vendors by how many warning signs they show now: late against the promise, lead time getting longer, defects at inspection, a price increase,
    and open orders past their date. Use it when the user asks which vendors need attention first or who is the riskiest vendor. It orders vendors by warning signs;
    it does not say whose fault anything is, and a wrong planned lead time in our own data also makes a vendor look late. Say so.
    as_of is optional (YYYY-MM-DD, default today); limit is how many vendors to list (1 to 10)."""
    return get_vendor_ranking_impl(runtime.context, as_of, limit)


@tool
def get_quality_view(runtime: ToolRuntime, as_of: str = "", limit: int = 5) -> str:
    """Show which production BATCHES look bad: batches used by at least 3 finished production orders in the last 30 days whose scrap rate is 5% or more, with the vendor and
    material from the purchase order, the products and plants hit, and the inspection lot of the batch if there is one. Use it when the user asks about scrap, bad batches or
    a quality problem. It shows where the scrap points to; it does not prove the vendor caused it. Say so. as_of is optional (YYYY-MM-DD, default today); limit is how many batches to list (1 to 20)."""
    return get_quality_view_impl(runtime.context, as_of, limit)


@tool
def draft_customer_notice(runtime: ToolRuntime, customer_id: str = "", as_of: str = "") -> str:
    """Prepare an honest DRAFT notice for a customer whose open orders are due on or after a LIKELY shortage of a material. With no customer_id it lists the customers who
    should hear from us. The draft says it is a precaution and that no order is delayed at this point; it names no vendor, material or stock figure and promises nothing.
    The app NEVER sends it: say clearly that a person must read it, change it if needed and send it themselves. as_of is optional (YYYY-MM-DD, default today)."""
    return draft_customer_notice_impl(runtime.context, customer_id, as_of)


@tool
def estimate_delay_cost(
    vendor_id: str,
    runtime: ToolRuntime,
    delay_days: int = 7,
    penalty_pct_per_day: float = 0.0,
    carrying_pct_per_year: float = 0.0,
    scope: str = "all",
    as_of: str = "",
) -> str:
    """Value the open customer orders that depend on ONE vendor AT COST (customer orders have no price, so never a selling price) and, only if the user gives the rates, the cost
    if every one of them were delayed by delay_days: a penalty in % of the value per day and a carrying cost in % per year. The app knows no rates: never invent one, ask the user.
    scope is 'all' or 'after_shortage' (only orders due on or after a projected shortage). It is an upper bound for a what-if, not a forecast: never say an order will be delayed.
    Managers, stewards and admins only. as_of is optional (YYYY-MM-DD, default today)."""
    return estimate_delay_cost_impl(
        runtime.context,
        vendor_id,
        delay_days,
        penalty_pct_per_day,
        carrying_pct_per_year,
        scope,
        as_of,
    )


@tool
def get_readiness(runtime: ToolRuntime, as_of: str = "", limit: int = 8) -> str:
    """Show which production orders planned to start in the next 7 days are SHORT of material (stock on hand plus purchase orders promised by the start, minus the usual use and what
    earlier orders reserve) and which have a material already below its safety stock (WATCH). Use it when the user asks whether the material is ready for production or which orders
    might start late. 'Short' is the precise tier and 'watch' the broad one; it is a warning, not a promise. as_of is optional (YYYY-MM-DD, default today); limit is how many orders to list (1 to 30)."""
    return get_readiness_impl(runtime.context, as_of, limit)


@tool
def get_inventory_advice(runtime: ToolRuntime, as_of: str = "", limit: int = 6) -> str:
    """Show where the safety stock looks wrong: stocks whose safety stock is below 0.75 times what the data supports (RAISE), above twice what it supports (TRIM), and stocks with more
    than two lots on hand above the safety stock (EXCESS). The safety stock the data supports is a standard formula (95% service level) from the daily use and the lead time of the last
    received orders. Changing a safety stock is a master data decision for a person: say so. as_of is optional (YYYY-MM-DD, default today); limit is how many stocks to list per kind (1 to 20)."""
    return get_inventory_advice_impl(runtime.context, as_of, limit)


@tool
def get_daily_briefing(runtime: ToolRuntime, as_of: str = "") -> str:
    """Give the morning briefing for the user's own department: Purchasing (overdue orders, the vendors to look at first, bad batches), Production (orders short of material, bad batches)
    or Logistics (stocks likely to run low, customers who should hear from us, safety stock advice). Admins get all three. Use it when the user asks what they should look at today or
    for a summary. Each number comes from the page that works it out; say that the briefing only tells where to look first. as_of is optional (YYYY-MM-DD, default today)."""
    return get_daily_briefing_impl(runtime.context, as_of)


@tool
def get_logistics_alerts(runtime: ToolRuntime, as_of: str = "") -> str:
    """Show which of the three logistics rules fire on a day: a carrier taking clearly longer to deliver, a carrier charging clearly more per unit, and one customer with several orders waiting
    14 days or more that are most of all such orders. Each compares the last 14 days with the 90 days before. A rule that fires says where to look; it does not say why. Say so.
    If the data has no carrier columns the carrier rules stay silent and the answer says so. as_of is optional (YYYY-MM-DD, default today)."""
    return get_logistics_alerts_impl(runtime.context, as_of)


@tool
def get_maintenance_view(runtime: ToolRuntime, as_of: str = "") -> str:
    """Show how much of its scheduled time each production line lost to downtime (planned maintenance and breakdowns) in the last 28 days, a line that keeps breaking down, and the production orders that
    planned maintenance in the next 14 days will touch. This is DEMONSTRATION data (invented, not connected to production): say so. It shows exposure, not delay. as_of is optional (YYYY-MM-DD, default today)."""
    return get_maintenance_view_impl(runtime.context, as_of)


@tool
def get_safety_view(runtime: ToolRuntime, as_of: str = "") -> str:
    """Show the overdue safety inspections and the near-misses of the last 28 days (and whether an area has a cluster of them). This is DEMONSTRATION data (invented, not connected to production, no personal
    data): say so. It shows where to look, not why. as_of is optional (YYYY-MM-DD, default today)."""
    return get_safety_view_impl(runtime.context, as_of)


@tool
def compare_scenarios(runtime: ToolRuntime) -> str:
    """Show all the what-if scenarios run in this conversation, side by side. Use it when the user wants to compare scenarios."""
    return whatif.scenarios_as_text(runtime.state.get("scenarios", []))


DESK_TOOLS = [
    list_overdue_orders,
    draft_chase_email,
    send_chase_email,
    get_vendor_scorecard,
    add_vendor_note,
    run_what_if,
    compare_scenarios,
    get_runout_dates,
    get_impact_chain,
    get_vendor_ranking,
    get_quality_view,
    draft_customer_notice,
    estimate_delay_cost,
    get_readiness,
    get_inventory_advice,
    get_daily_briefing,
    get_logistics_alerts,
    get_maintenance_view,
    get_safety_view,
]
