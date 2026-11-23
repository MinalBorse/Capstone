# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""A smoke test: the Risk Radar page starts without an error for an admin, and tells a new user to ask for a department."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import memory


def _run_page(user_id):
    page = Path(__file__).resolve().parents[2] / "views" / "radar.py"  # absolute path to the page
    at = AppTest.from_file(str(page), default_timeout=30)
    at.session_state["user_id"] = user_id
    return at.run()


def test_admin_sees_the_page_with_four_tabs():
    memory.create_user("root", "Root Admin", "secret12345", "admin")
    at = _run_page("root")
    assert not at.exception
    assert len(at.tabs) == 4


def test_a_user_without_a_department_is_asked_to_contact_an_admin():
    memory.create_user("newbie", "New Person", "secret12345", "manager")
    at = _run_page("newbie")
    assert not at.exception
    assert any("no department" in info.value for info in at.info)
