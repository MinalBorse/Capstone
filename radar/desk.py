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

from radar import config, db, detectors, privacy, purchasing, runout, store, whatif
from radar.context import RadarContext
from radar.departments import ROLES_THAT_CAN_REQUEST_EMAIL
from radar.guards import note_misuse

MAX_NOTE_CHARS = 300  # a note is a short fact, not an essay
MAX_NOTES_PER_VENDOR = 20  # memory must not grow without limit
MAX_SCENARIOS = 10  # the agent's state keeps the last 10 scenarios


@lru_cache  # the cleaned tables are built once per database file
def get_tables(db_path: str) -> dict:
    return detectors.prepare(db.load_tables(Path(db_path)))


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
        f"{len(late)} overdue purchase orders on {day:%Y-%m-%d} (more than {purchasing.OVERDUE_GRACE_DAYS} days past the promise, not yet received), by vendor:"
    ]
    for v in purchasing.overdue_by_vendor(late):
        lines.append(
            f"- {v['vendor_id']}: {v['orders']} orders, worst {v['max_days_late']} days late, materials {', '.join(v['materials'])}"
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
    return f"Chase email sent to {recipient} ({'recorded in the outbox' if mode == 'outbox' else 'sent by SMTP'})."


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
        update["scenarios"] = [*runtime.state.get("scenarios", []), record][-MAX_SCENARIOS:]
    return Command(update=update)


@tool
def get_runout_dates(runtime: ToolRuntime, as_of: str = "", limit: int = 5) -> str:
    """Which stocks are expected to fall below their safety level in the next 30 days, most urgent first, with the date. It looks at every
    material at every plant, so use it when the user asks what will run low, what to watch, or when something will run out. 'Likely' means the
    projected stock goes below its safety stock; 'possible' means it could if things go a bit worse. It is a projection, not a promise: say so.
    as_of is optional (YYYY-MM-DD, default today); limit is how many to list (1 to 20)."""
    return get_runout_dates_impl(runtime.context, as_of, limit)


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
]
