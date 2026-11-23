# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/privacy.py - find personal data, label it, and mask it before the AI sees it.

THE COURSE IDEAS USED HERE
    PII protection in code, not in the prompt (Sprint 3, Part 2). Two layers: the built-in PIIMiddleware redacts what a person TYPES before the model sees it,
    and redact_text() does the same at the service boundary and before anything is stored. The masking of query RESULTS below is my own code. And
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
from langchain.agents.middleware import (
    PIIMiddleware,  # the built-in PII redaction (Sprint 3, Part 2)
)
from langchain.agents.middleware.pii import PIIMatch, detect_credit_card, detect_email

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


# ---------------------------------------------------------------------------
# REDACTING WHAT A PERSON TYPES (before the model sees it and before it is stored)
# ---------------------------------------------------------------------------
# A German-style national number needs a separator after the area code ("0541 123456", "(0541) 123-456"),
# so a plain run of digits (a purchase order number, a sales order number) can never be taken for a phone number.
NATIONAL_PHONE_PATTERN = re.compile(  # the area code never starts with 00
    r"(?<![\w.,/-])(?:\(0[1-9]\d{1,4}\)|0[1-9]\d{1,4})[\s/.-]\d{3,}(?:[\s/.-]?\d+)*"
)
INTERNATIONAL_PHONE_PATTERN = re.compile(
    r"(?<![\w.,/-])00[1-9]\d{0,2}[\s/.-]?\d[\d\s/.-]{6,}\d"
)  # 0049 541 123456
MIN_PHONE_DIGITS = 8  # fewer digits is a document number such as 021/2026, not a phone number
IBAN_PATTERN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")


def _iban_checksum_ok(candidate: str) -> bool:
    """The mod-97 check every real IBAN passes. It removes look-alikes such as batch numbers."""
    iban = candidate.replace(" ", "")
    if not 15 <= len(iban) <= 34:
        return False
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(char, 36)) for char in moved)) % 97 == 1


def detect_phone(content: str) -> list[PIIMatch]:
    """Phone numbers: with a country code (+49 ...) or a national number with a separator (0541 123456)."""
    found = {}
    for pattern in (PHONE_PATTERN, NATIONAL_PHONE_PATTERN, INTERNATIONAL_PHONE_PATTERN):
        for match in pattern.finditer(content):
            if sum(char.isdigit() for char in match.group()) < MIN_PHONE_DIGITS:
                continue
            found[(match.start(), match.end())] = PIIMatch(
                type="phone", value=match.group(), start=match.start(), end=match.end()
            )
    return [found[key] for key in sorted(found)]


def detect_iban(content: str) -> list[PIIMatch]:
    """IBANs that pass the checksum."""
    return [
        PIIMatch(type="iban", value=match.group(), start=match.start(), end=match.end())
        for match in IBAN_PATTERN.finditer(content)
        if _iban_checksum_ok(match.group())
    ]


REDACT_DETECTORS = {
    "email": detect_email,
    "phone": detect_phone,
    "iban": detect_iban,
    "credit_card": detect_credit_card,
}


def redact_text(text: str) -> tuple[str, list[str]]:
    """Hide personal data in typed text. Returns (clean text, the KINDS found, e.g. ['email']).

    The kinds are logged, never the values. Names and street addresses are NOT detected (a rule-based helper cannot).
    """
    matches = [match for detect in REDACT_DETECTORS.values() for match in detect(text)]
    matches.sort(key=lambda m: (m["start"], -(m["end"] - m["start"])))
    kept, last_end = [], -1
    for match in matches:  # when two detectors overlap, the earlier and longer one wins
        if match["start"] >= last_end:
            kept.append(match)
            last_end = match["end"]
    for match in reversed(kept):  # from the back, so the earlier positions stay valid
        text = text[: match["start"]] + f"[REDACTED_{match['type'].upper()}]" + text[match["end"] :]
    return text, sorted({match["type"] for match in kept})


def pii_middleware() -> list:
    """The built-in PIIMiddleware, one per kind: a second layer behind redact_text (defence in depth)."""
    return [
        PIIMiddleware("email", strategy="redact"),
        PIIMiddleware("credit_card", strategy="redact"),
        PIIMiddleware("phone", strategy="redact", detector=detect_phone),
        PIIMiddleware("iban", strategy="redact", detector=detect_iban),
    ]
