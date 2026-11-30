# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Reusable skills for a coding agent, and one prepared task (2026-11-30). The files are instructions, so the tests check two things:
that an agent can load them (the format of the standard), and that the documents never claim more than happened.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md"))
STANDARD_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}  # the fields of the open Agent Skills standard
TASK = (ROOT / "docs" / "AGENT_TASK.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), (
        f"{path}: the header must start on the first line, or the whole file is read as instructions"
    )
    header = text.split("---\n", 2)[1]
    return {
        line.split(":", 1)[0].strip(): line.split(":", 1)[1].strip()
        for line in header.splitlines()
        if ":" in line
    }


def test_there_are_three_skills_each_in_its_own_folder():
    assert [path.parent.name for path in SKILLS] == [
        "check-change",
        "new-evaluation",
        "record-finding",
    ]


@pytest.mark.parametrize("path", SKILLS, ids=lambda p: p.parent.name)
def test_every_skill_has_a_header_an_agent_can_read_and_only_standard_fields(path):
    fields = front_matter(path)
    assert set(fields) <= STANDARD_FIELDS and fields["name"] == path.parent.name
    assert (
        60 <= len(fields["description"]) <= 1024 and "Use " in fields["description"]
    )  # it says WHEN to use it: that is how an agent picks a skill
    assert (
        len(path.read_text(encoding="utf-8").splitlines()) <= 60
    )  # a skill stays in the agent's context: short on purpose


def test_no_skill_takes_a_name_that_means_something_else_to_the_agent():
    """A project skill named 'verify' would replace the agent's own built-in one, which does something different; 'synced' and 'anthropic-skills' are reserved."""
    names = {path.parent.name for path in SKILLS}
    assert not names & {"verify", "simplify", "synced", "anthropic-skills", "code-review", "review"}


def test_the_check_skill_runs_the_same_commands_as_the_automatic_run_and_names_only_files_that_exist():
    check = (ROOT / ".claude" / "skills" / "check-change" / "SKILL.md").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    for command in (
        "uv run ruff check .",
        "uv run python evaluation/scrub_paths.py --check",
        "uv run pytest tests -n 4",
    ):
        assert command in check and command in workflow, command
    assert "look at the real page" in check and "what was NOT checked" in check
    for path in SKILLS:
        for named in re.findall(
            r"`((?:evaluation|docs|tests|radar|views|app)/[A-Za-z0-9_/.]+\.(?:py|md))`",
            path.read_text(encoding="utf-8"),
        ):
            assert (ROOT / named).exists(), (
                f"{path.parent.name} names '{named}', which does not exist"
            )


def test_the_evaluation_skill_keeps_the_projects_two_hardest_rules():
    text = (ROOT / ".claude" / "skills" / "new-evaluation" / "SKILL.md").read_text(encoding="utf-8")
    assert (
        "Write the pass marks before any other code" in text
        and "Never change a mark after a result is seen" in text
    )
    assert "test the judge too" in text and "read the failing answers" in text


def test_a_coding_agent_is_pointed_to_the_rules_and_the_skills():
    pointer = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert (
        "[AGENTS.md](AGENTS.md)" in pointer and len(pointer.splitlines()) <= 20
    )  # a pointer, not a second copy of the rules
    for path in SKILLS:
        assert f"`{path.parent.name}`" in pointer
    assert ".claude/skills" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def test_the_task_page_never_claims_a_run_that_did_not_happen():
    """The page starts as NOT RUN YET with an empty record. It may say it was run only when no answer is left empty."""
    empty = TASK.count("(to fill in)")
    if "**Status: NOT RUN YET.**" in TASK:
        assert empty == 11  # every answer of the record is still open
        assert (
            "prepared for a coding agent and not run yet" in README
        )  # and the README says the same
    else:
        assert re.search(r"\*\*Status: RUN ON \d{4}-\d{2}-\d{2}", TASK), (
            "the status line must say NOT RUN YET or RUN ON a date"
        )
        assert empty == 0, "the page says the task was run, but part of the record is still empty"
        assert (
            "not run yet"
            not in README.split("### 6. Agentic coding techniques", 1)[1].split("\n## ", 1)[0]
        )


def test_the_task_is_small_names_real_files_and_asks_for_the_rules_to_be_followed():
    task = TASK.split("## The task", 1)[1].split("## How to run it", 1)[0]
    for needed in (
        "Follow AGENTS.md",
        "tell me your plan",
        "`check-change`",
        "`record-finding`",
        "Do not change a pass mark",
        "A guest must still not be able to open the Admin page",
    ):
        assert needed in task, needed
    for named in re.findall(r"`((?:radar|views|tests)/[A-Za-z0-9_/.]+\.py)`", task):
        assert (ROOT / named).exists(), named
    for target in re.findall(r"\]\((\.\./[^)#]+)\)", TASK):
        assert (ROOT / "docs" / target).resolve().exists(), target
