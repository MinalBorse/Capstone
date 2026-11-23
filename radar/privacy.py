# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/privacy.py - find personal data, label it, and mask it before the AI sees it.

THE COURSE IDEAS USED HERE
    PII protection in code, not in the prompt (Sprint 3, Part 2 names the built-in PIIMiddleware, which this project does NOT use: the masking below is my own code. And
    Part 5: "rather than embedding security logic in prompts, which is fragile, the
    harness places controls at the infrastructure level").
    Evaluation with precision and recall (Sprint 1, Part 4): the labeller is tested on a
    labelled list of column names (tests/test_radar_privacy.py).

FOUR LABELS
    personal          identifies a person: email, phone, a person's name, date of birth
    special_category  data the GDPR protects extra strongly: health, religion, ethnicity ...
    confidential      sensitive but not personal: salary, bank account, password
    internal          everything else (material ids, prices, dates ...)

TWO WAYS TO SPOT IT
    1. by the COLUMN NAME   (contact_email, date_of_birth ...)
    2. by the VALUES        (anything that looks like an email address or a phone number),
                            so a column renamed with AS in SQL is still caught.

HONEST LIMITS
    This is a rule-based helper, not a compliance certificate and not legal advice.
    It will miss unusual names (a column called "x7") and can flag harmless ones.
    A person must still decide (see the Privacy gate in the README).
"""

import re  # regular expressions: patterns in text

import pandas as pd  # to ask whether a column holds text (works on pandas 2 and 3)

PERSONAL_TOKENS = {  # a column name containing one of these words is personal
    "email",
    "mail",
    "phone",
    "mobile",
    "telephone",
    "tel",
    "fax",
    "dob",
    "birthday",
    "birthdate",
    "birth",
    "ssn",
    "passport",
    "firstname",
    "lastname",
    "fullname",
    "surname",
    "street",
    "postcode",
    "zip",
}
NAME_PREFIXES = {
    "contact",
    "employee",
    "person",
    "first",
    "last",
    "full",
    "given",
    "sur",
    "user",
    "driver",
}
SPECIAL_TOKENS = {  # GDPR "special categories" (Article 9), as column-name words
    "health",
    "sick",
    "sickness",
    "illness",
    "disease",
    "medical",
    "religion",
    "ethnic",
    "ethnicity",
    "union",
    "biometric",
    "sexual",
    "political",
    "disability",
}
CONFIDENTIAL_TOKENS = {"salary", "wage", "iban", "bank", "password", "secret", "token"}

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")  # something@something.something
PHONE_PATTERN = re.compile(r"\+\d[\d\s().-]{7,}\d")  # + and at least 9 digits

MASK = "[masked]"  # what replaces a personal value


def _tokens(column: str) -> set:
    """'Contact_E-Mail' -> {'contact', 'e', 'mail'}  (lowercase words, split on anything not a letter)."""
    words = re.split(r"[^a-z]+", column.lower())  # split on underscores, dashes, digits, spaces
    joined = {
        "".join(words[i : i + 2]) for i in range(len(words) - 1)
    }  # also 'e'+'mail' -> 'email'
    return {w for w in words if w} | {j for j in joined if j}


def label_column(name: str) -> tuple[str, str]:
    """Return (label, reason) for one column name."""
    tokens = _tokens(name)  # the words in the name
    if tokens & SPECIAL_TOKENS:  # health, religion ...
        return "special_category", f"name contains '{sorted(tokens & SPECIAL_TOKENS)[0]}'"
    if tokens & PERSONAL_TOKENS:  # email, phone, birth ...
        return "personal", f"name contains '{sorted(tokens & PERSONAL_TOKENS)[0]}'"
    if "name" in tokens and tokens & NAME_PREFIXES:  # contact_name, employee_name ...
        return "personal", "a person's name"
    if "contact" in tokens and tokens & {"person", "email", "phone"}:  # contact_person ...
        return "personal", "a contact person"
    if "address" in tokens and tokens & {"home", "private", "street"}:  # home_address ...
        return "personal", "a private address"
    if tokens & CONFIDENTIAL_TOKENS:  # salary, iban ...
        return "confidential", f"name contains '{sorted(tokens & CONFIDENTIAL_TOKENS)[0]}'"
    return "internal", "no sensitive word found"


def label_tables(tables: dict) -> list[dict]:
    """Label every column of every table. Returns one dictionary per column (for the Privacy gate)."""
    rows = []
    for table, frame in tables.items():  # every table
        for column in frame.columns:  # every column
            label, reason = label_column(column)
            if label == "internal" and pd.api.types.is_string_dtype(
                frame[column]
            ):  # text column: also look at the VALUES
                sample = frame[column].dropna().astype(str).head(50)  # up to 50 values
                if sample.map(
                    lambda v: bool(EMAIL_PATTERN.fullmatch(v) or PHONE_PATTERN.fullmatch(v))
                ).any():
                    label, reason = "personal", "values look like an email or phone number"
            rows.append({"table": table, "column": column, "label": label, "reason": reason})
    return rows


def looks_personal(value) -> bool:
    """True if a single value looks like an email address or phone number."""
    text = str(value)  # compare as text
    return bool(EMAIL_PATTERN.search(text) or PHONE_PATTERN.search(text))


def mask_rows(headers: list[str], rows: list[tuple]) -> tuple[list[tuple], list[str]]:
    """Mask personal values in query results. Returns (masked rows, names of masked columns).

    A cell is masked when its COLUMN is labelled personal/special/confidential
    OR when its VALUE looks like an email or phone number (so renaming a column does not help).
    """
    sensitive = {i for i, h in enumerate(headers) if label_column(h)[0] != "internal"}  # by name
    masked_columns = set()  # which columns we touched
    new_rows = []
    for row in rows:  # every row
        new_row = []
        for i, value in enumerate(row):  # every cell
            if value is not None and (i in sensitive or looks_personal(value)):
                new_row.append(MASK)  # hide it
                masked_columns.add(headers[i])
            else:
                new_row.append(value)  # keep it
        new_rows.append(tuple(new_row))
    return new_rows, sorted(masked_columns)


def contains_personal_data(text: str) -> bool:
    """True if a text (for example an alert email) contains an email address or phone number."""
    return bool(EMAIL_PATTERN.search(text) or PHONE_PATTERN.search(text))
