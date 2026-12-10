# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The documents must not point at files that do not exist, and must keep their key sections."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# Until 2026-12-01 a folder docs/archive held the README and notes of the Sprint 3 project. The author removed it:
# this repository now holds documents about this app only.
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
FULL = ROOT / "docs" / "README_full.md"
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


def test_the_full_documentation_maps_the_updated_capstone_requirements():
    text = FULL.read_text(encoding="utf-8")
    for needle in (
        "## 12f. The updated capstone requirements",
        "Application and functionality",
        "AI engineering techniques",
        "Security and quality",
        "Case 5",
        "SECURITY_ASSESSMENT.md",
    ):
        assert needle in text, needle


def test_the_full_documentation_says_plainly_which_experiments_have_not_been_run_with_real_models():
    text = FULL.read_text(encoding="utf-8")
    section = text.split("## 12h.", 1)[1].split("## 13.", 1)[0]
    for needle in (
        "all but the local model",  # updated 2026-12-10: the shortlist and the settings experiment have since been run
        "cannot call a real model",
        "First valid measurement on both datasets",  # the agent arm HAS been run: the text says what it showed, and what it did not
        "H1 failed in every run",
        "no local model ever run",
        "Run on 2026-11-30",  # the model shortlist, with its result
        "Run on 2026-12-01",  # the settings experiment, with its result
        'said "not run" until 2026-12-10',  # the old status is named, not erased
    ):
        assert needle in section, needle


def test_the_security_assessment_states_the_limits_of_the_redaction_and_the_tracing_door():
    text = (ROOT / "docs" / "SECURITY_ASSESSMENT.md").read_text(encoding="utf-8")
    for needle in (
        "Names and street addresses are not detected",
        "IBAN typed with a typo",
        "even with a local model",
        "Personal data TYPED into a question is hidden",
    ):
        assert needle in text, needle


# ---- the clean-up: a short README, an archive, and no document that points at code that is gone
def test_the_readme_is_short_and_points_to_the_full_documentation():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    # 150 lines until 2026-11-27. The author then asked for a README that maps every capstone criterion to where it is met, with a diagram
    # for each review topic; the long results table moved to docs/RESULTS.md to keep it readable. It must still be a few pages, not a book.
    # 260 until 2026-11-30. The author then asked for the README to carry the whole review: the six presentation points, the tools and where each is
    # used, the skills by sprint, how to run each evaluation and what each one found. It is long on purpose now, and split into three parts with a
    # "Find it fast" line, so a reviewer can still jump to what they need.
    assert len(text.splitlines()) <= 480, "the README has grown past what its three parts need"
    assert "docs/README_full.md" in text and "docs/SECURITY_ASSESSMENT.md" in text
    assert "Only two of the eleven pages use a language model" in text
    # The section "What is not done" was removed at the author's request on 2026-12-02; the limitations still say plainly what is missing
    limits = text.split("## Limitations", 1)[1].split("\n## ", 1)[0]
    # Until 2026-12-03 the limitation said "No real user has tested it"; then two real users tried the app
    # Until 2026-12-07 it said "Not deployed"; the app has run on Streamlit Community Cloud since 2026-12-04, as a demo
    assert (
        "Only two real users have tried it" in limits
        and "A demo deployment, not a production one" in limits
    )


def test_no_document_of_the_sprint_3_project_is_left_in_this_repository():
    """Removed by the author on 2026-12-01: the Sprint 3 task description, two test reports of the Sprint 3 app, and the archive
    with its README and reviews. They described another app and sat beside this one's documents."""
    for gone in (
        "135.md",
        "docs/README_sprint3.md",
        "docs/archive",
        "docs/feature_test_2026-11-04.md",
        "docs/security_test_2026-11-04.md",
    ):
        assert not (ROOT / gone).exists(), gone
    for doc in DOCS:
        assert "docs/archive" not in doc.read_text(encoding="utf-8") or doc.name in (
            "SIMULATION_AND_TESTING_LOG.md",
            "CHANGES_FROM_SPRINT3.md",
        ), doc.name  # only the two histories may still name it


def test_the_full_documentation_says_the_sales_assistant_was_removed():
    text = FULL.read_text(encoding="utf-8")
    assert "removed from this app" in text and "not demonstrated here" in text


GONE = (
    "app/tools.py", "app/service.py", "app/catalog.py", "app/prompts.py", "app/middleware.py",
    "app/analytics.py", "app/agents", "views/ask.py", "views/admin.py", "views/overview.py",
    "views/guide.py", "views/metric_catalog.py", "evaluation/golden_set.py", "evaluation/judge.py",
    "evaluation/run_evaluation.py", "seed_mini.py", "insighthub.duckdb", "metric_catalog.md",
)  # fmt: skip


@pytest.mark.parametrize(
    "document", [d for d in DOCS if d.name != "CHANGES_FROM_SPRINT3.md"], ids=lambda p: p.name
)
def test_no_document_describes_removed_code_as_if_it_still_existed(document):
    """CHANGES_FROM_SPRINT3.md lists the removed files on purpose; every other document must not mention them."""
    text = document.read_text(encoding="utf-8")
    found = [name for name in GONE if name in text]
    assert found == [], f"{document.name} still mentions removed files: {found}"
