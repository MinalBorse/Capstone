# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/delivery_tools.py - the three tools of the delivery performance feature.

    delivery_summary         OTIF, on time (CTS) and in full (VC) for a period, optionally grouped
    explain_delivery_change  WHY did OTIF change between two periods? The exact bridge, written by code
    worst_delivery_lines     the lines that missed worst, with their document numbers

THE COURSE IDEAS USED HERE
    Focused tools (Sprint 2, Part 4)        three tools, each with a docstring that says WHEN to use it
    The AI never calculates                 every number comes from radar/delivery.py; the AI only repeats the text
    Authorisation in code (Sprint 3, Part 2) supplier numbers: Purchasing, Logistics, admins; customer numbers:
                                            Logistics and admins. Production gets neither. The guard checks the same rule.
"""

import pandas as pd
from langchain.tools import ToolRuntime, tool

from radar import config, delivery, desk
from radar.context import RadarContext

SIDE_DEPARTMENTS = {
    delivery.SUPPLIER: {"Purchasing", "Logistics", "All"},
    delivery.CUSTOMER: {"Logistics", "All"},
}
GROUP_KEYS = {
    "": "entity",
    "vendor": "entity",
    "customer": "entity",
    "entity": "entity",
    "material": "item",
    "plant": "plant",
    "month": "month",
}
MAX_ROWS = 20  # a tool result is read by a person: it must stay short
DEFAULT_DAYS = 90


def _refuse(ctx: RadarContext, side: str) -> str | None:
    """The access rule. Returns an error text, or None when this department may see this side."""
    if side not in delivery.SIDES:
        return "ERROR: side must be 'supplier' (purchase orders) or 'customer' (sales orders)."
    if ctx.department not in SIDE_DEPARTMENTS[side]:
        who = (
            "Purchasing and Logistics departments"
            if side == delivery.SUPPLIER
            else "Logistics department"
        )
        return f"ERROR: {side} delivery numbers are for the {who}."
    return None


def _period(from_date: str, to_date: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    end = delivery.as_timestamp(to_date or config.SIM_TODAY)
    start = (
        delivery.as_timestamp(from_date) if from_date else end - pd.Timedelta(days=DEFAULT_DAYS - 1)
    )
    if end < start:
        raise ValueError("The end date is before the start date.")
    return start, end


def _known_on(period_end: pd.Timestamp) -> pd.Timestamp:
    """The day we look from: TODAY (or later, for a future period). The same rule as the page, so both show the same numbers.

    Looking from the END of an old period would hide receipts that were booked a few days later, and the tool
    would then print different numbers from the page for the same question.
    """
    return max(delivery.as_timestamp(config.SIM_TODAY), period_end)


def _names(lines: pd.DataFrame) -> dict:
    return dict(zip(lines["entity"], lines["entity_name"], strict=True))


def _lines(side: str, as_of) -> pd.DataFrame:
    return delivery.lines_for(desk._tables(), side, as_of, delivery.Definition())


def delivery_summary_impl(
    ctx: RadarContext, side: str, from_date: str = "", to_date: str = "", group_by: str = ""
) -> str:
    if denied := _refuse(ctx, side):
        return denied
    key = GROUP_KEYS.get(group_by.strip().lower())
    if key is None or (key == "plant" and side == delivery.CUSTOMER):
        return "ERROR: group_by can be empty, 'vendor', 'customer', 'material', 'plant' (suppliers only) or 'month'."
    try:
        start, end = _period(from_date, to_date)
        lines = delivery.in_period(_lines(side, _known_on(end)), start, end)
    except ValueError as error:
        return f"ERROR: {error}"
    definition = delivery.Definition()
    head = f"{side.capitalize()} delivery performance, {start:%Y-%m-%d} to {end:%Y-%m-%d} (as known on {_known_on(end):%Y-%m-%d}). Definition: {definition.describe(side)}."
    if lines.empty:
        return f"{head}\nNo lines in this period."
    k = delivery.kpis(lines)
    text = [
        head,
        f"Lines: {k['lines']}. OTIF {k['otif']:.1%}. On time (CTS) {k['cts']:.1%}. In full (VC) {k['vc']:.1%}.",
        f"Late lines: {k['late_lines']}"
        + (f", {k['avg_days_late']:.1f} days late on average." if k["late_lines"] else "."),
    ]
    names = _names(lines)
    if key == "month":
        for row in delivery.monthly(lines).itertuples():
            text.append(
                f"- {row.month}: OTIF {row.otif:.0%}, on time {row.cts:.0%}, in full {row.vc:.0%}, {row.lines} lines."
            )
    else:
        table = delivery.by_entity(lines, key).head(5 if group_by == "" else MAX_ROWS)
        text.append(
            "Worst first:" if group_by == "" else f"By {group_by or 'entity'}, worst first:"
        )
        for row in table.itertuples():
            who = getattr(row, key)
            label = f"{who} {names[who]}" if key == "entity" and who in names else who
            text.append(
                f"- {label}: OTIF {row.otif:.0%} (on time {row.cts:.0%}, in full {row.vc:.0%}), {row.lines} lines"
                + (", too few lines to trust" if row.small else "")
                + "."
            )
    if side == delivery.SUPPLIER:
        text += [f"Fairness: {note}" for note in delivery.promise_gap(lines, definition)]
    return "\n".join(text)


def explain_delivery_change_impl(
    ctx: RadarContext,
    side: str,
    before_from: str = "",
    before_to: str = "",
    after_from: str = "",
    after_to: str = "",
) -> str:
    if denied := _refuse(ctx, side):
        return denied
    try:
        if after_to or after_from or before_from or before_to:
            if not (before_from and before_to and after_from and after_to):
                return "ERROR: give all four dates (before_from, before_to, after_from, after_to) or none of them (then the last 90 days are compared with the 90 days before)."
            before, after = (
                (delivery.as_timestamp(before_from), delivery.as_timestamp(before_to)),
                (delivery.as_timestamp(after_from), delivery.as_timestamp(after_to)),
            )
        else:
            before, after = delivery.default_periods(config.SIM_TODAY, DEFAULT_DAYS)
        if before[1] >= after[0]:
            return "ERROR: the 'before' period must end before the 'after' period starts."
        lines = _lines(side, _known_on(after[1]))
        result = delivery.bridge(lines, before, after)
    except ValueError as error:
        return f"ERROR: {error}"
    text = [
        f"Definition: {delivery.Definition().describe(side)}. Numbers as known on {_known_on(after[1]):%Y-%m-%d}.",
        result.as_text(_names(lines)),
    ]
    if side == delivery.SUPPLIER:
        text += [
            f"Fairness: {note}"
            for note in delivery.promise_gap(
                delivery.in_period(lines, *after), delivery.Definition()
            )
        ]
    return "\n".join(text)


def worst_delivery_lines_impl(
    ctx: RadarContext, side: str, from_date: str = "", to_date: str = "", limit: int = 10
) -> str:
    if denied := _refuse(ctx, side):
        return denied
    try:
        start, end = _period(from_date, to_date)
        lines = delivery.in_period(_lines(side, _known_on(end)), start, end)
    except ValueError as error:
        return f"ERROR: {error}"
    limit = max(1, min(int(limit), MAX_ROWS))
    worst = delivery.worst_lines(lines, limit)
    if worst.empty:
        return f"No missed lines between {start:%Y-%m-%d} and {end:%Y-%m-%d}."
    kind, verb = ("PO", "received") if side == delivery.SUPPLIER else ("SO", "shipped")
    text = [
        f"The {len(worst)} worst missed {side} lines between {start:%Y-%m-%d} and {end:%Y-%m-%d} ({int((~lines['otif']).sum())} lines missed in total):"
    ]
    for r in worst.itertuples():
        when = (
            "not shipped yet"
            if pd.isna(r.actual_date)
            else f"{verb} {r.actual_date:%Y-%m-%d} ({r.days_late:+d} days)"
        )
        text.append(
            f"- {kind} {r.document} | {r.entity} {r.entity_name} | {r.item} | due {r.promised_date:%Y-%m-%d}, {when}, {r.fill:.0%} of the ordered quantity | {r.reason}"
        )
    return "\n".join(text)


# ---------------------------------------------------------------------------
# What the AI sees (the docstring is the AI's manual)
# ---------------------------------------------------------------------------
@tool
def delivery_summary(
    side: str, runtime: ToolRuntime, from_date: str = "", to_date: str = "", group_by: str = ""
) -> str:
    """OTIF (on time in full), schedule compliance (CTS, on time) and volume compliance (VC, in full) for a period.
    side is 'supplier' (purchase orders, vendors) or 'customer' (sales orders, customers). Dates are YYYY-MM-DD (default: the last 90 days).
    group_by is empty (the five worst), 'vendor', 'customer', 'material', 'plant' (suppliers) or 'month'. Always quote the definition line."""
    return delivery_summary_impl(runtime.context, side, from_date, to_date, group_by)


@tool
def explain_delivery_change(
    side: str,
    runtime: ToolRuntime,
    before_from: str = "",
    before_to: str = "",
    after_from: str = "",
    after_to: str = "",
) -> str:
    """Explain WHY OTIF changed between two periods: the exact points per vendor or customer, split into its own performance and its share of the lines.
    Use it for 'why did OTIF fall or rise'. side is 'supplier' or 'customer'. Give all four dates or none (none = the last 90 days against the 90 days before)."""
    return explain_delivery_change_impl(
        runtime.context, side, before_from, before_to, after_from, after_to
    )


@tool
def worst_delivery_lines(
    side: str, runtime: ToolRuntime, from_date: str = "", to_date: str = "", limit: int = 10
) -> str:
    """List the single purchase order lines (side 'supplier') or customer orders (side 'customer') that missed worst, with document numbers.
    Use it when someone asks which orders were late or short. Dates are YYYY-MM-DD (default: the last 90 days). limit is at most 20."""
    return worst_delivery_lines_impl(runtime.context, side, from_date, to_date, limit)


DELIVERY_TOOLS = [delivery_summary, explain_delivery_change, worst_delivery_lines]
