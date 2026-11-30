# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The automatic test run (2026-11-30, .github/workflows/tests.yml): on every push GitHub installs the project on a fresh machine and runs the same
checks a person runs by hand. These tests keep the file and the documents saying the same thing.
"""

import inspect
import re
from pathlib import Path

from radar import delivery

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
COMMANDS = re.findall(r"^\s+run: (.+)$", WORKFLOW, flags=re.M)


def test_the_automatic_run_starts_on_every_push_and_every_pull_request():
    triggers = WORKFLOW.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert (
        "  push:" in triggers
        and "  pull_request:" in triggers
        and "  workflow_dispatch:" in triggers
    )
    assert "runs-on: ubuntu-latest" in WORKFLOW and "timeout-minutes:" in WORKFLOW


def test_it_runs_the_same_checks_in_the_same_order_as_a_person_does_by_hand():
    assert (
        COMMANDS
        == [
            "uv sync --locked",  # exactly the packages of uv.lock: a lock file that does not fit pyproject.toml fails the run
            "uv run python datasets/ebike/generate.py",
            "uv run ruff check .",
            "uv run python evaluation/scrub_paths.py --check",
            "uv run pytest tests -n 4",
        ]
    )
    by_hand = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for command in COMMANDS[1:]:
        assert command in by_hand, f"AGENTS.md does not list '{command}'"
    for script in re.findall(r"python (\S+\.py)", " ".join(COMMANDS)):
        assert (ROOT / script).exists(), script


def test_it_needs_no_secret_and_can_only_read_the_repository():
    """No test calls a real model, so there is no key to store at GitHub. That is the point of the scripted stand-ins."""
    assert "secrets." not in WORKFLOW and "OPENROUTER" not in WORKFLOW and "API_KEY" not in WORKFLOW
    assert re.search(r"^permissions:\n  contents: read", WORKFLOW, flags=re.M)
    assert "RADAR_BROWSER_TESTS" not in WORKFLOW  # the browser tests stay off: they need a browser


def test_the_documents_say_that_the_tests_run_automatically_and_what_that_does_not_do():
    deployment = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert (
        "run automatically on every push" in deployment
        and ".github/workflows/tests.yml" in deployment
    )
    assert "There is no automatic pipeline" not in deployment
    assert "It does not release anything" in deployment  # a test run is not a deployment
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert ".github/workflows/tests.yml" in readme and "on every push" in readme
    assert ".github/workflows/tests.yml" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def test_the_three_findings_of_the_pinned_code_check_stay_fixed():
    """Found by rehearsing the automatic run with the code checker pinned in uv.lock: three function calls in argument defaults in radar/delivery.py.
    A newer checker did not report them, so they had gone unnoticed. The default is now one shared object."""
    for function in (delivery.supplier_lines, delivery.customer_lines, delivery.lines_for):
        assert inspect.signature(function).parameters["definition"].default is delivery.STANDARD
    assert delivery.Definition() == delivery.STANDARD
    assert "= Definition()) ->" not in (ROOT / "radar" / "delivery.py").read_text(encoding="utf-8")
