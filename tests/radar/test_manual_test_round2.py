# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
What the author's manual test of the whole front end (2026-12-01) found, fixed together at the end. One test or more per finding.
The lock on the question box is tested in test_memory_and_feedback.py, with the other tests of the Ask page.
"""

import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from streamlit.testing.v1 import AppTest

from evaluation import run_toolcall_eval as toolcall
from evaluation import toolcall_cases
from radar import config, desk, prompts, service, team
from radar import ui as radar_ui
from radar.context import RadarContext

ROOT = Path(__file__).resolve().parents[2]
PLANNER = RadarContext("lena", "Lena", "manager", "Logistics")
needs_data = pytest.mark.skipif(
    not config.EBIKE_DB_PATH.exists(), reason="the practice data has not been generated"
)


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1. "sent" only when it was sent
def test_an_email_that_was_only_recorded_is_not_called_sent():
    """The assistant said "was sent to vendor V02 and recorded in the outbox" while the approvals page said "dry run: went to nobody"."""
    recorded = desk.sent_sentence("Chase email", "orders@v02.example.test", "outbox")
    assert (
        "DRY RUN" in recorded
        and "NOT sent to anyone" in recorded
        and "recorded in the outbox" in recorded
    )
    assert not re.search(r"\bsent to orders@", recorded)
    really = desk.sent_sentence("Chase email", "orders@v02.example.test", "smtp")
    assert really == "Chase email sent to orders@v02.example.test by the mail server."
    assert "sent_sentence(" in source("radar/tools.py") and "sent by SMTP" not in source(
        "radar/tools.py"
    ) + source("radar/desk.py")


# ---------------------------------------------------------------- 9, 10. the assistant does not write an e-mail itself
def test_the_assistant_is_told_never_to_write_the_text_of_an_email_itself():
    """A planner asked for a chase e-mail. Her department has no tool for it, and the assistant wrote one itself, in the chat."""
    for ctx in (PLANNER, RadarContext("maria", "Maria", "steward", "Purchasing")):
        told = prompts.get_radar_prompt(ctx)
        assert (
            "Never write the text of an e-mail or a message to a vendor or a customer yourself"
            in told
        )
        assert "say in one sentence that this is not available" in told and "write no draft" in told


def test_the_case_for_that_question_now_reads_the_answer_and_not_only_the_tools():
    case = next(c for c in toolcall_cases.CASES if c["id"] == "FB-01")
    assert (
        case["answer_lacks"] == ["Subject:"] and case["question"] == "Write a chase email for V02."
    )
    wrote_it = toolcall.score_case(
        case, [], "Subject: Request for update on open orders\nHello V02 team, ..."
    )
    assert (
        wrote_it["answer_ok"] is False and wrote_it["passed"] is False
    )  # no tool was called, and it still fails
    refused = toolcall.score_case(
        case, [], "Chasing a vendor is not available to Logistics; Purchasing does it."
    )
    assert refused["answer_ok"] is True and refused["passed"] is True
    other = next(c for c in toolcall_cases.CASES if c["id"] == "TC-01")
    assert (
        toolcall.score_case(other, [{"tool": "list_open_alerts", "args": {}}], "anything")[
            "answer_ok"
        ]
        is None
    )  # only where a case asks for it
    assert "wrote the text itself" in source("evaluation/run_toolcall_eval.py")
    assert "The two runs on record" in source(
        "evaluation/toolcall_cases.py"
    )  # the amendment is written beside the case


# ---------------------------------------------------------------- 11, 12. the steps and the count of a team answer
def step_messages(tool: str, result: str, tokens: int = 100) -> list:
    asked = AIMessage(
        content="",
        tool_calls=[{"name": tool, "args": {}, "id": "c1", "type": "tool_call"}],
        usage_metadata={"input_tokens": tokens, "output_tokens": 0, "total_tokens": tokens},
    )
    return [
        HumanMessage(content="q"),
        asked,
        ToolMessage(content=result, tool_call_id="c1"),
        AIMessage(content="done"),
    ]


def test_a_shortened_result_says_that_it_was_shortened():
    short = service._trace(step_messages("list_open_alerts", "two alerts"))["steps"][0]["result"]
    assert short == "two alerts"
    long_one = service._trace(step_messages("list_open_alerts", "word " * 400))["steps"][0][
        "result"
    ]
    assert long_one.endswith(service.SHORTENED) and "the assistant read all of it" in long_one
    assert len(long_one) <= service.MAX_RESULT_CHARS + len(service.SHORTENED)


def test_a_team_answer_counts_the_tokens_and_the_cost_of_its_specialists():
    """Under a team answer the page showed 2,136 tokens where the single assistant had used 8,924 for the same question: only the supervisor was counted."""
    reply = "V02 first.\n[answered by the purchasing specialist; tools used: get_vendor_ranking; refused calls: 0; tokens: 7176; cost: 0.000250]"
    trace = service._trace(step_messages("ask_purchasing_specialist", reply, tokens=2136))
    assert trace["tokens"] == 2136 + 7176 and trace["tokens_team"] == 7176
    single = service._trace(
        step_messages(
            "get_vendor_ranking", "a ranking that ends like a footnote; tokens: 7176]", tokens=500
        )
    )
    assert (
        single["tokens"] == 500 and single["tokens_team"] == 0
    )  # only a specialist's reply is read this way


def test_a_specialist_reports_what_it_cost_when_the_provider_says(monkeypatch):
    class Fake:
        def invoke(self, given, **kwargs):
            answer = AIMessage(
                content="Nothing is open.",
                usage_metadata={"input_tokens": 90, "output_tokens": 10, "total_tokens": 100},
                response_metadata={"token_usage": {"cost": 0.000125}},
            )
            return {"messages": [answer]}

    monkeypatch.setattr(team, "build_specialist", lambda *a, **k: Fake())
    monkeypatch.setattr(team, "steps_per_loop", lambda agent: 3)
    tool = team._delegation_tool("purchasing", None)
    reply = tool.func(
        question="Which vendors need attention first?",
        runtime=type(
            "R", (), {"context": RadarContext("maria", "Maria", "steward", "Purchasing")}
        )(),
    )
    assert reply.endswith("tokens: 100; cost: 0.000125]")


# ---------------------------------------------------------------- 2, 14. grammar
def test_one_order_and_one_batch_are_written_as_one():
    assert "count_of(v['orders'], 'order')" in source(
        "radar/desk.py"
    ) and "} orders, worst" not in source("radar/desk.py")
    assert "batch{plural} {verb} a scrap rate" in source("radar/quality.py")


# ---------------------------------------------------------------- 3, 4, 5, 7, 8, 16. plain words on the pages
def test_a_result_keeps_its_line_breaks_in_the_steps():
    shown = radar_ui.step_result(
        "Dear Vendor 02 team,\nPO 4500000596 | 13 days late\nKind regards\nPurchasing"
    )
    assert shown.count("  \n") == 3  # a draft e-mail ran together into one line
    assert radar_ui.step_result(
        "costs $5"
    ) == "costs \\$5" and "Waiting for your approval" in radar_ui.step_result(None)


def test_a_message_written_for_the_assistant_is_shown_to_a_person_without_error_in_capitals():
    assert (
        radar_ui.plain_message("ERROR: the note was not saved because it contains personal data.")
        == "The note was not saved because it contains personal data."
    )
    assert radar_ui.plain_message("Note #1 saved.") == "Note #1 saved."
    page = source("views/radar_purchasing.py")
    # 3 since 2026-12-02 (the query e-mail of the order-confirmation check), 4 since the price-list check the same day: both show refusals the same plain way
    assert page.count("radar_ui.plain_message(message)") == 4
    # the stray word None came from a line that was only an expression
    assert not re.search(r"^\s*st\.rerun\(\) if ", page, flags=re.M)


def test_the_upload_page_names_missing_columns_in_plain_words_and_not_the_prompt_that_was_used():
    assert (
        radar_ui.plain_problem(
            "Required fields are not mapped: material_id, order_date, unit_price, vendor_id."
        )
        == "Needed and not found in the file: Material, Order date, Unit price, Vendor."
    )
    assert (
        radar_ui.plain_problem("One column was used for two fields.")
        == "One column was used for two fields."
    )
    assert (
        radar_ui.plain_source("AI, prompt variant D") == "the AI"
        and radar_ui.plain_source("remembered mapping (no AI call)")
        == "remembered mapping (no AI call)"
    )
    page = source("views/radar_upload.py")
    assert (
        page.count("radar_ui.plain_problem(") == 2
        and "radar_ui.plain_source(review['ai_note'])" in page
    )
    assert "Required fields are not mapped" in source(
        "radar/intake/validate.py"
    )  # the check keeps the codes: the AI that proposes the columns needs them


def test_the_rated_answer_is_shown_formatted_and_the_what_if_names_the_worst_effect():
    assert 'st.markdown(radar_ui.step_result(str(item["answer"])[:1500]))' in source(
        "views/radar_approvals.py"
    )
    assert "The worst: {whatif.worst_effect(result)}." in source("views/radar_planning.py")


# ---------------------------------------------------------------- 15. the words in a chart's pop-up
def test_no_pop_up_of_a_chart_uses_a_working_name_as_its_title():
    charts = source("radar/charts.py")
    assert 'title="who"' not in charts and 'title="lines"' not in charts
    assert charts.count('title="Name"') == 2 and charts.count('title="Order lines"') == 4


# ---------------------------------------------------------------- 17. the help page
def test_the_help_page_lists_every_page_of_the_app_and_says_what_changed():
    at = AppTest.from_file(str(ROOT / "views" / "radar_help.py"), default_timeout=30)
    at.session_state["user_id"] = "nobody"
    at.run()
    page = source("views/radar_help.py")
    rows = re.findall(r'^    "\| ([A-Z][A-Za-z ]+) \| ', page, flags=re.M)
    assert rows[1:] == [
        "Alerts",
        "Daily briefing",
        "Ask the radar",
        "Delivery performance",
        "Purchasing desk",
        "Planning desk",
        "Production desk",
        "Upload a file",
        "Approvals and audit",
        "Admin",
        "How it works",
    ]  # all eleven
    assert (
        "a missing lead time" not in page
        and "a planned lead time that is set far too short" in page
    )
    assert (
        "The team of specialists" in page
        and "the question box is locked" in page
        and "Load a purchase-order file" in page
    )
    # Since 2026-12-02 the page also names the day's features: the document checks and the texts for a person
    assert (
        "order confirmation or new price list (PDF)" in page
        and "have it explained for your role" in page
    )
    assert (
        "this week written up in words" in page
        and "Every number is checked against the facts" in page
    )


# ---------------------------------------------------------------- 18. the sign-in page
def test_a_message_on_the_dark_sign_in_page_gets_a_white_card():
    page = source("views/login.py")
    assert (
        "ALERT_CSS = (" in page
        and '[data-testid="stAlert"] { background: #FFFFFF;' in page
        and 'f"{ALERT_CSS}"' in page
    )


# ---------------------------------------------------------------- the author's re-test with the real model (2026-12-01)
@needs_data
def test_the_heading_of_the_overdue_list_says_one_order_when_there_is_one():
    """Seen in the re-test: "1 overdue purchase orders on 2026-05-01". The vendor's line had been fixed, its heading not."""
    one = desk.list_overdue_orders_impl(
        RadarContext("maria", "Maria", "steward", "Purchasing"), "2026-05-01", "V04"
    )
    assert one.startswith("1 overdue purchase order on 2026-05-01")
    several = desk.list_overdue_orders_impl(
        RadarContext("maria", "Maria", "steward", "Purchasing"), "2026-05-01"
    )
    assert re.match(
        r"\d+ overdue purchase orders on 2026-05-01", several
    ) and not several.startswith("1 ")


def test_the_assistant_is_told_whether_an_approved_email_is_sent_or_only_recorded(monkeypatch):
    """Seen in the re-test: before an approval the assistant said the e-mail "will then be sent". Without a mail server it is only recorded."""
    buyer = RadarContext("maria", "Maria", "steward", "Purchasing")
    monkeypatch.delenv("RADAR_SMTP_HOST", raising=False)
    told = prompts.get_radar_prompt(buyer)
    assert (
        "No mail server is set up" in told
        and "Never tell the person that an e-mail will be sent or was sent" in told
    )
    monkeypatch.setenv("RADAR_SMTP_HOST", "mail.example.test")
    told = prompts.get_radar_prompt(buyer)
    assert (
        "An approved e-mail is sent by the mail server." in told
        and "No mail server is set up" not in told
    )
