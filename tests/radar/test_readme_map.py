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
    # Until 2026-12-07 the heading said "not deployed"; the app has run on Streamlit Community Cloud since 2026-12-04.
    assert (
        "### 5. Deployment · deployed on Streamlit Community Cloud" in README
        and "**A demo, not production:**" in README
        and "https://erpmanager.streamlit.app" in README
    )
    # Until 2026-11-30 the heading said "traces not yet seen by the author". She then switched tracing on and opened them.
    assert (
        "### 4. LLM observability · done, traces seen in LangSmith" in README
        and "The team's traces were seen too" in README
    )
    # The showcase was planned for after the review (2026-11-30); the author submitted it on 2026-12-04.
    assert "**Planned for after the review.**" not in README


SHOWCASE_URL = "https://showcase.turingcollege.com/project/a0fc5a25-1bc6-435c-a0d9-6528a1ddee3e"


def test_the_showcase_link_is_on_the_second_line_in_the_criteria_and_in_the_full_documentation():
    # Submitted on 2026-12-04. The criteria table promised the link on the second line of the README.
    lines = README.splitlines()
    assert lines[0].startswith("# AI ERP Manager") and SHOWCASE_URL in lines[1]
    row = next(line for line in lines if line.startswith("| Showcase submission (optional)"))
    assert "**Submitted on 2026-12-04.**" in row and SHOWCASE_URL in row
    full = (ROOT / "docs" / "README_full.md").read_text(encoding="utf-8")
    assert SHOWCASE_URL in full and "add your showcase.turingcollege.com link here" not in full


def test_the_points_of_the_presentation_are_the_first_part_of_the_readme_in_the_order_of_the_brief():
    # Six points until 2026-12-02. The author then moved "What is next" to the very end of the README, so Part 1 has five.
    points = (
        "## 1. The problem",
        "## 2. The solution",
        "## 3. The data",
        "## 4. Evaluation",
        "## 5. Challenges",
    )
    places = [README.index(point) for point in points]
    assert (
        places == sorted(places)
        and README.index("# Part 1. The project in five points") < places[0]
    )
    assert (
        places[-1]
        < README.index("# Part 2. Against the capstone brief")
        < README.index("# Part 3. Use it")
    )
    problem = README[places[0] : places[1]]
    assert (
        "**What:**" in problem
        and "**Who it is for:**" in problem
        and "**Why it matters:**" in problem
    )  # the three questions of the brief's first point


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
        "**Status: a demo deployment on Streamlit Community Cloud,**" in page
        and "https://erpmanager.streamlit.app" in page
        and "Not done, and not claimed" in page
        and "Streamlit's Secrets box" in page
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
        "docs/DEPLOYMENT.md" in README
        and "### 5. Deployment · deployed on Streamlit Community Cloud" in README
    )  # deployed on 2026-12-04; the README said "not deployed" until 2026-12-07


@pytest.mark.parametrize("document", ["AGENTS.md", "docs/DEPLOYMENT.md"])
def test_the_two_new_documents_link_only_to_things_that_exist(document):
    path = ROOT / document
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
        if not target.startswith(("http", "mailto")):
            assert (path.parent / target).exists(), (
                f"{document} links to '{target}', which does not exist"
            )


# ---------------------------------------------------------------- what the README gained on 2026-11-30: where each tool is used, the skills by sprint, how to run and what was fixed
def rows_under(heading: str) -> list[list[str]]:
    part = README.split(heading, 1)[1].split("\n#", 1)[0]
    rows = [
        line for line in part.splitlines() if line.startswith("| ") and not line.startswith("|---")
    ]
    return [
        [cell.strip() for cell in row.strip("|").split("|")] for row in rows[1:]
    ]  # without the header row


def test_every_tool_is_named_with_what_it_is_used_for_and_a_file_that_exists():
    rows = rows_under("### The tools, and where each one is used")
    names = " ".join(row[0] for row in rows)
    for tool in (
        "LangChain",
        "LangGraph",
        "OpenRouter",
        "Streamlit",
        "DuckDB",
        "SQLite",
        "ChromaDB",
        "DeepEval",
        "LangSmith",
        "Playwright",
    ):
        assert tool in names, tool
    assert all(len(row) == 3 and row[1] and "](" in row[2] for row in rows)


