# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/load.py - turn the approved mapping into a clean purchase-order table (plain code).

THE AI IS NOT HERE. Reading dates and numbers is rule work, so it is code: free, identical every time.
    numbers   1.234,56 (German) and 1,234.56 (English) and "12,5" are all understood
    dates     2026-03-11 and 11.03.2026 are clear. 03/11/2026 is NOT: it could be 3 November or
              11 March. We never guess. If it cannot be told from the other values in the column,
              a person must choose (Sprint 3 Part 4: human-in-the-loop for ambiguity).
    duplicates exact duplicate rows are removed and counted
"""

import re  # patterns

import pandas as pd  # tables

from radar.intake.schema import TARGET_FIELDS

# The columns the radar's rules expect in a purchase_orders table.
PO_COLUMNS = [
    "po_id",
    "po_item",
    "vendor_id",
    "plant_id",
    "material_id",
    "order_date",
    "qty_ordered",
    "unit_price",
    "promised_date",
    "goods_receipt_date",
    "gr_posting_date",
    "qty_received",
    "batch_id",
]


class NeedsDecisionError(Exception):
    """A date column is ambiguous and nobody has chosen yet. .field says which one."""

    def __init__(self, field: str):
        super().__init__(f"The dates in '{field}' are ambiguous (day first or month first?).")
        self.field = field


def _parse_number(value: str, european: bool):
    """One text value -> float, or None if it is not a number."""
    text = re.sub(
        r"(EUR|€|\$|\s)", "", value.replace("\u00a0", " ")
    )  # drop currency signs and spaces
    if not text:
        return None
    text = (
        text.replace(".", "").replace(",", ".") if european else text.replace(",", "")
    )  # decimal comma or dot
    try:
        return float(text)
    except ValueError:
        return None


def parse_numbers(series: pd.Series) -> tuple[pd.Series, int]:
    """Parse a text column to numbers. Returns (numbers, how many non-empty values failed)."""
    values = [v.strip() for v in series]
    european = any(
        re.fullmatch(r"-?\d+,\d+", v.replace(" ", ""))
        or re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", v)
        for v in values
    )
    parsed = [_parse_number(v, european) for v in values]
    bad = sum(1 for v, p in zip(values, parsed, strict=True) if v and p is None)
    return pd.Series(parsed, index=series.index, dtype="float64"), bad


def date_style(series: pd.Series) -> str:
    """'iso', 'dotted', 'dayfirst', 'monthfirst', 'ambiguous' or 'mixed/other' for a column of date texts."""
    slash = [
        v.strip().split(" ")[0].split("/")
        for v in series
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2,4}.*", v.strip())
    ]
    if slash:
        if any(int(a) > 12 for a, _, _ in slash):
            return "dayfirst"  # a day above 12 can only be a day
        if any(int(b) > 12 for _, b, _ in slash):
            return "monthfirst"
        return "ambiguous"  # every value is 12 or less in both places
    return "iso" if any(re.match(r"\d{4}-\d{2}-\d{2}", v.strip()) for v in series) else "dotted"


def parse_dates(series: pd.Series, choice: str | None = None) -> tuple[pd.Series, int, str]:
    """Parse a text column to dates. choice: 'dayfirst' or 'monthfirst' for an ambiguous slash column."""
    style = date_style(series)
    if style == "ambiguous":
        if choice not in ("dayfirst", "monthfirst"):
            raise NeedsDecisionError(series.name)
        style = choice
    out, bad = [], 0
    for value in series:
        text = value.strip().split(" ")[0] if value else ""
        parsed = pd.NaT
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", text):
                parsed = pd.Timestamp(text[:10])
            elif re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{2,4}", text):
                d, m, y = text.split(".")
                parsed = pd.Timestamp(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d))
            elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2,4}", text):
                a, b, y = text.split("/")
                d, m = (a, b) if style == "dayfirst" else (b, a)
                parsed = pd.Timestamp(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d))
        except ValueError:  # a day or month that does not exist, like 31.02.2026
            parsed = pd.NaT
        if text and pd.isna(parsed):
            bad += 1  # a non-empty value that could not be read
        out.append(parsed)
    return pd.Series(pd.to_datetime(out), index=series.index), bad, style


def apply_mapping(
    frame: pd.DataFrame, mapping: dict, date_choice: dict | None = None
) -> tuple[pd.DataFrame, dict]:
    """Build the purchase_orders table from the file and the approved {field: column} mapping."""
    date_choice = date_choice or {}
    report = {"rows_in": int(len(frame)), "bad_numbers": {}, "bad_dates": {}, "date_styles": {}}
    out = pd.DataFrame(index=frame.index)
    for field, spec in TARGET_FIELDS.items():
        column = mapping.get(field)
        if column is None:
            continue  # not in the file
        if spec["type"] == "number":
            out[field], bad = parse_numbers(frame[column])
            report["bad_numbers"][field] = bad
        elif spec["type"] == "date":
            out[field], bad, style = parse_dates(
                frame[column].rename(field), date_choice.get(field)
            )
            report["bad_dates"][field], report["date_styles"][field] = bad, style
        else:
            out[field] = frame[column].str.strip()  # ids stay text
    for field in (
        "po_id",
        "plant_id",
        "qty_ordered",
        "unit_price",
        "promised_date",
        "goods_receipt_date",
        "gr_posting_date",
        "qty_received",
    ):
        if field not in out:  # optional field missing: fill a neutral value
            out[field] = (
                pd.NaT
                if "date" in field
                else (
                    float("nan") if field in ("qty_ordered", "unit_price", "qty_received") else None
                )
            )
    out["plant_id"] = out["plant_id"].fillna("UPLOAD")  # one unknown plant
    if out["gr_posting_date"].isna().all():  # the booking date is unknown: use the receipt date
        out["gr_posting_date"] = out["goods_receipt_date"]
    if out["qty_received"].isna().all():  # no received quantity: assume what was ordered
        out["qty_received"] = out["qty_ordered"]
    out["po_item"] = 10
    out["batch_id"] = None
    before = len(out)
    out = out[
        (out["vendor_id"].fillna("") != "")
        & (out["material_id"].fillna("") != "")
        & out["order_date"].notna()
    ]  # needed rows
    report["rows_dropped_missing_key"] = int(before - len(out))
    before = len(out)
    out = out.drop_duplicates()  # exact duplicate rows
    report["duplicates_removed"] = int(before - len(out))
    if (
        out["po_id"].isna().all()
    ):  # no purchase order number in the file: make one per row (AFTER removing duplicates)
        out["po_id"] = [f"UP{i:07d}" for i in range(1, len(out) + 1)]
    report["rows_out"] = int(len(out))
    return out[PO_COLUMNS].reset_index(drop=True), report


def empty_tables() -> dict:
    """Empty versions of the other tables, with the right column types, so the radar's code can run."""

    def table(**columns):
        return pd.DataFrame({name: pd.Series(dtype=kind) for name, kind in columns.items()})

    return {
        "production_orders": table(
            order_id="object",
            material_id="object",
            plant_id="object",
            line_id="object",
            planned_start="datetime64[ns]",
            planned_finish="datetime64[ns]",
            actual_start="datetime64[ns]",
            actual_finish="datetime64[ns]",
            qty_started="float64",
            qty_good="float64",
            qty_scrap="float64",
            key_batch_id="object",
        ),
        "stock_snapshot": table(
            snapshot_date="datetime64[ns]",
            plant_id="object",
            material_id="object",
            stock_qty="float64",
        ),
        "consumption": table(
            order_id="object",
            material_id="object",
            batch_id="object",
            qty="float64",
            unit_cost="float64",
            posting_date="datetime64[ns]",
        ),
        "material_changes": table(
            change_date="datetime64[ns]",
            material_id="object",
            plant_id="object",
            field="object",
            old_value="float64",
            new_value="float64",
        ),
        "inspection_lots": table(
            lot_id="object",
            batch_id="object",
            material_id="object",
            vendor_id="object",
            inspection_date="datetime64[ns]",
            sample_size="float64",
            defects_found="float64",
        ),
        "material_plant": table(
            material_id="object",
            plant_id="object",
            planned_lead_time_days="float64",
            safety_stock_qty="float64",
            lot_size_qty="float64",
        ),
        "info_records": table(
            vendor_id="object", material_id="object", base_price="float64", base_lead_days="float64"
        ),
    }
