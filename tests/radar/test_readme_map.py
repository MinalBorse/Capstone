# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The README maps every capstone criterion and every review topic to where it is met, with a diagram for each topic, and every link in it points at something real."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
CRITERIA = (
    ("Completeness and functionality", "20%"),
    ("User interface and interaction", "13%"),
    ("Clear explanation of purpose, implementation and impact", "7%"),
    ("Frameworks and tools", "13%"),
    ("Best practices", "13%"),
    ("Evals", "13%"),
    ("Security, privacy and quality", "13%"),
    ("Showcase submission (optional)", "7%"),
)
TOPICS = (
    "AI evaluations",
    "Agentic workflows",
    "AI safeguards",
    "LLM observability",
    "Deployment",
    "Agentic coding techniques",
)


def test_the_readme_opens_with_one_paragraph_that_says_the_goal_the_problem_and_how_it_works():
    paragraph = README.split("## In one paragraph", 1)[1].split("\n\n", 2)[1]
    assert (
        "noticed too late" in paragraph
        and "watches the factory data every day" in paragraph
        and "a person approves everything" in paragraph
    )
    assert len(paragraph.split()) <= 140  # one paragraph, not a page


@pytest.mark.parametrize("criterion,weight", CRITERIA, ids=[c for c, _ in CRITERIA])
def test_every_scoring_criterion_has_a_row_with_its_weight_and_a_place_to_look(criterion, weight):
    row = next((line for line in README.splitlines() if line.startswith(f"| {criterion} |")), None)
    assert row, f"no row for '{criterion}'"
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert (
        cells[1] == weight and len(cells) == 4 and "](" in cells[3]
    )  # the weight of the brief, and a link to the evidence


@pytest.mark.parametrize("number,topic", list(enumerate(TOPICS, start=1)), ids=TOPICS)
def test_every_review_topic_has_its_own_section_and_a_diagram(number, topic):
    start = README.index(f"### {number}. {topic}")
    section = README[
        start : README.index("\n### ", start + 5)
        if "\n### " in README[start + 5 :]
        else README.index("\n## ", start)
    ]
    assert "```mermaid" in section or topic == "Agentic coding techniques", (
        topic
    )  # the coding topic is told in words
    assert "](" in section or topic == "Agentic coding techniques"


def test_what_is_not_done_is_said_in_the_heading_of_its_topic_and_not_hidden():
    assert (
        "### 5. Deployment · not deployed" in README and "**It is not hosted anywhere.**" in README
    )
    assert "**Not uploaded yet.**" in README
    assert "traces not yet seen by the author" in README


def test_the_presentation_has_the_six_points_of_the_brief():
    part = README.split("## The presentation in six points", 1)[1].split("\n## ", 1)[0]
    for number, word in enumerate(
        ("The problem", "The solution", "The data", "Evaluation", "Challenges", "What is next"),
        start=1,
    ):
        assert f"{number}. **{word}.**" in part, word


@pytest.mark.parametrize("document", ["README.md", "docs/RESULTS.md", "docs/EVALUATION_REVIEW.md"])
def test_every_link_to_a_file_points_at_something_that_exists(document):
    path = ROOT / document
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
        if target.startswith(("http", "mailto")):
            continue
        assert (path.parent / target).exists(), (
            f"{document} links to '{target}', which does not exist"
        )


def test_every_link_inside_the_readme_points_at_a_heading_that_exists():
    def anchor(heading: str) -> str:
        return re.sub(r"[^a-z0-9 -]", "", heading.lower()).strip().replace(" ", "-")

    anchors = {anchor(line.lstrip("# ")) for line in README.splitlines() if line.startswith("#")}
    for target in re.findall(r"\]\(#([^)]+)\)", README):
        assert target in anchors, f"the README links to #{target}, and no heading makes that anchor"


def test_the_long_results_table_moved_to_its_own_document_unchanged_in_content():
    results = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    assert (
        "## What was measured" in results and results.count("\n| ") > 30
    )  # the whole table is there
    assert "docs/RESULTS.md" in README and "## The results in short" in README


# ---------------------------------------------------------------- the two review topics that were only words: the agent guide and deployment
def test_the_agent_guide_names_real_commands_real_files_and_the_rules_the_project_was_built_by():
    guide = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for command in (
        "uv run pytest tests -n 4",
        "uv run ruff check .",
        "evaluation/scrub_paths.py --check",
    ):
        assert command in guide, command
    for rule in (
        "write the pass marks first",
        "A mark is never changed after a result is seen",
        "No test calls a real model",
        "The whole suite passes",
        "look at the real page in a browser",
        "Your own mistakes are findings too",
    ):
        assert rule in guide, rule
    for named in re.findall(
        r"`((?:tests|evaluation|radar|app|views|docs|datasets)/[A-Za-z0-9_/.]+\.(?:py|md))`", guide
    ):
        assert (ROOT / named).exists(), f"AGENTS.md names '{named}', which does not exist"
    assert (
        "### 6. Agentic coding techniques · written up in AGENTS.md" in README
        and "](AGENTS.md)" in README
    )


def test_the_deployment_page_says_plainly_that_the_app_is_not_hosted_and_what_happens_on_a_failure():
    page = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert (
        "**Status: the app is not hosted anywhere.**" in page
        and "Not done, and not claimed" in page
    )
    for heading in (
        "## Where it runs",
        "## Configuration and secrets",
        "## Releasing an update",
        "## What happens when something fails",
        "## What a hosted version would still need",
    ):
        assert heading in page, heading
    assert page.count("\n| ") >= 9 and "It is sent once" in page  # a row for every kind of failure
    assert (
        "docs/DEPLOYMENT.md" in README and "### 5. Deployment · not deployed" in README
    )  # the README still says it is not deployed


@pytest.mark.parametrize("document", ["AGENTS.md", "docs/DEPLOYMENT.md"])
def test_the_two_new_documents_link_only_to_things_that_exist(document):
    path = ROOT / document
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
        if not target.startswith(("http", "mailto")):
            assert (path.parent / target).exists(), (
                f"{document} links to '{target}', which does not exist"
            )
