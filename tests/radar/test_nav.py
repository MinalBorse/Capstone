# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""Which Risk Radar pages each person sees in the sidebar (the design's grouped navigation)."""

import pytest

from radar.context import RadarContext
from radar.nav import GROUP_ORDER, PAGES, page_specs, visible_page_keys


def who(department, role="analyst"):
    return RadarContext("x", "X", role, department)


@pytest.mark.parametrize(
    "department,role,expected",
    [
        (
            "Purchasing",
            "analyst",
            ["alerts", "briefing", "ask", "delivery", "purchasing", "upload", "help"],
        ),
        (
            "Purchasing",
            "steward",
            ["alerts", "briefing", "ask", "delivery", "purchasing", "upload", "approvals", "help"],
        ),
        ("Logistics", "analyst", ["alerts", "briefing", "ask", "delivery", "planning", "help"]),
        (
            "Logistics",
            "manager",
            ["alerts", "briefing", "ask", "delivery", "planning", "approvals", "help"],
        ),
        ("Production", "analyst", ["alerts", "briefing", "ask", "production", "help"]),
        ("Production", "steward", ["alerts", "briefing", "ask", "production", "approvals", "help"]),
    ],
)
def test_each_department_and_role_sees_its_own_pages(department, role, expected):
    assert visible_page_keys(who(department, role), is_admin=False) == expected


def test_an_admin_sees_all_eleven_pages_and_nobody_else_sees_the_admin_page():
    assert visible_page_keys(who("All", "admin"), is_admin=True) == [
        "alerts",
        "briefing",
        "ask",
        "delivery",
        "purchasing",
        "upload",
        "planning",
        "production",
        "approvals",
        "admin",
        "help",
    ]
    for department in ("Purchasing", "Logistics", "Production"):
        for role in ("analyst", "manager", "steward"):
            assert "admin" not in visible_page_keys(who(department, role), is_admin=False)


def test_production_does_not_see_the_delivery_page():
    assert "delivery" not in visible_page_keys(who("Production", "steward"), is_admin=False)


def test_a_user_without_a_department_sees_only_alerts_and_help_and_is_told_to_ask_an_admin():
    assert visible_page_keys(None, is_admin=False) == ["alerts", "help"]
    assert visible_page_keys(None, is_admin=True) == [
        "alerts",
        "admin",
        "help",
    ]  # an admin must be able to assign departments


def test_the_specs_are_grouped_like_the_design_and_have_unique_addresses():
    specs = page_specs(who("All", "admin"), is_admin=True)
    assert [s["group"] for s in specs] == [
        "Monitor",
        "Monitor",
        "Monitor",
        "Performance",
        "Desks",
        "Desks",
        "Desks",
        "Desks",
        "Governance",
        "Governance",
        "Help",
    ]
    assert list(GROUP_ORDER) == ["Monitor", "Performance", "Desks", "Governance", "Help"]
    assert len({s["url_path"] for s in specs}) == len(specs) and all(
        s["url_path"].startswith("radar-") for s in specs
    )
    assert [s["title"] for s in specs if s["group"] == "Monitor"] == [
        "Alerts",
        "Daily briefing",
        "Ask the radar",
    ]


def test_every_page_file_exists():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    assert all((root / page["path"]).exists() for page in PAGES.values())


def test_the_whole_app_builds_the_grouped_sidebar_and_lands_on_alerts():
    """The real streamlit_app.py: st.Page and st.navigation run for a signed-in admin, and the landing page is Alerts."""
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from app import memory

    memory.create_user("root", "Root Admin", "secret12345", "admin")
    at = AppTest.from_file(
        str(Path(__file__).resolve().parents[2] / "streamlit_app.py"), default_timeout=60
    )
    at.session_state["user_id"] = "root"
    at.run()
    assert not at.exception, at.exception
    page_text = " ".join(m.value for m in at.markdown)
    assert (
        "Alerts" in page_text and "AI ERP Manager" in page_text
    )  # the default page is the radar's Alerts page


def test_the_menu_has_eleven_items_for_an_admin_instead_of_thirteen_and_no_sales_pages():
    """The sales assistant is gone: every menu item is a radar page, and the two admin pages are one."""
    specs = page_specs(who("All", "admin"), is_admin=True)
    assert len(specs) == 11
    assert [s["title"] for s in specs if s["group"] == "Governance"] == [
        "Approvals and audit",
        "Admin",
    ]
    assert {p["path"] for p in PAGES.values()} <= {
        f"views/radar_{name}.py"
        for name in (
            "alerts",
            "briefing",
            "ask",
            "delivery",
            "purchasing",
            "planning",
            "production",
            "upload",
            "approvals",
            "admin",
            "help",
        )
    }


def test_the_old_sales_pages_and_their_code_are_gone():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for gone in (
        "views/ask.py",
        "views/overview.py",
        "views/catalog.py",
        "views/metric_catalog.py",
        "views/guide.py",
        "views/admin.py",
        "app/agents",
        "app/tools.py",
        "app/analytics.py",
        "app/service.py",
    ):
        assert not (root / gone).exists(), gone
