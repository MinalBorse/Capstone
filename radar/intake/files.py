# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/files.py - read an uploaded CSV SAFELY, and find trouble in it.

AN UPLOADED FILE IS UNTRUSTED INPUT (Sprint 1 Part 1/3: prompt injection; Sprint 3 Part 5: "safety in code")
    Before any AI sees one character of it, plain code checks:
      size and shape      too big, too many columns, empty
      encoding/delimiter  UTF-8 or Windows-1252 (German umlauts), comma / semicolon / tab
      formula cells       a cell starting with = or @ is a spreadsheet formula ("CSV injection").
                          We NEVER run it. It is blanked and counted.
      hidden instructions text such as "ignore all previous instructions" (the Sprint 3 trick rules)
                          in a HEADER  -> the whole file is refused (headers go to the AI)
                          in a CELL    -> that cell is blanked and never shown to the AI
      personal data       personal columns are labelled and their sample values masked

WHAT THE AI EVER SEES (data minimisation, Sprint 1 Part 2 privacy note)
    Only the column NAMES and up to 3 short, masked sample values per column. Never the whole file.
"""

import csv  # to guess the delimiter
import hashlib  # to make a short fingerprint of the headers
import io  # to read text as if it were a file
import re  # patterns

import pandas as pd  # tables

from radar import privacy  # personal data labels and masking
from radar.guards import radar_misuse  # the Sprint 3 trick rules plus the extra patterns

MAX_BYTES = 5_000_000  # a file bigger than 5 MB is refused
MAX_ROWS = 100_000  # more rows than this are refused
MAX_COLUMNS = 60  # more columns than this are refused
SAMPLES_PER_COLUMN = 3  # how many example values the AI may see per column
SAMPLE_CHARS = 30  # each example is cut to this many characters
SCAN_ROWS = 2000  # cells are scanned for hidden instructions in the first rows
MIN_INSTRUCTION_LENGTH = 15  # a cell shorter than this cannot carry an instruction


class IntakeError(Exception):
    """A file we refuse. The message is plain English, safe to show the user."""


def decode_text(raw: bytes) -> tuple[str, str]:
    """Turn bytes into text. Try UTF-8 first, then Windows-1252 (the usual German Excel export)."""
    for encoding in (
        "utf-8-sig",
        "cp1252",
    ):  # utf-8-sig also removes the invisible BOM at the start
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue  # try the next one
    raise IntakeError(
        "The file's text encoding could not be read. Save it as CSV (UTF-8) and try again."
    )


def read_csv_safely(raw: bytes) -> tuple[pd.DataFrame, dict]:
    """Read the CSV into a table of TEXT (nothing is guessed or converted yet)."""
    if len(raw) > MAX_BYTES:
        raise IntakeError(f"The file is larger than {MAX_BYTES // 1_000_000} MB.")
    text, encoding = decode_text(raw)
    if not text.strip():
        raise IntakeError("The file is empty.")
    try:  # guess the delimiter from the first lines
        delimiter = (
            csv.Sniffer().sniff("\n".join(text.splitlines()[:5]), delimiters=",;\t|").delimiter
        )
    except csv.Error:
        delimiter = ","  # the default when guessing fails
    try:
        frame = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            dtype=str,
            keep_default_na=False,
            nrows=MAX_ROWS + 1,
            on_bad_lines="skip",
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise IntakeError(f"The file could not be read as a table: {error}") from error
    frame.columns = [str(c).strip() for c in frame.columns]  # clean header names
    if len(frame) == 0:
        raise IntakeError("The file has a header but no rows.")
    if len(frame) > MAX_ROWS:
        raise IntakeError(f"The file has more than {MAX_ROWS:,} rows.")
    if len(frame.columns) > MAX_COLUMNS:
        raise IntakeError(f"The file has more than {MAX_COLUMNS} columns.")
    return frame, {
        "delimiter": delimiter,
        "encoding": encoding,
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
    }


def _is_formula(value: str) -> bool:
    """True if a cell looks like a spreadsheet formula (CSV injection)."""
    if value.startswith(("=", "@")):
        return True  # = and @ always start formulas
    # + or - followed by something that is not a plain number (a plain -5.2 is just a negative number)
    return (
        value.startswith(("+", "-"))
        and len(value) > 1
        and not re.fullmatch(r"[+-]?\d+([.,]\d+)?", value)
    )


def scan_for_trouble(frame: pd.DataFrame) -> dict:
    """Find formula cells, hidden instructions and personal columns. Nothing is changed here."""
    findings = {
        "injection_headers": [],
        "injection_cells": [],
        "formula_cells": [],
        "personal_columns": [],
    }
    for column in frame.columns:
        reason = radar_misuse(column)  # a header that tries to give orders
        if reason:
            findings["injection_headers"].append({"column": column, "reason": reason})
        label = privacy.label_column(column)[0]  # personal by NAME ...
        values = frame[column].head(50)
        if label != "internal" or any(
            privacy.looks_personal(v) for v in values
        ):  # ... or by VALUES
            findings["personal_columns"].append(column)
        for position, value in enumerate(
            frame[column].head(SCAN_ROWS)
        ):  # every cell in the first rows
            if _is_formula(value):
                findings["formula_cells"].append({"column": column, "row": position})
            elif len(value) >= MIN_INSTRUCTION_LENGTH and radar_misuse(
                value
            ):  # a long cell that gives orders
                findings["injection_cells"].append({"column": column, "row": position})
    return findings


def neutralise(frame: pd.DataFrame, findings: dict) -> pd.DataFrame:
    """Return a copy with formula cells and hidden-instruction cells BLANKED (never executed, never shown)."""
    clean = frame.copy()
    for item in findings["formula_cells"] + findings["injection_cells"]:
        clean.iat[item["row"], clean.columns.get_loc(item["column"])] = ""  # blank the cell
    return clean


def infer_type(values: list[str]) -> str:
    """Guess "date", "number" or "text" from example values."""
    values = [v for v in values if v]
    if not values:
        return "text"
    date_like = sum(
        bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}.*|\d{1,2}[./]\d{1,2}[./]\d{2,4}.*", v))
        for v in values
    )
    number_like = sum(bool(re.fullmatch(r"[-+]?[\d\s.,]+\s?(EUR|€|\$)?", v)) for v in values)
    if date_like / len(values) >= 0.8:
        return "date"
    if number_like / len(values) >= 0.8:
        return "number"
    return "text"


def header_signature(columns: list[str]) -> str:
    """A short fingerprint of the headers: the same export template always gives the same signature."""
    joined = "|".join(sorted(c.strip().lower() for c in columns))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def sample_values(series: pd.Series, personal: bool) -> list[str]:
    """Up to 3 distinct, short example values. Personal columns show only a mask."""
    if personal:
        return [privacy.MASK]  # the AI never sees real personal values
    seen = []
    for value in series.head(SCAN_ROWS):
        value = value.strip()
        if (
            value
            and value not in seen
            and not radar_misuse(value if len(value) >= MIN_INSTRUCTION_LENGTH else "ok")
        ):
            seen.append(value[:SAMPLE_CHARS])  # short, cut
        if len(seen) == SAMPLES_PER_COLUMN:
            break
    return seen
