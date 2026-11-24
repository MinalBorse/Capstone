# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The app after the clean-up: one product, plain words, settings that work.

What is checked here
  * NO DEVELOPER WORDING on any page: no commands, file names or internal codes (CTS, VC, "bridge").
  * The menu is the radar's only: nine items for an admin instead of thirteen.
  * The Alerts page needs no date and no command: one button, then the alerts.
  * The merged Admin page has its five tabs and can add a person with a department in one step.
  * Four bugs found while cleaning up stay fixed:
      - the saved answer length reaches the radar (it used to be ignored)
      - signing out forgets the radar chat (it used to stay for the next person)
      - the explanation names the measure that was explained (it always said OTIF)
      - each answer's tokens and cost are written to the usage log (nothing was written)
"""

import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from app.context import UserContext
from radar import alert_check, delivery, store
from radar.alerts import Alert
from radar.context import RadarContext, context_for, radar_answer_style

ROOT = Path(__file__).resolve().parents[2]
PAGE_NAMES = [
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

# Words a buyer must never meet on a page: commands, file names and internal codes.
FORBIDDEN = [
    r"uv run",
    r"evaluation/",
    r"datasets/",
    r"\.py\b",
    r"\bpython\b",
    r"\bduckdb\b",
    r"Traceback",
    r"\bCTS\b",
    r"\bVC\b",
    r"\bbridge\b",
    r"within noise",
    r"\bThe agent\b",
    r"Replay",
]
ELEMENT_KINDS = [
    "markdown", "caption", "info", "warning", "error", "success", "subheader", "header", "title",
    "button", "selectbox", "radio", "number_input", "slider", "text_input", "date_input",
    "text_area", "toggle", "expander", "tab",
]  # fmt: skip


def run_page(name: str, user_id: str = "root") -> AppTest:
    at = AppTest.from_file(str(ROOT / "views" / f"radar_{name}.py"), default_timeout=60)
    at.session_state["user_id"] = user_id
    return at.run()


def everything_a_person_reads(at: AppTest) -> list[str]:
    """Every text on the page: paragraphs, messages, headings, button and field labels, tooltips, table headings."""
    texts = []
    for kind in ELEMENT_KINDS:
        for element in at.get(kind):
            for attribute in ("value", "label", "help"):
                value = getattr(element, attribute, None)
                if isinstance(value, str) and value:
                    texts.append(value)
    for frame in at.dataframe:  # the headings of every table (the cells are data, not wording)
        if isinstance(frame.value, pd.DataFrame):
            texts.extend(str(column) for column in frame.value.columns)
    return texts


def make_admin() -> None:
    memory.create_user("root", "Root", "secret12345", "admin")


def a_sample_alert() -> Alert:
    return Alert(
        alert_id="A1",
        alert_type="LEADTIME_DRIFT",
        entity="V04|R06",
        department="Purchasing",
        severity="urgent",
        first_detected="2026-04-19",
        message="Lead time of R06 from V04 rose by 4.8 days.",
        evidence={"recent_avg_days": 34.0, "history": [30, 31, 33]},
    )


# ---------------------------------------------------------------------------
# No developer wording
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("page", PAGE_NAMES)
def test_no_page_shows_developer_wording_or_internal_codes(page):
    make_admin()
    at = run_page(page)
    assert not at.exception, at.exception
    for text in everything_a_person_reads(at):
        for pattern in FORBIDDEN:
            assert not re.search(
                pattern, text, flags=re.IGNORECASE if pattern in (r"Replay",) else 0
            ), (
                page,
                pattern,
                text[:120],
            )


def test_the_alerts_page_has_no_developer_wording_with_alerts_either():
    make_admin()
    store.save_alerts([a_sample_alert()])
    at = run_page("alerts")
    assert not at.exception, at.exception
    texts = everything_a_person_reads(at)
    assert texts, "the page drew nothing"
    for text in texts:
        for pattern in FORBIDDEN:
            assert not re.search(pattern, text), (pattern, text[:120])


def test_the_delivery_page_speaks_plain_words_in_both_tabs():
    make_admin()
    at = run_page("delivery")
    assert not at.exception, at.exception
    page = " ".join(everything_a_person_reads(at))
    for plain in ("On time and in full", "On time", "In full"):
        assert plain in page
    assert "(CTS)" not in page and "(VC)" not in page


def test_the_delivery_tiles_say_the_target_once_and_explain_each_label():
    html = __import__("radar.ui", fromlist=["x"]).delivery_tiles_html(
        [
            {
                "label": "On time and in full",
                "help": "The share of lines on time and in full.",
                "rate": 0.9,
                "target": 0.95,
            },
            {"label": "On time", "rate": 0.92, "target": 0.95, "show_target": False},
        ]
    )
    assert html.count("target 95%") == 1  # the second tile does not repeat it
    assert "title='The share of lines on time and in full.'" in html
    assert html.count("rr-bar-target") == 2  # but every bar still has its tick


def test_the_delivery_first_screen_folds_the_deep_analysis_into_one_section():
    make_admin()
    at = run_page("delivery")
    labels = [e.label for e in at.expander]
    assert any(label.startswith("More analysis") for label in labels)
    assert len(at.get("caption")) <= 12  # was 7 per tab before: the page stays calm in both tabs


# ---------------------------------------------------------------------------
# The Alerts page: no date, no command
# ---------------------------------------------------------------------------
def test_the_first_visit_offers_one_plain_button_and_no_date_or_command():
    make_admin()
    at = run_page("alerts")
    assert not at.exception, at.exception
    assert [b.label for b in at.button] == ["Check the factory data"]
    assert not at.date_input  # the date moved to the Admin page
    assert any("No alerts yet" in i.value for i in at.info)


def test_the_button_runs_the_check_and_then_the_alerts_appear(monkeypatch):
    make_admin()

    def fake_checks(end):
        store.save_alerts([a_sample_alert()])
        memory.set_setting(alert_check.SETTING_KEY, end.isoformat())
        return 1, 1

    monkeypatch.setattr(alert_check, "run_checks", fake_checks)
    at = run_page("alerts")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert any("Check finished: 1 alerts found, 1 of them new." in s.value for s in at.success)
    assert any("Based on factory data up to 2026-04-30." in c.value for c in at.caption)
    picker = at.selectbox[0]
    assert picker.options[0].startswith(
        "Urgent · 2026-04-19 · Lead time of R06"
    )  # words, not an internal ID
    assert "A1" not in picker.options[0]


def test_the_evidence_is_a_table_not_raw_json():
    make_admin()
    store.save_alerts([a_sample_alert()])
    at = run_page("alerts")
    evidence = [d.value for d in at.dataframe if list(d.value.columns) == ["What", "Value"]]
    assert evidence and "recent avg days" in set(evidence[0]["What"])
    assert not at.json


def test_run_checks_remembers_how_far_it_went(monkeypatch):
    monkeypatch.setattr(alert_check.db, "load_tables", lambda path: {})
    monkeypatch.setattr(
        alert_check.simulator, "replay", lambda tables, start, end: [a_sample_alert()]
    )
    assert alert_check.checked_until() is None
    assert alert_check.run_checks(date(2026, 3, 1)) == (1, 1)
    assert alert_check.checked_until() == "2026-03-01"
    assert alert_check.run_checks(date(2026, 4, 30)) == (1, 0)  # the same alert is not new twice
    assert alert_check.checked_until() == "2026-04-30"


# ---------------------------------------------------------------------------
# Admin and Help
# ---------------------------------------------------------------------------
def test_the_admin_page_has_its_five_tabs():
    make_admin()
    at = run_page("admin")
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs] == [
        "People and roles",
        "AI model and cost",
        "Data and privacy",
        "Safety log",
        "Radar checks",
    ]


def test_an_admin_adds_a_person_with_a_department_in_one_step():
    make_admin()
    at = run_page("admin")
    at.text_input(key="new_user_id").set_value("Pia")
    at.text_input(key="new_user_name").set_value("Pia Planner")
    at.text_input(key="new_user_password").set_value("longenough1")
    at.selectbox(key="new_user_department").select("Logistics")
    at.selectbox(key="new_user_radar_role").select("steward")
    [b for b in at.button if b.label == "Add person"][0].click().run()
    assert not at.exception, at.exception
    assert memory.get_user("pia") is not None
    assert store.get_profile("pia") == {"department": "Logistics", "role": "steward"}
    assert any(e["action"] == "person added" for e in store.audit_events())


def test_a_weak_password_is_refused_and_nobody_is_created():
    make_admin()
    at = run_page("admin")
    at.text_input(key="new_user_id").set_value("sam")
    at.text_input(key="new_user_name").set_value("Sam")
    at.text_input(key="new_user_password").set_value("short")
    [b for b in at.button if b.label == "Add person"][0].click().run()
    assert at.error and memory.get_user("sam") is None and store.get_profile("sam") is None


def test_the_help_page_opens_for_a_person_without_a_department_and_quotes_the_live_definition():
    memory.create_user("newbie", "Newbie", "secret12345", "manager")
    at = run_page("help", "newbie")
    assert not at.exception, at.exception
    page = " ".join(m.value for m in at.markdown)
    assert delivery.Definition().describe(delivery.SUPPLIER) in page  # one source of truth
    assert "Nothing is sent until a person approves it" in page


# ---------------------------------------------------------------------------
# The whole app: one status row, one identity line
# ---------------------------------------------------------------------------
def test_the_sidebar_has_one_status_row_one_identity_line_and_no_old_tagline():
    make_admin()
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.session_state["user_id"] = "root"
    at.run()
    assert not at.exception, at.exception
    sidebar = (
        " ".join(m.value for m in at.sidebar.markdown)
        + " "
        + " ".join(c.value for c in at.sidebar.caption)
    )
    assert "Ask questions about your company data" not in sidebar  # the old tagline
    assert "Risk Radar:" not in sidebar  # the second identity line
    assert "InsightHub" not in sidebar.replace("ih-", "")
    assert "Factory data connected" in sidebar or "Factory data missing" in sidebar
    assert "All · admin" in sidebar  # department and role, once, in the user card


# ---------------------------------------------------------------------------
# Four bugs found while cleaning up
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "saved,expected",
    [
        ("detailed", "detailed"),
        ("concise", "short"),
        ("balanced", "short"),
        ("formal", "short"),
        ("", "short"),
    ],
)
def test_the_saved_answer_length_reaches_the_radar(saved, expected):
    assert radar_answer_style(saved) == expected


def test_context_for_uses_the_saved_answer_style_for_admins_and_assigned_people():
    admin = UserContext("root", "Root", "admin", "detailed")
    assert context_for(admin).answer_style == "detailed"
    store.set_profile("pia", "Logistics", "analyst")
    assert context_for(UserContext("pia", "Pia", "manager", "detailed")).answer_style == "detailed"
    assert context_for(UserContext("pia", "Pia", "manager", "balanced")).answer_style == "short"


def test_signing_out_forgets_the_radar_chat_and_the_file_review_but_keeps_nothing_personal():
    def app():
        import streamlit as st

        from app.ui.session import sign_in, sign_out

        st.session_state["radar_chat"] = [{"role": "user", "content": "private question"}]
        st.session_state["radar_thread"] = "t1"
        st.session_state["intake_review"] = {"rows": 3}
        st.session_state["unrelated"] = "kept"
        sign_in("maria")  # the next person signs in on the same screen
        st.session_state["after_sign_in"] = sorted(
            k for k in st.session_state if k.startswith(("radar_", "intake_"))
        )
        st.session_state["radar_chat"] = ["new chat"]
        sign_out()
        st.session_state["after_sign_out"] = sorted(
            k for k in st.session_state if k.startswith(("radar_", "intake_"))
        )
        st.session_state["user_gone"] = "user_id" not in st.session_state

    at = AppTest.from_function(app).run()
    assert not at.exception, at.exception
    assert at.session_state["after_sign_in"] == []
    assert at.session_state["after_sign_out"] == [] and at.session_state["user_gone"]
    assert at.session_state["unrelated"] == "kept"


def test_the_explanation_names_the_measure_that_was_explained():
    from radar import config, desk

    tables = desk.get_tables(str(config.EBIKE_DB_PATH))
    lines = delivery.lines_for(tables, delivery.SUPPLIER, "2026-09-30", delivery.Definition())
    before, after = delivery.default_periods("2026-09-30", 90)
    for measure, words in (
        ("otif", "On time and in full"),
        ("on_time", "On time"),
        ("in_full", "In full"),
    ):
        text = delivery.bridge(lines, before, after, measure).as_text()
        assert text.startswith(f"{words} "), (
            measure,
            text[:60],
        )  # the right measure, in plain words
        assert "OTIF" not in text  # the code word never reaches the reader


def test_each_answer_writes_its_tokens_and_cost_to_the_usage_log():
    from radar import service

    ctx = RadarContext("root", "Root", "admin", "All")
    memory.create_user("root", "Root", "secret12345", "admin")
    service._log_usage(ctx, "t1", {"tokens": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": None})
    assert memory.usage_totals() == []  # a run that reports no tokens is not recorded
    service._log_usage(
        ctx, "t1", {"tokens": 150, "tokens_in": 100, "tokens_out": 50, "cost_usd": 0.002}
    )
    [row] = memory.usage_totals()
    assert row[0] == "root" and row[1] == 1 and row[2] == 100 and row[3] == 50 and row[4] == 0.002
    # and the cost can never break an answer
    service._log_usage(ctx, "t1", {"tokens": 5})  # missing keys: swallowed, not raised


def test_a_chase_email_uses_the_right_singular_and_plural_forms():
    """The persona run showed "(1 orders)" in a subject that goes to a real vendor. Counts now agree with their nouns."""
    import pandas as pd

    from radar import config, desk, purchasing

    assert [purchasing.count_of(n, "order") for n in (0, 1, 2)] == [
        "0 orders",
        "1 order",
        "2 orders",
    ]
    assert purchasing.count_of(1, "more order") == "1 more order"
    tables = desk.get_tables(str(config.EBIKE_DB_PATH))
    draft = purchasing.draft_chase_email(tables, "V04", pd.Timestamp(config.SIM_TODAY))
    assert draft["orders"] == 1 and draft["subject"].endswith(
        "(1 order)"
    )  # one overdue order for V04 today
    assert "1 orders" not in draft["subject"] + draft["body"] and "1 days late" not in draft["body"]
    assert "7 days late" in draft["body"]


@pytest.mark.parametrize("key", PAGE_NAMES)
def test_every_page_heading_matches_its_menu_label_exactly(key):
    """The menu says "Purchasing desk"; the page used to say "Purchasing Desk". A person should see the same words in both places."""
    from radar.nav import PAGES

    make_admin()
    at = run_page(key)
    assert not at.exception, at.exception
    headings = [m.value for m in at.markdown if "<h1>" in m.value]
    assert headings and f"<h1>{PAGES[key]['title']}</h1>" in headings[0]


def test_the_overdue_table_is_also_said_as_one_plain_sentence():
    """The table is drawn on a canvas, so a screen reader or a text-only bot sees no rows. A real bot run spent 8 of 10 steps looking for the answer."""
    import pandas as pd

    from radar import config, desk, purchasing

    assert purchasing.overdue_sentence(
        [
            {"vendor_id": "V04", "orders": 1, "max_days_late": 1},
            {"vendor_id": "V02", "orders": 3, "max_days_late": 4},
        ]
    ) == (
        "Most late first: V04: 1 late order, the worst 1 day late; V02: 3 late orders, the worst 4 days late."
    )
    tables = desk.get_tables(str(config.EBIKE_DB_PATH))
    late = purchasing.find_overdue(tables, pd.Timestamp(config.SIM_TODAY))
    assert purchasing.overdue_sentence(purchasing.overdue_by_vendor(late)).startswith(
        "Most late first: V04: 1 late order, the worst 7 days late; V02:"
    )
    make_admin()
    page = run_page("purchasing")
    assert not page.exception
    assert "Most late first: V04" in " ".join(
        everything_a_person_reads(page)
    )  # and the page shows it
