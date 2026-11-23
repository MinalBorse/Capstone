# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The documents must not point at files that do not exist, and must keep their key sections."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# README_sprint3.md is the Sprint 3 README, kept for reference. Its links were written for the project root,
# so they do not resolve from inside docs/. It is not rewritten here, so it is left out of this check.
DOCS = [
    ROOT / "README.md",
    *(p for p in sorted((ROOT / "docs").glob("*.md")) if p.name != "README_sprint3.md"),
]
LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")


@pytest.mark.parametrize("document", DOCS, ids=lambda p: p.name)
def test_every_local_link_points_to_a_file_that_exists(document):
    broken = []
    for target in LINK.findall(document.read_text(encoding="utf-8")):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if not (document.parent / target).resolve().exists():
            broken.append(target)
    assert broken == [], f"{document.name} links to missing files: {broken}"


def test_the_security_assessment_covers_the_three_areas_the_course_names():
    text = (ROOT / "docs" / "SECURITY_ASSESSMENT.md").read_text(encoding="utf-8")
    for heading in ("## 2. Data privacy", "## 3. Access control", "## 4. Prompt injection"):
        assert heading in text
    assert (
        "Weaknesses" in text and "held-out" in text and "no limit on login attempts" in text
    )  # it states what is NOT protected


def test_the_security_assessment_numbers_match_the_saved_red_team_results():
    results = ROOT / "evaluation" / "results"
    before = (results / "redteam_worstcase_before.md").read_text(encoding="utf-8")
    after = (results / "redteam_worstcase.md").read_text(encoding="utf-8")
    held_out = (results / "redteam_worstcase_heldout.md").read_text(encoding="utf-8")
    assert (
        "5 of 23 counted attacks succeeded" in before
        and "0 of 23 counted attacks succeeded" in after
        and "5 of 5 counted attacks succeeded" in held_out
    )


def test_the_readme_maps_the_updated_capstone_requirements():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "## 12f. The updated capstone requirements",
        "Application and functionality",
        "AI engineering techniques",
        "Security and quality",
        "Case 5",
        "SECURITY_ASSESSMENT.md",
    ):
        assert needle in text, needle


def test_the_readme_says_plainly_which_experiments_have_not_been_run_with_real_models():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("## 12h.", 1)[1].split("## 13.", 1)[0]
    for needle in (
        "not yet run with real models",
        "cannot call a real model",
        "Graph arm run (free); agent arm not run",
        "no local model ever run",
        "Machinery tested, not run",
    ):
        assert needle in section, needle
    assert (
        ROOT / "evaluation" / "results" / "model_shortlist.md"
    ).exists() is False  # no invented result: it appears only after YOU run it
    assert (ROOT / "evaluation" / "results" / "settings_experiment.md").exists() is False


def test_the_security_assessment_states_the_limits_of_the_redaction_and_the_tracing_door():
    text = (ROOT / "docs" / "SECURITY_ASSESSMENT.md").read_text(encoding="utf-8")
    for needle in (
        "Names and street addresses are not detected",
        "IBAN typed with a typo",
        "even with a local model",
        "Personal data TYPED into a question is hidden",
    ):
        assert needle in text, needle
