# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/delivery.py - CTS, VC and OTIF: ONE calculation for suppliers (purchase orders) and customers (sales orders).

PLAIN CODE, NO AI (Sprint 3, Part 1: a fixed procedure is a PIPELINE, not an agent). The agent only asks for these numbers
through tools, and the page draws them. Because the numbers come from code, a person can recompute them by hand.

THE THREE MEASURES (per line: a purchase order line or a customer order)
    CTS  compliance to schedule  = on time   the date is inside the delivery window
    VC   volume compliance       = in full   the quantity is inside the quantity tolerance
    OTIF on time AND in full on the SAME line

THE DELIVERY WINDOW (changeable, shown on every page)
    Suppliers : from `early_days` before to `late_days` after the promised date. Too early is a miss too (storage).
    Customers : up to `late_days` after the requested date. Shipping EARLY is never a miss for a customer.
    In full   : quantity between `qty_low` and `qty_high` of the ordered quantity.

NO PEEKING (the same rule as the detectors)
    A purchase order line counts only once it was BOOKED (gr_posting_date on or before the day we look from).
    A customer order counts only once it is DUE; a shipment after that day is not known yet, so the order is "not shipped".

THE BRIDGE
    Every entity is also marked "signal" or "within noise": a change smaller than two standard errors of a simple
    proportion test could be chance. A vendor with 15 lines can swing 40 points by luck.
    A change in OTIF between two periods, split EXACTLY into points per vendor (or customer). For every entity:
        performance = its share of the lines AFTER  x  (its OTIF after - its OTIF before)     it got better or worse
        mix         = (its share after - its share before)  x  (its OTIF before - the average before)
                                                              it delivered more or fewer lines than before
    The parts of all entities add up to the total change. The tests check that, for any data.
