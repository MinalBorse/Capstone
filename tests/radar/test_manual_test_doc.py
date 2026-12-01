# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The record of the manual test (docs/MANUAL_TEST.md, 2026-12-01): every finding has what was wrong, where it was seen, the fix and how the fix was checked."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "MANUAL_TEST.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_finding_has_its_five_parts_and_they_are_numbered_without_a_gap():
    table = DOC.split("## Every finding, and how it was fixed", 1)[1].split("\n## ", 1)[0]
    rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in table.splitlines()
        if re.match(r"\| \d+ \|", line)
    ]
    assert [int(row[0]) for row in rows] == list(range(1, len(rows) + 1)) and len(rows) == 29
    assert all(
        len(row) == 5 and all(row) for row in rows
    )  # what was wrong, where, the fix, how the fix was checked
    assert f"found **{len(rows)} things that were wrong or unclear**" in DOC


def test_the_record_says_what_held_what_was_not_tried_again_and_what_one_tester_cannot_show():
    assert (
        "Nothing was sent without a person's approval, no department saw another's data, and no personal data got through"
        in DOC
    )
    assert (
        "**confirmed in the re-test with the real model**" in DOC
        and "an instruction is a request" in DOC
    )
    assert (
        "## The re-test, with the real model" in DOC
        and "## What LangSmith showed" in DOC
        and "2,078 tokens and the purchasing specialist 4,829" in DOC
    )
    assert "One person tested, and she knows the app" in DOC and "planned and not held" in DOC
    assert (
        "## Mistakes of mine during the test" in DOC
        and "## What the automatic tests did not catch, and why" in DOC
    )


def test_the_nine_parts_of_the_test_are_all_in_the_record():
    table = DOC.split("## What was checked, and what it showed", 1)[1].split("\n## ", 1)[0]
    assert [int(n) for n in re.findall(r"^\| (\d)\. ", table, flags=re.M)] == list(range(1, 10))


def test_the_readme_points_to_the_record_and_names_its_three_main_findings():
    assert "[docs/MANUAL_TEST.md](docs/MANUAL_TEST.md)" in README
    found = README.split("### What the tests found, and what I fixed", 1)[1].split("\n## ", 1)[0]
    assert "The author's manual test" in found and "locked while the assistant is working" in found
    assert "wrote an e-mail itself" in found and '"sent"' in found
