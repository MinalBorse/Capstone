# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
OBSERVABILITY: what one answer cost, and the trace of one question (LangSmith, when it is switched on).
No test here talks to LangSmith: the trace is captured on this computer, and a fixture in tests/conftest.py switches tracing off for every test.
"""

import os
from pathlib import Path

from langchain_core.messages import AIMessage
from langchain_core.tracers.context import collect_runs
from langgraph.checkpoint.memory import InMemorySaver

from app import config, memory
from app.costs import calculate_cost, format_cost
from radar import agent as agent_module
from radar import service
from radar.context import RadarContext
from tests.fake_model import ScriptedModel

ROOT = Path(__file__).resolve().parents[2]
BUYER = RadarContext("maria", "Maria Keller", "steward", "Purchasing")


# ---------------------------------------------------------------- the cost
def test_a_reported_cost_of_zero_for_an_answer_that_used_tokens_is_not_reported_not_free():
    """The app showed an impossible $0.0000 for real model calls: the provider had reported a cost of zero and the app took it as the price."""
    assert calculate_cost(1000, 100, reported=0.0) is None  # unknown, when no token prices are set
    memory.set_setting("price_input", "2")
    memory.set_setting("price_output", "10")
    assert (
        calculate_cost(1000, 100, reported=0.0) == 0.003
    )  # then the admin's token prices are used instead of the zero


def test_a_real_reported_cost_still_wins_and_a_tiny_one_is_not_rounded_away():
    memory.set_setting("price_input", "2")
    memory.set_setting("price_output", "10")
    assert calculate_cost(1000, 100, reported=0.0123) == 0.0123
    assert (
        calculate_cost(40, 10, reported=0.00003) == 0.00003
    )  # five decimals used to turn 0.000003 into 0.0


def test_a_cost_is_shown_as_a_person_reads_it():
    assert format_cost(None) == "cost not reported"
    assert format_cost(0.00003) == "less than $0.0001"  # never an untrue $0.0000
    assert format_cost(0.0013) == "$0.0013" and format_cost(1.5) == "$1.5000"


def test_the_line_under_an_answer_says_when_tokens_were_used_but_no_cost_is_known():
    page = (ROOT / "views" / "radar_ask.py").read_text(encoding="utf-8")
    assert 'facts.append(format_cost(message["cost_usd"]))' in page
    assert 'elif message.get("tokens"):' in page and "format_cost(None)" in page


# ---------------------------------------------------------------- the trace of one question
def test_a_question_gets_a_name_tags_and_a_thread_for_the_trace_and_never_the_persons_name():
    settings = service._config("thread-1", None, BUYER)
    assert settings["run_name"] == service.TRACE_NAME == "AI ERP Manager: one question"
    assert settings["tags"] == ["ai-erp-manager", "department:Purchasing", "role:steward"]
    assert settings["metadata"] == {
        "thread_id": "thread-1",
        "department": "Purchasing",
        "role": "steward",
    }
    assert "Maria" not in str(settings) and "maria" not in str(
        settings
    )  # the department and the role, never who it is
    plain = service._config("thread-1")
    assert (
        "run_name" not in plain and "tags" not in plain
    )  # reading the saved state needs no trace settings


def test_a_real_question_is_traced_under_that_name_with_its_department_and_thread():
    agent = agent_module.build_radar_agent(
        model=ScriptedModel(replies=[AIMessage(content="Nothing is open.")]),
        checkpointer=InMemorySaver(),
    )
    with collect_runs() as seen:  # captured on this computer: nothing is sent anywhere
        out = service.ask(agent, "What is open?", "thread-9", BUYER)
    assert out["answer"] == "Nothing is open."
    names = [r.name for r in seen.traced_runs]
    assert (
        service.TRACE_NAME in names and "ScriptedModel" in names
    )  # the whole question, and the model request inside it
    run = next(r for r in seen.traced_runs if r.name == service.TRACE_NAME)
    assert run.name == service.TRACE_NAME and "department:Purchasing" in (run.tags or [])
    assert (run.extra or {}).get("metadata", {}).get(
        "thread_id"
    ) == "thread-9"  # a tracing service groups a conversation by this


# ---------------------------------------------------------------- switched off unless asked, and never in a test
def test_a_test_never_sends_a_trace_even_when_the_env_file_switches_tracing_on():
    from langsmith import utils

    assert (
        os.environ["LANGSMITH_TRACING"] == "false" and os.environ["LANGCHAIN_TRACING_V2"] == "false"
    )
    assert not utils.tracing_is_enabled()


def test_tracing_is_on_only_with_the_switch_and_a_key(monkeypatch):
    for switch, key, expected in (
        ("true", "lsv2_test", True),
        ("true", "", False),
        ("false", "lsv2_test", False),
        ("", "", False),
    ):
        monkeypatch.setenv("LANGSMITH_TRACING", switch)
        monkeypatch.setenv("LANGSMITH_API_KEY", key)
        assert config.langsmith_enabled() is expected, (switch, key)


def test_people_are_told_when_their_questions_are_recorded():
    entry = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert "if langsmith_enabled():" in entry and "Tracing on: questions are recorded" in entry


def test_the_example_settings_keep_tracing_off_and_say_what_leaves_the_computer():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert (
        "LANGSMITH_TRACING=false" in example and "LANGSMITH_API_KEY=your-langsmith-key" in example
    )  # off by default, no real key
    assert "LANGSMITH_PROJECT=ai-erp-manager" in example
    assert (
        "WHAT LEAVES THIS COMPUTER" in example
        and "LANGSMITH_HIDE_INPUTS" in example
        and "eu.api.smith.langchain.com" in example
    )