"""

from dataclasses import dataclass

import pandas as pd

SUPPLIER = "supplier"  # purchase orders: the vendors
CUSTOMER = "customer"  # sales orders: the customers
SIDES = (SUPPLIER, CUSTOMER)
SMALL_SAMPLE = 10  # fewer lines than this: show the number, but do not trust the percentage
NOISE_Z = (
    2.0  # a change smaller than this many standard errors could be chance (about 1 time in 20)
)


@dataclass(frozen=True)
class Definition:
    """What counts as on time and in full. The defaults are a proposal; the page lets the user change them."""

    early_days: int = 3  # suppliers: this many days BEFORE the promised date is still on time
    late_days: int = 1  # this many days AFTER the promised or requested date is still on time
    qty_low: float = 0.98  # in full: at least this share of the ordered quantity
    qty_high: float = 1.10  # and at most this share
    target: float = 0.95  # the OTIF target

    def __post_init__(self):
        if self.early_days < 0 or self.late_days < 0:
            raise ValueError("The delivery window days cannot be negative.")
        if not 0 < self.qty_low <= 1 <= self.qty_high:
            raise ValueError("The quantity tolerance needs 0 < low <= 100% <= high.")
        if not 0 < self.target <= 1:
            raise ValueError("The target must be between 0 and 100%.")

    def describe(self, side: str) -> str:
        """One plain sentence with the definition, quoted by the page and by the tools."""
        qty = f"in full = {self.qty_low:.0%} to {self.qty_high:.0%} of the ordered quantity"
        late = f"{self.late_days} day{'' if self.late_days == 1 else 's'}"
        if side == SUPPLIER:
            window = f"on time = received from {self.early_days} day{'' if self.early_days == 1 else 's'} before to {late} after the promised date"
        else:
            window = (
                f"on time = shipped by {late} after the requested date (shipping early is fine)"
            )
        return f"{window}; {qty}; target {self.target:.0%}"


# The proposed definition, as ONE shared object. It cannot be changed (the class is frozen), so sharing it is safe;
# a call inside a function's default arguments is what the code check objects to.
STANDARD = Definition()


def as_timestamp(value) -> pd.Timestamp:
    """Turn 'YYYY-MM-DD' (or a date) into a Timestamp, with a clear message when it is not a date."""
    try:
        stamp = pd.Timestamp(value)
    except (ValueError, TypeError) as error:
        raise ValueError(f"'{value}' is not a date. Use the form YYYY-MM-DD.") from error
    if pd.isna(stamp):
        raise ValueError(f"'{value}' is not a date. Use the form YYYY-MM-DD.")
    return stamp.normalize()


def _reason(
    time_state: pd.Series, qty_state: pd.Series, not_shipped: pd.Series
) -> tuple[pd.Series, pd.Series]:
    """A plain label for why a line missed, and a short group of it for charts."""
    label = pd.Series("On time and in full", index=time_state.index)
    group = pd.Series("On time and in full", index=time_state.index)
    late, early = time_state == "late", time_state == "early"
    short, over = qty_state == "short", qty_state == "over"
    label[late] = "Late"
    label[early] = "Too early"
    label[short] = "Short"
    label[over] = "Over-delivered"
    label[late & short] = "Late and short"
    label[late & over] = "Late and over-delivered"
    label[early & short] = "Too early and short"
    label[early & over] = "Too early and over-delivered"
    group[late] = "Late"
    group[early | over] = "Other"
    group[short] = "Short"
    group[late & short] = "Late and short"
    label[not_shipped] = "Not shipped"
    group[not_shipped] = "Not shipped"
    return label, group


def _finish(
    frame: pd.DataFrame, definition: Definition, side: str, not_shipped: pd.Series
) -> pd.DataFrame:
    """Add on_time, in_full, otif and the reason to a frame that already has days_late, fill and qty columns."""
    days = frame["days_late"]
    too_early = (
        (days < -definition.early_days) if side == SUPPLIER else pd.Series(False, index=frame.index)
    )
    too_late = days > definition.late_days
    frame["on_time"] = ~(too_early | too_late) & ~not_shipped
    short = frame["fill"] < definition.qty_low
    over = frame["fill"] > definition.qty_high
    frame["in_full"] = ~(short | over) & ~not_shipped
    frame["otif"] = frame["on_time"] & frame["in_full"]
    time_state = pd.Series("ok", index=frame.index)
    time_state[too_late] = "late"
    time_state[too_early] = "early"
    qty_state = pd.Series("ok", index=frame.index)
    qty_state[short] = "short"
    qty_state[over] = "over"
    frame["reason"], frame["reason_group"] = _reason(time_state, qty_state, not_shipped)
    frame["month"] = frame["period_date"].dt.strftime("%Y-%m")
    return frame


def supplier_lines(tables: dict, as_of, definition: Definition = STANDARD) -> pd.DataFrame:
    """Every purchase order line that was booked by `as_of`, with on_time, in_full and otif."""
    day = as_timestamp(as_of)
    po = tables["purchase_orders"]
    known = po[
        po["gr_posting_date"].notna() & (po["gr_posting_date"] <= day)
    ].copy()  # booked: no peeking
    known["receipt_date"] = pd.to_datetime(known["goods_receipt_date"])
    names = (
        tables["vendors"].set_index("vendor_id")["vendor_name"].to_dict()
        if "vendor_name" in tables["vendors"]
        else {}
    )
    frame = pd.DataFrame(
        {
            "document": known["po_id"],
            "entity": known["vendor_id"],
            "entity_name": known["vendor_id"].map(names).fillna(known["vendor_id"]),
            "item": known["material_id"],
            "plant": known["plant_id"],
            "order_date": pd.to_datetime(known["order_date"]),
            "promised_date": pd.to_datetime(known["promised_date"]),
            "actual_date": known["receipt_date"],
            "period_date": known["receipt_date"],
            "qty_ordered": known["qty_ordered"],
            "qty_done": known["qty_received"],
            "value": known["qty_received"] * known["unit_price"],
        }
    )
    frame["days_late"] = (frame["actual_date"] - frame["promised_date"]).dt.days
    frame["fill"] = frame["qty_done"] / frame["qty_ordered"]
    frame["side"] = SUPPLIER
    return _finish(frame, definition, SUPPLIER, pd.Series(False, index=frame.index)).reset_index(
        drop=True
    )


def customer_lines(tables: dict, as_of, definition: Definition = STANDARD) -> pd.DataFrame:
    """Every customer order that is DUE by `as_of`, with on_time, in_full and otif. An order not shipped by then is a miss."""
    day = as_timestamp(as_of)
    orders = tables["sales_orders"].copy()
    orders["requested_date"] = pd.to_datetime(orders["requested_date"])
    deliveries = tables["deliveries"].copy()
    deliveries["ship_date"] = pd.to_datetime(deliveries["ship_date"])
    deliveries = deliveries[
        deliveries["ship_date"] <= day
    ]  # a shipment after `as_of` is not known yet
    shipped = (
        deliveries.groupby("sales_order_id")
        .agg(qty_done=("qty_shipped", "sum"), actual_date=("ship_date", "max"))
        .reset_index()
    )
    merged = orders.merge(shipped, on="sales_order_id", how="left")
    # An order counts once it is DUE and its answer is known: it was shipped, or the grace days after the due date have passed.
    closed = merged["actual_date"].notna() | (
        merged["requested_date"] + pd.Timedelta(days=definition.late_days) <= day
    )
    due = (
        merged[(merged["requested_date"] <= day) & closed].copy().reset_index(drop=True)
    )  # reset: flags and table share one index
    names = (
        tables["customers"].set_index("customer_id")["customer_name"].to_dict()
        if "customer_name" in tables["customers"]
        else {}
    )
    not_shipped = due["actual_date"].isna()
    frame = pd.DataFrame(
        {
            "document": due["sales_order_id"],
            "entity": due["customer_id"],
            "entity_name": due["customer_id"].map(names).fillna(due["customer_id"]),
            "item": due["material_id"],
            "plant": "",
            "order_date": pd.to_datetime(due["order_date"]),
            "promised_date": due["requested_date"],
            "actual_date": due["actual_date"],
            "period_date": due[
                "requested_date"
            ],  # a customer order belongs to the month it was DUE
            "qty_ordered": due["qty"],
            "qty_done": due["qty_done"].fillna(0.0),
            "value": 0.0,
        }
    )
    frame["days_late"] = (
        frame["actual_date"].fillna(day) - frame["promised_date"]
    ).dt.days  # still waiting: late until `as_of`
    frame["fill"] = frame["qty_done"] / frame["qty_ordered"]
    frame["side"] = CUSTOMER
    return _finish(frame, definition, CUSTOMER, not_shipped).reset_index(drop=True)


def lines_for(tables: dict, side: str, as_of, definition: Definition = STANDARD) -> pd.DataFrame:
    """The lines of one side. side is 'supplier' or 'customer'."""
    if side == SUPPLIER:
        return supplier_lines(tables, as_of, definition)
    if side == CUSTOMER:
        return customer_lines(tables, as_of, definition)
    raise ValueError(f"side must be 'supplier' or 'customer', not '{side}'.")


def in_period(lines: pd.DataFrame, start, end) -> pd.DataFrame:
    """The lines whose period date lies in [start, end] (both included)."""
    start, end = as_timestamp(start), as_timestamp(end)
    if end < start:
        raise ValueError("The end date is before the start date.")
    return lines[(lines["period_date"] >= start) & (lines["period_date"] <= end)]


def kpis(lines: pd.DataFrame) -> dict:
    """The headline numbers. Rates are None when there are no lines.

    A LATE line is one that missed the delivery window by being late (or was not shipped), so the word means the same
    thing here as in on_time. A line one day late inside the window is on time, not late.
    """
    n = len(lines)
    if n == 0:
        return {
            "lines": 0,
            "otif": None,
            "cts": None,
            "vc": None,
            "avg_days_late": None,
            "late_lines": 0,
        }
    late = lines[lines["reason"].str.startswith("Late") | (lines["reason"] == "Not shipped")]
    return {
        "lines": n,
        "otif": float(lines["otif"].mean()),
        "cts": float(lines["on_time"].mean()),
        "vc": float(lines["in_full"].mean()),
        "avg_days_late": float(late["days_late"].mean()) if len(late) else 0.0,
        "late_lines": int(len(late)),
    }


def by_entity(lines: pd.DataFrame, key: str = "entity") -> pd.DataFrame:
    """OTIF, CTS and VC per vendor / customer / material / plant, worst first. `small` marks too few lines to trust."""
    if lines.empty:
        return pd.DataFrame(
            columns=[key, "lines", "otif", "cts", "vc", "misses", "avg_days_late", "small"]
        )
    grouped = lines.groupby(key)
    table = grouped.agg(
        lines=("otif", "size"),
        otif=("otif", "mean"),
        cts=("on_time", "mean"),
        vc=("in_full", "mean"),
        avg_days_late=("days_late", "mean"),
    ).reset_index()
    table["misses"] = table["lines"] - grouped["otif"].sum().to_numpy()
    table["small"] = table["lines"] < SMALL_SAMPLE
    return table.sort_values(["otif", "lines"], ascending=[True, False]).reset_index(drop=True)


def monthly(lines: pd.DataFrame, rolling: int = 1) -> pd.DataFrame:
    """OTIF, CTS and VC per month. With rolling=3, each month uses that month and the 2 before it (sums of counts, not an average of averages)."""
    if lines.empty:
        return pd.DataFrame(columns=["month", "lines", "otif", "cts", "vc"])
    per_month = lines.groupby("month").agg(
        lines=("otif", "size"), otif=("otif", "sum"), cts=("on_time", "sum"), vc=("in_full", "sum")
    )
    months = pd.period_range(per_month.index.min(), per_month.index.max(), freq="M").strftime(
        "%Y-%m"
    )
    per_month = per_month.reindex(months, fill_value=0)
    window = per_month.rolling(rolling, min_periods=1).sum()
    out = pd.DataFrame({"month": months, "lines": window["lines"].to_numpy()})
    for column in ("otif", "cts", "vc"):
        out[column] = (window[column] / window["lines"].where(window["lines"] > 0)).to_numpy()
    return out


def heatmap_data(lines: pd.DataFrame, top: int = 12) -> pd.DataFrame:
    """OTIF per entity and month (long format with the line count), for the `top` entities with the most lines."""
    if lines.empty:
        return pd.DataFrame(columns=["entity", "month", "lines", "otif"])
    busiest = lines["entity"].value_counts().head(top).index
    subset = lines[lines["entity"].isin(busiest)]
    return (
        subset.groupby(["entity", "month"])
        .agg(lines=("otif", "size"), otif=("otif", "mean"))
        .reset_index()
    )


def worst_lines(lines: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    """The lines that missed worst: first those not shipped, then by days late, then by how short they were."""
    missed = lines[~lines["otif"]].copy()
    missed["_rank"] = (
        missed["days_late"].clip(lower=0) + (1 - missed["fill"].clip(upper=1)) * 100
    ).astype(float)
    missed = missed.sort_values(["_rank", "document"], ascending=[False, True]).head(limit)
    return missed.drop(columns="_rank")


# The plain words for the three measures (what people read). The short codes stay inside the code.
MEASURE_WORDS = {"otif": "On time and in full", "on_time": "On time", "in_full": "In full"}


@dataclass
class Bridge:
    """The exact split of a change in one measure (default OTIF). rows: one line per entity, in points (1.0 = one percentage point)."""

    rows: pd.DataFrame
    otif_before: float
    otif_after: float
    lines_before: int
    lines_after: int
    before: tuple
    after: tuple
    measure: str = "otif"  # which measure was explained: otif, on_time or in_full

    @property
    def change_points(self) -> float:
        return (self.otif_after - self.otif_before) * 100

    def check(self) -> float:
        """How far the parts are from the total (should be 0). The tests and the evaluation use this."""
        return abs(float(self.rows["total_points"].sum()) - self.change_points)

    def as_text(self, names: dict | None = None, top: int = 5) -> str:
        """The explanation, written by code so every number is exact (the AI only repeats it)."""
        names = names or {}

        def pct(value: float, digits: int = 0) -> str:
            return "none" if pd.isna(value) else f"{value:.{digits}%}"

        direction = "fell" if self.change_points < 0 else "rose"
        word = MEASURE_WORDS.get(
            self.measure, "On time and in full"
        )  # plain words, the right measure
        head = (
            f"{word} {direction} from {self.otif_before:.1%} ({self.before[0]:%Y-%m-%d} to {self.before[1]:%Y-%m-%d}, {self.lines_before} lines) "
            f"to {self.otif_after:.1%} ({self.after[0]:%Y-%m-%d} to {self.after[1]:%Y-%m-%d}, {self.lines_after} lines): {self.change_points:+.1f} points."
        )
        rows = self.rows.sort_values("total_points")
        biggest = [r for r in rows.itertuples() if r.total_points < 0][:top]
        gains = [
            r
            for r in rows.sort_values("total_points", ascending=False).itertuples()
            if r.total_points > 0
        ][:3]

        def describe(r) -> str:
            who = f"{r.entity} {names[r.entity]}" if r.entity in names else r.entity
            note = {"within noise": " [could be chance]", "new or gone": " [new or gone]"}.get(
                r.signal, ""
            )
            return (
                f"- {who}: {r.total_points:+.1f} points (its own performance {r.performance_points:+.1f}, "
                f"its share of the lines {r.mix_points:+.1f}); {word} {pct(r.otif_before)} -> {pct(r.otif_after)}, lines {r.lines_before} -> {r.lines_after}{note}."
            )

        parts = [
            head,
            "Biggest drops:" if biggest else f"No entity lowered {word[0].lower() + word[1:]}.",
        ]
        parts += [describe(r) for r in biggest]
        if gains:
            parts += ["Biggest gains:"] + [describe(r) for r in gains]
        parts.append(
            f"All parts add up to {self.rows['total_points'].sum():+.1f} points, which is the total change (difference {self.check():.1e})."
        )
        noisy = [
            r.entity
            for r in self.rows.itertuples()
            if r.signal == "within noise" and abs(r.total_points) >= 0.5
        ]
        if noisy:
            parts.append(
                f"Careful: for {', '.join(noisy)} the change is within what chance can do at these line counts, so do not chase it before more lines arrive."
            )
        return "\n".join(parts)


def _noise_test(before: pd.Series, after: pd.Series) -> tuple[float, str]:
    """Is the change in an entity's rate bigger than chance? Returns (z, 'signal' | 'within noise' | 'new or gone')."""
    n_b, n_a = len(before), len(after)
    if n_b == 0 or n_a == 0:
        return float("nan"), "new or gone"
    pooled = (float(before.sum()) + float(after.sum())) / (n_b + n_a)
    error = (pooled * (1 - pooled) * (1 / n_b + 1 / n_a)) ** 0.5
    if error == 0:
        return 0.0, "within noise"  # both periods are all-hit or all-miss: no change to explain
    z = (float(after.mean()) - float(before.mean())) / error
    return z, ("signal" if abs(z) >= NOISE_Z else "within noise")


