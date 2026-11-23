# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/validate.py - CHECK the AI's mapping in code (output validation).

WHY (Sprint 3 Part 2: "after_model: output validation"; Part 5: "validate every request")
    The AI's answer is a PROPOSAL, never a fact. Plain code checks it before a person even sees it:
      * every source_column really exists in the file   (the AI must not invent columns)
      * a column is used only once, and so is a field    (no two columns for one field)
      * the fields every rule needs are there             (otherwise the radar cannot run)
      * low confidence is flagged for the reviewer
    Nothing in this file calls an AI.
"""

from radar.intake.schema import REQUIRED_FIELDS, RULE_NEEDS, MappingProposal

LOW_CONFIDENCE = 0.5  # below this, the reviewer is asked to look closely


def mapping_from_proposal(proposal: MappingProposal) -> dict:
    """{field: column} from the AI's list. Entries with target_field None are left out."""
    return {m.target_field: m.source_column for m in proposal.mappings if m.target_field}


def validate_mapping(
    proposal: MappingProposal | None, columns: list[str], mapping: dict | None = None
) -> dict:
    """Check a proposal (or an edited {field: column} mapping). Returns a report dictionary."""
    problems, low = [], []
    if mapping is None:  # checking the AI's proposal
        seen_columns, seen_fields = set(), set()
        for item in proposal.mappings:
            if item.source_column not in columns:  # the AI made up a column
                problems.append(
                    f"The AI named a column that is not in the file: '{item.source_column}'."
                )
                continue
            if item.source_column in seen_columns:
                problems.append(f"Column '{item.source_column}' appears twice in the proposal.")
            seen_columns.add(item.source_column)
            if item.target_field and item.target_field in seen_fields:
                problems.append(f"Two columns were mapped to '{item.target_field}'.")
            if item.target_field:
                seen_fields.add(item.target_field)
                if item.confidence < LOW_CONFIDENCE:
                    low.append(
                        {
                            "column": item.source_column,
                            "field": item.target_field,
                            "confidence": item.confidence,
                        }
                    )
        missing_columns = [
            c for c in columns if c not in {m.source_column for m in proposal.mappings}
        ]
        if missing_columns:  # the AI skipped some columns: treat them as "no match", but say so
            problems.append(f"The AI gave no answer for: {', '.join(missing_columns[:5])}.")
        mapping = mapping_from_proposal(proposal)
        mapping = {f: c for f, c in mapping.items() if c in columns}  # drop invented columns
    else:  # checking a person's edit
        for column in mapping.values():
            if column not in columns:
                problems.append(f"Column '{column}' is not in the file.")
        if len(set(mapping.values())) < len(mapping):
            problems.append("One column was used for two fields.")
        mapping = {f: c for f, c in mapping.items() if c in columns}
    missing_required = sorted(REQUIRED_FIELDS - set(mapping))  # fields no rule can do without
    if missing_required:
        problems.append("Required fields are not mapped: " + ", ".join(missing_required) + ".")
    runnable = [
        rule for rule, needs in RULE_NEEDS.items() if needs <= set(mapping)
    ]  # rules we can run
    return {
        "ok": not problems,
        "problems": problems,
        "mapping": mapping,
        "low_confidence": low,
        "missing_required": missing_required,
        "runnable_rules": runnable,
    }
