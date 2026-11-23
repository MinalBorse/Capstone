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


def test_admin_sees_the_page_with_six_tabs():
    memory.create_user("root", "Root Admin", "secret12345", "admin")
    at = _run_page("root")
    assert not at.exception
    assert len(at.tabs) == 6


def test_a_user_without_a_department_is_asked_to_contact_an_admin():
    memory.create_user("newbie", "New Person", "secret12345", "manager")
    at = _run_page("newbie")
    assert not at.exception
    assert any("no department" in info.value for info in at.info)


def test_a_purchasing_user_gets_the_upload_tab_and_a_logistics_user_is_told_it_is_not_for_them():
    from radar import store

    memory.create_user("buyer", "Buyer", "secret12345", "manager")
    store.set_profile("buyer", "Purchasing", "steward")
    assert not _run_page("buyer").exception and len(_run_page("buyer").get("file_uploader")) == 1
    memory.create_user("lena", "Lena", "secret12345", "manager")
    store.set_profile("lena", "Logistics", "analyst")
    at = _run_page("lena")
    assert not at.exception and any("Purchasing department" in info.value for info in at.info)


def test_the_desks_tab_shows_each_department_its_own_desk():
    from radar import store

    for user_id, department, expected in (
        ("buyer", "Purchasing", "Purchasing desk"),
        ("planner", "Logistics", "Planning desk: what if a vendor is late?"),
    ):
        memory.create_user(user_id, user_id.title(), "secret12345", "manager")
        store.set_profile(user_id, department, "steward")
        at = _run_page(user_id)
        assert not at.exception, at.exception
        headers = [s.value for s in at.subheader]
        assert expected in headers
        assert ("Purchasing desk" in headers) == (
            department == "Purchasing"
        )  # a department sees only its own desk
    memory.create_user("root2", "Root Two", "secret12345", "admin")
    assert {"Purchasing desk", "Planning desk: what if a vendor is late?"} <= {
        s.value for s in _run_page("root2").subheader
    }


def test_an_answer_shows_its_steps_and_the_feedback_buttons():
    memory.create_user("fb", "Fb", "secret12345", "admin")
    page = Path(__file__).resolve().parents[2] / "views" / "radar.py"
    at = AppTest.from_file(str(page), default_timeout=30)
    at.session_state["user_id"] = "fb"
    at.session_state["radar_thread"] = "thread-1"
    at.session_state["radar_chat"] = [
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
    at.run()
    assert not at.exception, at.exception
    assert any("How I got this answer (1 step)" in e.label for e in at.expander)
    helpful = [b for b in at.button if b.label == "Helpful"]
    assert len(helpful) == 1
    helpful[0].click().run()
    from radar import store

    assert (
        store.feedback_summary() == {"up": 1, "down": 0}
        and store.list_feedback()[0]["question"] == "How is V04?"
    )
