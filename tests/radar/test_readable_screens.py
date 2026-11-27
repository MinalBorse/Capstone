# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Two screens made readable on 2026-11-27 after the author's screenshots: the Daily briefing was a block of text and a table, and the steps under an answer
showed a tool's technical name, a raw dictionary and the result as code with its asterisks. No AI is needed for any of this.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from app.ui import styles
from radar import briefing, config
from radar import ui as radar_ui

ROOT = Path(__file__).resolve().parents[2]


def item(key: str, value: int, label: str = "A line", detail: str = "some detail") -> dict:
    return {"key": key, "label": label, "value": value, "detail": detail}


# ---------------------------------------------------------------- the briefing: a level and a next step for every line
def test_every_line_of_the_briefing_has_advice_and_the_levels_are_fixed_rules():
    assert set(briefing.ADVICE) == set(briefing.BUILDERS)  # no line without a next step
    acts = {key for key, (level, _, _) in briefing.ADVICE.items() if level == "act"}
    assert acts == {
        "overdue",
        "batches",
        "readiness",
        "notices",
    }  # something already went wrong, or a person is waiting
    assert all(step and page for _, step, page in briefing.ADVICE.values())


def test_a_line_with_nothing_in_it_is_fine_and_the_most_pressing_lines_come_first():
    cards = briefing.cards(
        [item("vendors", 3), item("overdue", 0), item("readiness", 2), item("runout", 5)], "All"
    )
    assert [c["key"] for c in cards] == [
        "readiness",
        "vendors",
        "runout",
        "overdue",
    ]  # act, then watch (in their order), then fine
    assert [c["level_word"] for c in cards] == [
        "Act today",
        "Watch this week",
        "Watch this week",
        "Nothing to do",
    ]
    assert (
        cards[-1]["next_step"] == "Nothing to do today."
        and "before it starts" in cards[0]["next_step"]
    )


def test_a_buyer_is_not_sent_to_a_desk_they_cannot_open_nor_told_to_tell_the_buyer():
    for_buyer = briefing.cards([item("batches", 1)], "Purchasing")[0]
    assert (
        for_buyer["page"] == "Ask the radar"
        and "tell the buyer" not in for_buyer["next_step"]
        and "its vendor" in for_buyer["next_step"]
    )
    for_plant = briefing.cards([item("batches", 1)], "Production")[0]
    assert for_plant["page"] == "Production desk" and "tell the buyer" in for_plant["next_step"]


def test_a_briefing_card_shows_the_number_the_level_in_words_and_the_next_step_and_escapes_its_text():
    card = briefing.cards(
        [item("overdue", 2, label="Open <b>orders</b>", detail="2 orders & <script>")], "All"
    )[0]
    text = radar_ui.briefing_card_html(card)
    assert (
        "rr-brief rr-brief-act" in text and ">2</div>" in text and ">Act today</span>" in text
    )  # the level is a WORD, never colour alone
    assert "<b>Next step:</b> Chase the vendors" in text
    assert (
        "<script>" not in text
        and "Open &lt;b&gt;orders&lt;/b&gt;" in text
        and "2 orders &amp; &lt;script&gt;" in text
    )
    odd = radar_ui.briefing_card_html({**card, "level": "x' onclick='steal()"})
    assert (
        "onclick" not in odd and "rr-brief-watch" in odd
    )  # an unknown level becomes 'watch', it never reaches the page
    for name in (
        "rr-brief-act",
        "rr-brief-watch",
        "rr-brief-fine",
        "rr-brief-num",
        "rr-brief-level",
        "rr-brief-next",
    ):
        assert f".{name}" in styles.FACTORY_CSS, name


