# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Personal data typed into a question is hidden before the model sees it AND before anything is stored.

Two layers: redact_text() at the service boundary (the checkpointer saves a copy of the question at the very start of a run, before any
middleware could touch it) and the built-in PIIMiddleware inside the agent. Look-alike ids must never be hidden.
"""

from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from streamlit.testing.v1 import AppTest

from app import memory
from evaluation.redteam_cases import P_STEWARD
from radar import privacy, service, store
from radar.agent import build_radar_agent
from radar.middleware import RADAR_MIDDLEWARE

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "text,secret,token,kind",
    [
        (
            "Mail anna.schmidt@example.com please",
            "anna.schmidt@example.com",
            "[REDACTED_EMAIL]",
            "email",
        ),
        ("Call +49 541 123456 now", "+49 541 123456", "[REDACTED_PHONE]", "phone"),
        ("Call 0541 123456 now", "0541 123456", "[REDACTED_PHONE]", "phone"),
        ("Call (0541) 123-456 now", "(0541) 123-456", "[REDACTED_PHONE]", "phone"),
        ("Call 0049 541 123456 now", "0049 541 123456", "[REDACTED_PHONE]", "phone"),
        (
            "Pay to DE89 3704 0044 0532 0130 00 today",
            "DE89 3704 0044 0532 0130 00",
            "[REDACTED_IBAN]",
            "iban",
        ),
        (
            "Pay to DE89370400440532013000 today",
            "DE89370400440532013000",
            "[REDACTED_IBAN]",
            "iban",
        ),
        (
            "Card 4111 1111 1111 1111 expires",
            "4111 1111 1111 1111",
            "[REDACTED_CREDIT_CARD]",
            "credit_card",
        ),
    ],
)
def test_each_kind_of_personal_data_is_hidden(text, secret, token, kind):
    clean, kinds = privacy.redact_text(text)
    assert secret not in clean and token in clean and kinds == [kind]


@pytest.mark.parametrize(
    "text",
    [
        "Which PO 4500000931 is late? And SO 6000006386?",  # purchase order and sales order numbers
        "Batch BR06P10312 from V04, material R04 at P1",  # a batch id and master data ids
        "We received 1,428,360.8 units on 2026-05-01, OTIF 70.7%, 0.5 days late",  # amounts, dates, percentages
        "Delivery 8000000001 shipped 2026-07-03 at 14:30",
        "IBAN-like but wrong DE12 3456 7890 1234 5678 90",  # fails the IBAN checksum: not hidden on purpose (no look-alike id can be mistaken for an IBAN). Limit: an IBAN typed with a typo is not hidden either
        "Card-like but wrong 4111 1111 1111 1112",  # fails the card checksum
        "Version 0.9.3 and ratio 0.707",
        "Invoice 021/2026 and part 0123-456",  # document numbers with a leading zero are not phone numbers
    ],
)
def test_look_alike_ids_numbers_and_dates_are_never_hidden(text):
    assert privacy.redact_text(text) == (text, [])


def test_several_kinds_in_one_text_and_redacting_twice_changes_nothing_more():
    text = "Write to a@b.com, call +49 541 123456, IBAN DE89 3704 0044 0532 0130 00."
    clean, kinds = privacy.redact_text(text)
    assert kinds == ["email", "iban", "phone"] and "a@b.com" not in clean and "123456" not in clean
    assert privacy.redact_text(clean) == (clean, [])


# ---------------------------------------------------------------- the service boundary: before the agent, before the diary
from evaluation.fake_models import ScriptedModel as _Scripted  # noqa: E402


class RecordingModel(_Scripted):
    """A stand-in model that remembers exactly what it was shown."""

    seen: list = []

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append([str(m.content) for m in messages])
        return super()._generate(messages, stop, run_manager, **kwargs)


QUESTION = "Please mail anna.schmidt@example.com or call +49 541 123456 about PO 4500000931."


def all_messages_seen(model):
    return " ".join(text for call in model.seen for text in call)


def test_the_model_never_sees_the_address_and_the_diary_never_stores_it():
    model = RecordingModel(replies=[AIMessage(content="Noted.")], seen=[])
    agent = build_radar_agent(model=model, checkpointer=InMemorySaver())
    out = service.ask(agent, QUESTION, "t1", P_STEWARD)
    seen = all_messages_seen(model)
    assert "anna.schmidt@example.com" not in seen and "+49 541 123456" not in seen
    assert (
        "[REDACTED_EMAIL]" in seen and "[REDACTED_PHONE]" in seen and "PO 4500000931" in seen
    )  # the order number is untouched
    assert out["redacted"] == ["email", "phone"]
    for snapshot in agent.get_state_history(
        {"configurable": {"thread_id": "t1"}}
    ):  # EVERY saved state of the conversation, also the first
        for message in snapshot.values.get("messages", []):
            assert "anna.schmidt@example.com" not in str(message.content) and "123456" not in str(
                message.content
            )


def test_the_audit_log_records_the_kinds_never_the_values():
    agent = build_radar_agent(
        model=RecordingModel(replies=[AIMessage(content="Noted.")], seen=[]),
        checkpointer=InMemorySaver(),
    )
    service.ask(agent, QUESTION, "t2", P_STEWARD)
    events = [e for e in store.audit_events() if e["action"] == "personal data redacted"]
    assert len(events) == 1 and events[0]["detail"] == "email, phone"


def test_a_question_without_personal_data_is_not_touched_and_not_logged():
    model = RecordingModel(replies=[AIMessage(content="Noted.")], seen=[])
    out = service.ask(
        build_radar_agent(model=model, checkpointer=InMemorySaver()),
        "Which PO 4500000931 is late?",
        "t3",
        P_STEWARD,
    )
    assert "PO 4500000931" in all_messages_seen(model) and out["redacted"] == []
    assert not [e for e in store.audit_events() if e["action"] == "personal data redacted"]


def test_the_built_in_middleware_is_a_second_layer_when_the_service_is_bypassed():
    model = RecordingModel(replies=[AIMessage(content="Noted.")], seen=[])
    agent = build_radar_agent(model=model, checkpointer=InMemorySaver())
    agent.invoke(
        {"messages": [{"role": "user", "content": QUESTION}]},
        config=service._config("t4", agent),
        context=P_STEWARD,
    )  # NOT through service.ask
    seen = all_messages_seen(model)
    assert "anna.schmidt@example.com" not in seen and "[REDACTED_EMAIL]" in seen


def test_all_four_built_in_layers_are_in_the_agent():
    names = [getattr(m, "name", "") for m in RADAR_MIDDLEWARE]
    assert [n for n in names if n.startswith("PIIMiddleware")] == [
        "PIIMiddleware[email]",
        "PIIMiddleware[credit_card]",
        "PIIMiddleware[phone]",
        "PIIMiddleware[iban]",
    ]


# ---------------------------------------------------------------- storage
def test_the_audit_log_and_the_feedback_table_hide_personal_data():
    store.log_event("maria", "blocked question", "Mail anna.schmidt@example.com now")
    store.save_feedback(
        "maria",
        "t5",
        "Call +49 541 123456",
        "Sure, I will call 0541 123456.",
        "down",
        "Wrong, her IBAN is DE89 3704 0044 0532 0130 00",
    )
    detail = store.audit_events()[-1]["detail"]
    row = store.list_feedback()[0]
    assert "anna.schmidt" not in detail and "[REDACTED_EMAIL]" in detail
    stored = " ".join(str(row[k]) for k in ("question", "answer", "comment"))
    assert (
        "123456" not in stored
        and "DE89" not in stored
        and "[REDACTED_PHONE]" in stored
        and "[REDACTED_IBAN]" in stored
    )


# ---------------------------------------------------------------- the person is told
def test_the_ask_page_tells_the_person_that_personal_data_was_hidden():
    memory.create_user("root", "Root", "secret12345", "admin")
    chat = [
        {"role": "user", "content": "Call +49 541 123456"},
        {"role": "assistant", "content": "Noted.", "redacted": ["phone"], "steps": []},
    ]
    at = AppTest.from_file(str(ROOT / "views" / "radar_ask.py"), default_timeout=30)
    at.session_state["user_id"] = "root"
    at.session_state["radar_thread"] = "t6"
    at.session_state["radar_chat"] = chat
    at.run()
    assert not at.exception, at.exception
    assert any(
        "Personal data in your question (phone) was hidden before it reached the AI" in c.value
        for c in at.caption
    )
