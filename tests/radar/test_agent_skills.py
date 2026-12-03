# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Reusable skills for a coding agent (2026-11-30). The files are instructions, so the tests check that an agent can load them (the format
of the standard) and that they name only real files. The prepared task page (docs/AGENT_TASK.md) was removed at the author's request on
2026-12-03: it had never been run, and the review topic is covered by AGENTS.md and the skills.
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


def test_the_task_page_is_removed_and_nothing_points_to_it():
    """Removed 2026-12-03 at the author's request (it was never run). The README must not link to it or say a task is waiting."""
    assert not (ROOT / "docs" / "AGENT_TASK.md").exists()
    for doc in (README, (ROOT / "AGENTS.md").read_text(encoding="utf-8")):
        assert "AGENT_TASK.md" not in doc and "not run yet" not in doc.split("### 6. Agentic coding techniques", 1)[-1].split("\n## ", 1)[0]