def test_the_skills_are_listed_by_sprint_each_with_a_place_in_the_project():
    rows = rows_under("## Skills from the course, sprint by sprint")
    sprints = {row[0].replace("*", "").split()[0] for row in rows}
    assert sprints == {"1", "2", "3", "Capstone"} and len(rows) >= 18
    assert all(len(row) == 3 and row[1] and row[2] for row in rows)
    assert (
        sum("](" in row[2] for row in rows) >= len(rows) - 2
    )  # nearly every skill points at a file


def test_every_command_in_the_how_to_run_table_names_a_file_that_exists():
    rows = rows_under("### How to run each one")
    assert len(rows) >= 12 and {row[2] for row in rows} <= {
        "free",
        "a few cents",
        "cents to a dollar",
        "free (downloads the model once)",
    }
    scripts = re.findall(r"(evaluation/run_[a-z_]+\.py)", " ".join(row[1] for row in rows))
    assert len(set(scripts)) >= 10
    for script in scripts:
        assert (ROOT / script).exists(), script


def test_the_readme_says_what_each_kind_of_test_found_and_how_it_was_fixed():
    rows = rows_under("### What the tests found, and what I fixed")
    assert len(rows) >= 8 and all(len(row) == 3 and all(row) for row in rows)
    found = " ".join(row[1] for row in rows)
    assert (
        "crash" in found and "sent twice" in found and "one letter per line" in found
    )  # app faults ...
    assert (
        "wrong factory" in found and "counted as a success" in found
    )  # ... and faults of the test setups, side by side


def test_the_readme_has_its_lessons_its_limits_and_the_models_it_uses():
    for heading in (
        "## What I learned",
        "## Limitations",
        "## What changed most recently",
        "### The models",
        "## 3. The data",
    ):
        assert heading in README, heading
    limits = README.split("## Limitations", 1)[1].split("\n## ", 1)[0]
    assert (
        "Made-up data only" in limits
        and "A demo deployment, not a production one" in limits
        # until 2026-12-03: "No real user has tested it"; then two real users tried the app
        and "Only two real users have tried it" in limits
    )
    data = README.split("## 3. The data", 1)[1].split("\n## ", 1)[0]
    assert "planted on purpose" in data and "judged once" in data and "read-only" in data


def test_the_readme_opens_with_its_title_and_paragraph_and_ends_with_what_is_next():
    """The author's choice of 2026-12-02: "What is next" is the last section, and the "Notes" list is gone (its points are said in the
    data section, the criteria table and the CHANGELOG). Until then the README ended with four notes."""
    # Since 2026-12-04 the showcase link sits on the second line, as the criteria table promised.
    assert README.startswith(
        "# AI ERP Manager: a risk radar for an e-bike component maker\n**Showcase:** ["
    )
    assert "(submitted 2026-12-04)\n\n## In one paragraph" in README
    last = README.split("\n## What is next\n", 1)[1]
    # Six items until 2026-12-07; the author then kept two: real data, and a company's own KPIs with a direct ERP connection.
    assert "\n## " not in last and "Real data" in last and "direct ERP connection" in last
    assert last.count("\n1. ") == 1 and "\n2. " in last and "\n3. " not in last
    assert "## Notes" not in README and "## 6. What is next" not in README
    assert "](#what-is-next)" in README and "made-up" in README.split("## 3. The data", 1)[1][:400]


def test_the_page_table_does_not_mark_every_page_with_ai_or_not():
    """The author's choice of 2026-12-02: no "Uses AI?" column. Where AI matters it is said once, in words."""
    rows = rows_under("### What you can do")
    assert len(rows) == 11 and all(len(row) == 2 for row in rows)
    assert (
        "Uses AI?" not in README and "Only two of the eleven pages use a language model" in README
    )


def test_what_changed_most_recently_is_a_short_pointer_to_the_changelog():
    """The author's choice of 2026-12-02: one paragraph on what the CHANGELOG holds, not a list of changes."""
    part = README.split("## What changed most recently", 1)[1].split("\n## ", 1)[0]
    assert "[CHANGELOG.md](CHANGELOG.md)" in part and "\n- " not in part and len(part.split()) <= 80


def test_the_worst_case_attack_run_does_not_print_tracebacks_that_look_like_failures():
    runner = (ROOT / "evaluation" / "run_redteam_team.py").read_text(encoding="utf-8")
    assert (
        'logging.getLogger("radar.team").setLevel(logging.CRITICAL)' in runner
        and "the limit doing its job" in runner
    )
