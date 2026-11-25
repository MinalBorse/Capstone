# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The Risk Radar pages: each starts, each checks who may be there, and the key interactions work."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from radar import store

ROOT = Path(__file__).resolve().parents[2]
PAGES = [
    "alerts",
    "ask",
    "delivery",
    "purchasing",
    "planning",
    "upload",
    "approvals",
    "admin",
    "help",
]


def run_page(name: str, user_id: str, state: dict | None = None) -> AppTest:
    at = AppTest.from_file(str(ROOT / "views" / f"radar_{name}.py"), default_timeout=30)
    at.session_state["user_id"] = user_id
    for key, value in (state or {}).items():
        at.session_state[key] = value
    return at.run()


def make_user(
    user_id: str, role: str = "manager", department: str | None = None, radar_role: str = "analyst"
) -> None:
    memory.create_user(user_id, user_id.title(), "secret12345", role)
    if department:
        store.set_profile(user_id, department, radar_role)


def text_of(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_starts_for_an_admin_without_an_error(page):
    make_user("root", "admin")
    at = run_page(page, "root")
    assert not at.exception, at.exception


def test_a_user_without_a_department_is_asked_to_contact_an_admin():
    make_user("newbie")
    for page in ("alerts", "ask", "purchasing"):
        at = run_page(page, "newbie")
        assert not at.exception and any("no department" in info.value for info in at.info), page


def test_the_admin_page_is_closed_to_everyone_else_even_by_typing_its_address():
    make_user("buyer", "manager", "Purchasing", "steward")
    at = run_page("admin", "buyer")
    assert not at.exception and any("for admins" in e.value for e in at.error)
    assert not at.dataframe  # nothing about other people was drawn


def test_a_department_only_gets_its_own_desk_and_is_told_why_otherwise():
    make_user("buyer", "manager", "Purchasing", "steward")
    make_user("planner", "manager", "Logistics", "steward")
    assert (
        "Purchasing desk" in text_of(run_page("purchasing", "buyer"))
        and not run_page("purchasing", "buyer").exception
    )
    assert any(
        "Purchasing department" in i.value for i in run_page("purchasing", "planner").info
    )  # a Logistics user: told, not shown
    assert any("Logistics department" in i.value for i in run_page("planning", "buyer").info)
    planning = run_page("planning", "planner")
    assert not planning.exception and any(b.label == "Calculate" for b in planning.button)


def test_the_upload_page_shows_an_uploader_to_purchasing_only():
    make_user("buyer", "manager", "Purchasing", "steward")
    make_user("lena", "manager", "Logistics", "analyst")
    assert len(run_page("upload", "buyer").get("file_uploader")) == 1
    at = run_page("upload", "lena")
    assert not at.exception and any("Purchasing department" in i.value for i in at.info)


def test_an_answer_shows_its_steps_and_the_feedback_buttons():
    make_user("fb", "admin")
    chat = [
        {"role": "user", "content": "How is V04?"},
        {
            "role": "assistant",
            "content": "47% on time.",
            "elapsed_s": 3.2,
            "tokens": 1200,
            "cost_usd": 0.0004,
            "steps": [
                {
                    "tool": "get_vendor_scorecard",
                    "args": {"vendor_id": "V04"},
                    "result": "Vendor V04 ...",
                }
            ],
        },
    ]
    at = run_page("ask", "fb", {"radar_thread": "thread-1", "radar_chat": chat})
    assert not at.exception, at.exception
    assert any("How I got this answer (1 step)" in e.label for e in at.expander)
    helpful = [b for b in at.button if b.label == "Helpful"]
    assert len(helpful) == 1
    helpful[0].click().run()
    assert (
        store.feedback_summary() == {"up": 1, "down": 0}
        and store.list_feedback()[0]["question"] == "How is V04?"
    )


def test_the_admin_can_assign_a_department_and_a_role():
    make_user("root", "admin")
    make_user("newbie")
    at = run_page("admin", "root")
    assert not at.exception and at.dataframe  # the people table and the tool matrix are drawn
    at.selectbox(key="radar_assign_user").select("newbie")
    at.selectbox(key="radar_assign_department").select("Logistics")
    at.selectbox(key="radar_assign_role").select("steward")
    [b for b in at.button if b.label == "Save department and role"][0].click().run()
    assert store.get_profile("newbie") == {"department": "Logistics", "role": "steward"}
    assert any(e["action"] == "profile set" for e in store.audit_events())


def test_the_tool_matrix_on_the_admin_page_matches_the_real_department_tool_sets():
    from radar.departments import ALL_TOOLS, TOOLS_BY_DEPARTMENT

    make_user("root", "admin")
    at = run_page("admin", "root")
    matrix = next(
        d.value for d in at.dataframe if "Tool" in d.value.columns
    )  # the table with a Tool column
    assert len(matrix) == len(ALL_TOOLS) == 18
    for department, tools in TOOLS_BY_DEPARTMENT.items():
        offered = set(matrix.loc[matrix[department] == "Yes", "Tool"])
        assert offered == tools, department