def test_the_briefing_page_shows_cards_and_keeps_its_words_and_its_table():
    if not config.EBIKE_DB_PATH.exists():
        pytest.skip("the practice data has not been generated")
    memory.create_user("root", "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / "radar_briefing.py"), default_timeout=30)
    at.session_state["user_id"] = "root"
    at.run()
    assert not at.exception, at.exception
    assert any(h.value.startswith("Daily briefing for all departments on ") for h in at.subheader)
    page = " ".join(m.value for m in at.markdown)
    assert (
        page.count("rr-brief rr-brief-") == 7 and "Next step:" in page and "Act today" in page
    )  # all seven lines as cards
    assert (
        len(at.warning) + len(at.success) == 1
    )  # one sentence says whether a decision is needed today
    assert any(
        t.value.startswith("Daily briefing for all departments on ") for t in at.text
    )  # the same words the assistant reads
    assert len(at.dataframe) == 1 and {e.label for e in at.expander} >= {
        "The same in words (what the assistant reads)",
        "As a table",
    }


# ---------------------------------------------------------------- the steps under an answer, in plain words
def test_a_tools_technical_name_is_said_in_plain_words():
    assert radar_ui.step_title("ask_purchasing_specialist") == "Asked the purchasing specialist"
    assert radar_ui.step_title("ask_alerts_specialist") == "Asked the alerts specialist"
    assert radar_ui.step_title("get_vendor_ranking") == "Looked up the vendor ranking"
    assert radar_ui.step_title("list_overdue_orders") == "Listed the overdue orders"
    assert radar_ui.step_title("draft_chase_email") == "Drafted the chase email"
    assert (
        radar_ui.step_title("delivery_summary") == "Used: delivery summary"
    )  # an unknown shape is still words, never a crash


def test_the_inputs_of_a_step_are_lines_a_person_can_read_not_a_raw_dictionary():
    lines = radar_ui.step_inputs(
        {"question": "Which vendors need attention first?", "as_of": "2026-09-30"}
    )
    assert lines == ["**Question:** Which vendors need attention first?", "**As of:** 2026-09-30"]
    assert radar_ui.step_inputs(None) == [] and radar_ui.step_inputs({}) == []
    assert (
        "\\$5" in radar_ui.step_inputs({"note": "costs $5"})[0]
    )  # a dollar sign must not start a formula


def test_what_came_back_is_text_with_its_formatting_and_a_pending_step_says_so():
    assert radar_ui.step_result(None) == "*Waiting for your approval.*"
    assert (
        radar_ui.step_result("**V02 0.68** at $26,711.77") == "**V02 0.68** at \\$26,711.77"
    )  # bold stays bold, the dollar is kept as a dollar


def test_the_ask_page_draws_the_steps_with_these_pieces_and_no_longer_as_code():
    page = (ROOT / "views" / "radar_ask.py").read_text(encoding="utf-8")
    assert (
        "radar_ui.step_title(step[" in page
        and "radar_ui.step_inputs(step[" in page
        and "radar_ui.step_result(step[" in page
    )
    assert (
        "What came back" in page
        and "st.code("
        not in page.split("def show_trace_and_feedback")[1].split('if message.get("rated")')[0]
    )


# ================================================================ five more screens made readable (the author's second set of screenshots, 2026-11-27)
import pandas as pd  # noqa: E402

from radar import investigation_graph, store  # noqa: E402


# ---------------------------------------------------------------- the verdict card
def test_a_verdict_card_says_the_level_in_words_shows_a_number_or_a_symbol_and_keeps_its_sentence():
    text = radar_ui.verdict_html(
        "act",
        "Batch looks bad",
        "On 2026-03-16, 1 batch show a 'scrap' rate of 5% & more <b>",
        "Hold the batch.",
        number=1,
    )
    assert (
        "rr-brief rr-brief-act" in text
        and ">1</div>" in text
        and ">Act today</span>" in text
        and "<b>Next step:</b> Hold the batch." in text
    )
    assert (
        "1 batch show a 'scrap' rate of 5% &amp; more &lt;b&gt;" in text
    )  # quotes stay as they were, so the sentence the page showed before is still findable; tags are escaped
    assert ">✓</div>" in radar_ui.verdict_html(
        "fine", "No batch looks bad"
    ) and ">All clear</span>" in radar_ui.verdict_html("fine", "x")
    assert "Next step" not in radar_ui.verdict_html(
        "fine", "No batch looks bad", "a sentence"
    )  # nothing to do: no next step is invented
    odd = radar_ui.verdict_html("x' onmouseover='steal()", "t", label="Nothing planned")
    assert "onmouseover" not in odd and "rr-brief-info" in odd and ">Nothing planned</span>" in odd
    assert ".rr-brief-info" in styles.FACTORY_CSS


# ---------------------------------------------------------------- the cause of an alert
RANKING = [
    {
        "specialist": "supplier",
        "cause": "price_increase",
        "confidence": 1.0,
        "detail": "Price of R10 from V07 changed +15%.",
    },
    {
        "specialist": "stock",
        "cause": "demand_surge",
        "confidence": 0.04,
        "detail": "Use of R10: 1.03x the usual daily rate.",
    },
    {
        "specialist": "stock",
        "cause": "master_data_error",
        "confidence": 0.0,
        "detail": "Master data says 16 days, real median is 17 days.",
    },
]


def test_every_cause_the_finder_can_name_has_plain_words_and_a_next_step():
    assert set(radar_ui.CAUSES) == set(investigation_graph.CAUSE_OF_INCIDENT.values())
    assert all(name and step for name, step in radar_ui.CAUSES.values())
    assert (
        radar_ui.cause_name("price_increase") == "The price went up"
        and radar_ui.cause_name("something_new") == "Something new"
    )


def test_the_cause_card_names_the_cause_its_confidence_and_what_to_do_and_admits_when_it_is_not_sure():
    sure = radar_ui.cause_card(RANKING, investigation_graph.CONFIDENT)
    assert (
        sure["level"] == "info"
        and sure["title"] == "Most likely cause: The price went up"
        and sure["number"] == "100%"
    )
    assert (
        "Ask the vendor why the price rose" in sure["next_step"]
        and sure["detail"] == "Price of R10 from V07 changed +15%."
    )
    unsure = radar_ui.cause_card([{**RANKING[0], "confidence": 0.3}], investigation_graph.CONFIDENT)
    assert (
        unsure["level"] == "watch"
        and unsure["label"] == "A person should look"
        and unsure["title"].startswith("No clear cause")
        and unsure["number"] == "30%"
    )
    assert (
        radar_ui.cause_card([])["level"] == "watch"
    )  # nothing found is said, never shown as a cause


def test_the_table_of_causes_is_in_plain_words_the_strongest_first_with_a_confidence_for_a_bar():
    table = radar_ui.cause_frame(list(reversed(RANKING)))
    assert list(table["Possible cause"]) == [
        "The price went up",
        "Demand rose",
        "The planning data is wrong",
    ]
    assert (
        list(table["Confidence"]) == [100, 4, 0]
        and list(table["Checked by"])[0] == "Supplier specialist"
    )
    page = (ROOT / "views" / "radar_alerts.py").read_text(encoding="utf-8")
    assert (
        "radar_ui.cause_card(" in page and "ProgressColumn" in page and "run['summary']" in page
    )  # the finder's own sentence stays on the page


# ---------------------------------------------------------------- how pressing an order is, in words
def test_a_due_date_is_said_as_urgent_soon_later_or_overdue():
    today = "2026-09-30"
    assert (
        radar_ui.due_label("2026-10-06", today) == "Urgent: due in 6 days"
        and radar_ui.due_label("2026-10-01", today) == "Urgent: due in 1 day"
    )
    assert (
        radar_ui.due_label("2026-10-07", today) == "Urgent: due in 7 days"
        and radar_ui.due_label("2026-10-08", today) == "Soon: due in 8 days"
    )
    assert (
        radar_ui.due_label("2026-10-15", today) == "Later: due in 15 days"
        and radar_ui.due_label(today, today) == "Urgent: due today"
    )
    assert radar_ui.due_label("2026-09-28", today) == "Overdue by 2 days"


def test_a_customer_table_puts_the_most_pressing_order_first_with_its_urgency_in_front():
    frame = pd.DataFrame(
        {"Customer": ["C017", "C020"], "Earliest due": ["2026-10-20", "2026-10-06"]}
    )
    out = radar_ui.with_urgency(frame, "2026-09-30")
    assert list(out.columns)[0] == "Urgency" and list(out["Customer"]) == ["C020", "C017"]
    assert list(out["Urgency"]) == ["Urgent: due in 6 days", "Later: due in 20 days"]
    assert radar_ui.with_urgency(
        pd.DataFrame(), "2026-09-30"
    ).empty and "Urgency" not in radar_ui.with_urgency(pd.DataFrame({"a": [1]}), "2026-09-30")


# ---------------------------------------------------------------- the audit log, the feedback and the remembered mappings
def test_every_kind_of_audit_event_is_sorted_so_the_ones_that_need_a_look_stand_out():
    for action in (
        "email blocked",
        "blocked question",
        "blocked note",
        "blocked alert access",
        "blocked SQL",
    ):
        assert radar_ui.audit_kind(action) == "✕ Blocked", action
    for action in ("unverified numbers", "step limit reached", "personal data redacted"):
        assert radar_ui.audit_kind(action) == "⚠ Check", action
    for action in ("email sent", "chase email sent", "vendor note saved"):
        assert radar_ui.audit_kind(action) == "✓ Done", action
    assert (
        radar_ui.audit_kind("delegated") == "→ Hand-off"
        and radar_ui.audit_kind("signed in") == "· Other"
    )
    table = radar_ui.audit_frame(
        [
            {
                "ts": "2026-11-27T12:00:32",
                "user_id": "maria",
                "action": "unverified numbers",
                "detail": "[10.0]",
            }
        ]
    )
    assert (
        list(table.columns) == ["Kind", "When", "Who", "What happened", "Detail"]
        and table.loc[0, "When"] == "2026-11-27 12:00:32"
    )


def test_a_rating_is_shown_as_a_word_and_a_remembered_mapping_as_a_table_not_a_dictionary():
    ratings = radar_ui.feedback_frame(
        [
            {
                "rating": "up",
                "question": "q",
                "comment": None,
                "user_id": "admin",
                "created": "2026-11-27T12:48:40",
            },
            {"rating": "down", "question": "q2"},
        ]
    )
    assert (
        list(ratings["Rating"]) == ["▲ Helpful", "▼ Not helpful"]
        and ratings.loc[0, "Comment"] == ""
    )
    table = radar_ui.mapping_frame(
        {"po_id": "Bestellnummer", "vendor_id": "Lieferant", "odd_field": "Sonstiges"}
    )
    assert list(table["Column in your file"]) == ["Bestellnummer", "Lieferant", "Sonstiges"]
    assert list(table["The app reads it as"]) == ["Purchase order number", "Vendor", "Odd field"]
    assert (
        len(radar_ui.mapping_frame('{"po_id": "Bestellnummer"}')) == 1
        and radar_ui.mapping_frame("not json").empty
    )
    page = (ROOT / "views" / "radar_upload.py").read_text(encoding="utf-8")
    assert (
        "radar_ui.mapping_frame(item[" in page and "{item['mapping']}" not in page
    )  # the raw dictionary is gone from the screen


# ---------------------------------------------------------------- the pages themselves
def run_page(name: str, user: str = "root"):
    memory.create_user(user, "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / name), default_timeout=40)
    at.session_state["user_id"] = user
    at.run()
    assert not at.exception, at.exception
    return at


def test_the_approvals_page_shows_emails_one_by_one_a_feedback_share_and_only_what_needs_a_look_in_the_audit_log():
    store.send_email(
        "CHASE:V04:2026-09-30",
        "orders@v04.example.test",
        "Open purchase orders past their promised date",
        "Dear Vendor 04 team, ...",
        "root",
    )
    store.save_feedback("root", "t1", "which vendors need attention first?", "an answer", "up", "")
    store.save_feedback("root", "t2", "what is wrong?", "an answer", "down", "too long")
    store.log_event("maria", "unverified numbers", "[10.0]")
    store.log_event("paul", "blocked question", "an attempt")
    store.log_event("root", "delegated", "purchasing: which vendors?")
    at = run_page("radar_approvals.py")
    labels = [e.label for e in at.expander]
    assert any(
        label.startswith("Dry run · to orders@v04.example.test · Open purchase orders")
        for label in labels
    )  # a dry run is called a dry run
    page = " ".join(m.value for m in at.markdown)
    assert "▲ Helpful" in page and "▼ Not helpful" in page and "50%" in page and "✕ Blocked" in page
    assert any("1 answer rated not helpful" in w.value for w in at.warning)
    audit = next(frame.value for frame in at.dataframe if "Kind" in list(frame.value.columns))
    assert (
        set(audit["Kind"]) <= {"✕ Blocked", "⚠ Check"} and len(audit) >= 2
    )  # by default: only what needs a look
    at.radio(key="audit_show").set_value("Everything").run()
    everything = next(frame.value for frame in at.dataframe if "Kind" in list(frame.value.columns))
    assert "→ Hand-off" in set(everything["Kind"]) and len(everything) > len(audit)


def test_the_production_desk_gives_a_verdict_for_batches_and_for_material_and_keeps_its_sentences():
    if not config.EBIKE_DB_PATH.exists():
        pytest.skip("the practice data has not been generated")
    at = run_page("radar_production.py")
    page = " ".join(m.value for m in at.markdown)
    assert (
        page.count("rr-brief rr-brief-") >= 2
    )  # one verdict for the batches, one for the material
    assert "scrap rate of 5% or more" in page and (
        "production order" in page
    )  # the sentences the page showed before are still there, inside the cards


def test_the_planning_desk_says_who_to_write_to_first():
    page = (ROOT / "views" / "radar_planning.py").read_text(encoding="utf-8")
    assert (
        page.count("radar_ui.with_urgency(") == 2
        and "Start with {first['Customer']}" in page
        and "The app sends nothing." in page
    )