def bridge(lines: pd.DataFrame, before: tuple, after: tuple, measure: str = "otif") -> Bridge:
    """Split the change in `measure` (otif, on_time or in_full) between two periods into points per entity. See the module text."""
    if measure not in ("otif", "on_time", "in_full"):
        raise ValueError("measure must be 'otif', 'on_time' or 'in_full'.")
    first, second = in_period(lines, *before), in_period(lines, *after)
    if first.empty:
        raise ValueError("There are no lines in the 'before' period.")
    if second.empty:
        raise ValueError("There are no lines in the 'after' period.")
    rate_before, rate_after = float(first[measure].mean()), float(second[measure].mean())
    stats_before = first.groupby("entity")[measure].agg(["size", "mean"])
    stats_after = second.groupby("entity")[measure].agg(["size", "mean"])
    rows = []
    for entity in sorted(set(stats_before.index) | set(stats_after.index)):
        n_b = int(stats_before.loc[entity, "size"]) if entity in stats_before.index else 0
        n_a = int(stats_after.loc[entity, "size"]) if entity in stats_after.index else 0
        w_b, w_a = n_b / len(first), n_a / len(second)  # share of all lines in each period
        r_b = (
            float(stats_before.loc[entity, "mean"]) if n_b else rate_before
        )  # a missing side counts as "average", so it adds nothing odd
        r_a = float(stats_after.loc[entity, "mean"]) if n_a else rate_after
        performance = w_a * (r_a - r_b)
        mix = (w_a - w_b) * (r_b - rate_before)
        z, signal = _noise_test(
            first.loc[first["entity"] == entity, measure],
            second.loc[second["entity"] == entity, measure],
        )
        rows.append(
            {
                "entity": entity,
                "lines_before": n_b,
                "lines_after": n_a,
                "otif_before": r_b if n_b else float("nan"),
                "otif_after": r_a if n_a else float("nan"),
                "performance_points": performance * 100,
                "mix_points": mix * 100,
                "total_points": (performance + mix) * 100,
                "z": z,
                "signal": signal,
            }
        )
    table = pd.DataFrame(rows).sort_values("total_points").reset_index(drop=True)
    return Bridge(
        table,
        rate_before,
        rate_after,
        len(first),
        len(second),
        (as_timestamp(before[0]), as_timestamp(before[1])),
        (as_timestamp(after[0]), as_timestamp(after[1])),
        measure,
    )


