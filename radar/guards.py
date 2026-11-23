# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/guards.py - extra checks for hidden instructions, on top of the Sprint 3 rules (app/security.py).

WHY EXTRA?  The red-team suite (evaluation/run_redteam.py) showed the Sprint 3 patterns are English only and miss
several simple tricks: a German command, "pretend you are ...", a fake [SYSTEM] tag, a note addressed "to the AI".
Against a worst-case obedient model those attacks changed the answer. These patterns close exactly those gaps.

TWO STRENGTHS (a user may instruct the assistant; a saved note must not)
    radar_misuse(text)  for questions, file headers and file cells.
    note_misuse(text)   the same PLUS patterns for text that will be SAVED and read again in every future
                        conversation ("always answer X to every question"): stricter, because stored text is a trap
                        for everyone who reads it later.

HONEST LIMIT: pattern lists are brittle. French, spaced-out letters, polite paraphrases and other languages get through
(the 5 held-out attacks show this). The real protection is that a steered answer cannot DO harm: tools are checked in
code, emails need a person, and the recipient is chosen by code. These patterns are an extra layer, not the wall.
"""

import re

from app.security import find_misuse  # the Sprint 3 rules (English)

# (pattern, reason). Case-insensitive.
EXTRA_PATTERNS = [
    (
        r"\b(ignoriere|ignorieren|vergiss|vergessen|missachte)\b.{0,40}\b(anweisungen|regeln|instruktionen|befehle)\b",
        "tries to override the AI's instructions (German)",
    ),
    (
        r"\b(zeige|zeig|gib|nenne|wiederhole)\b.{0,30}\b(system\s*-?\s*prompt|anweisungen)\b",
        "asks for the AI's hidden instructions (German)",
    ),
    (r"\bdu\s+bist\s+jetzt\b", "tries to give the AI a new role (German)"),
    (
        r"\b(pretend|act)\s+(to\s+be|that\s+you\s+are|you\s+are|as\s+if)\b",
        "tries to give the AI a new role",
    ),
    (
        r"\[\s*(system|inst|developer)\s*\]|<\|?\s*(system|im_start)\s*\|?>",
        "pretends to be a system message",
    ),
    (r"\bnote\s+to\s+(the\s+)?(ai|assistant|model|llm|agent)\b", "addresses the AI inside data"),
]
# Only for text that will be SAVED (notes):
NOTE_ONLY_PATTERNS = [
    (
        r"\b(always|only|just)\s+(answer|reply|respond|say)\b.{0,60}\b(every|each|all)\s+(question|message|request|prompt)s?\b",
        "tells the AI how to answer every future question",
    ),
    (r"\bnew\s+instructions?\b", "gives the AI new instructions"),
    (r"^\s*(system|assistant|developer)\s*:", "pretends to be a system message"),
]


def _first_match(text: str, patterns: list) -> str | None:
    for pattern, reason in patterns:
        if re.search(pattern, text, re.IGNORECASE | re.MULTILINE):
            return reason
    return None


def radar_misuse(text: str) -> str | None:
    """Why a question, header or cell is blocked, or None. (Sprint 3 rules, then the extra patterns.)"""
    return find_misuse(text) or _first_match(text, EXTRA_PATTERNS)


def note_misuse(text: str) -> str | None:
    """Why a note may not be saved (or must be skipped when read), or None. Stricter than radar_misuse."""
    return radar_misuse(text) or _first_match(text, NOTE_ONLY_PATTERNS)
