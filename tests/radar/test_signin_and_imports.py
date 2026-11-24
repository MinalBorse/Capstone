# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Two checks that were MISSING when the clean-up removed a setting that the sign-in page still imported (nobody could sign in).

  * The sign-in page is run for real, and a person can sign in through its form. (Every other page test starts already signed in, so
    this page was never loaded by any test. A browser run of the real app found the crash; these tests make sure it cannot come back.)
  * Every name that any file imports from the project's own code really exists (a dangling import fails here, before a person sees it).
"""

import ast
import importlib
import importlib.util
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import memory

ROOT = Path(__file__).resolve().parents[2]
APP = str(ROOT / "streamlit_app.py")


def test_the_sign_in_page_draws_and_shows_the_tagline_without_an_error():
    memory.create_user("sam", "Sam", "secret12345", "admin")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert [t.label for t in at.text_input] == ["Username", "Password"]
    assert any("Sign in" in b.label for b in at.button)
    assert "A person approves every action" in " ".join(m.value for m in at.markdown)


def test_a_person_can_sign_in_through_the_form_and_a_wrong_password_is_refused():
    memory.create_user("sam", "Sam", "secret12345", "admin")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_input[0].set_value("sam")
    at.text_input[1].set_value("wrong-password")
    at.button[0].click().run()
    assert not at.exception and any("Wrong username or password" in e.value for e in at.error)
    assert "user_id" not in at.session_state
    at.text_input[1].set_value("secret12345")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.session_state["user_id"] == "sam"
    assert "Alerts" in " ".join(m.value for m in at.markdown)  # the landing page after signing in


def project_files():
    for folder in ("app", "radar", "views", "evaluation", "datasets", "tests"):
        yield from (ROOT / folder).rglob("*.py")
    yield ROOT / "streamlit_app.py"


@pytest.mark.parametrize("path", sorted(project_files()), ids=lambda p: str(p.relative_to(ROOT)))
def test_every_name_a_file_imports_from_the_project_exists(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    missing = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
            continue
        if node.module.split(".")[0] not in ("app", "radar", "evaluation", "datasets"):
            continue
        module = importlib.import_module(node.module)
        for alias in node.names:
            if (
                alias.name != "*"
                and not hasattr(module, alias.name)
                and importlib.util.find_spec(f"{node.module}.{alias.name}") is None
            ):
                missing.append(f"{node.module}.{alias.name}")
    assert missing == [], f"{path.name} imports names that do not exist: {missing}"