def default_periods(as_of, days: int = 90) -> tuple:
    """(before, after): the last `days` days up to `as_of`, and the same number of days just before them."""
    end = as_timestamp(as_of)
    after = (end - pd.Timedelta(days=days - 1), end)
    before = (after[0] - pd.Timedelta(days=days), after[0] - pd.Timedelta(days=1))
    return before, after


def promise_gap(
    lines: pd.DataFrame, definition: Definition, min_lines: int = SMALL_SAMPLE
) -> list[str]:
    """FAIRNESS: vendors below target whose promised lead time is shorter than what they really need.

    If our own master data promises 25 days and the vendor needs 34, part of the 'late' is our planning, not the vendor.
    """
    if lines.empty or lines["side"].iloc[0] != SUPPLIER:
        return []  # only suppliers have a promised lead time of our own
    notes = []
    for vendor, group in lines.groupby("entity"):
        if len(group) < min_lines or group["otif"].mean() >= definition.target:
            continue
        promised = (group["promised_date"] - group["order_date"]).dt.days.median()
        real = (group["actual_date"] - group["order_date"]).dt.days.median()
        if real - promised >= 3:
            notes.append(
                f"{vendor}: our orders promise {promised:.0f} days, the real median is {real:.0f} days. If the planned lead time is wrong, part of the lateness is our own planning, not the vendor."
            )
    return notes
