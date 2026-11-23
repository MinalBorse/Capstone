# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The step limit is a GRAPH limit, so it must be counted from the agent's real graph.

REGRESSION: the four PII layers add 8 graph steps to every loop. With a fixed limit the agent would have been cut off after about
2 model calls instead of 6, with a polite message and no error. These tests keep the budget at 6 model calls however much middleware there is.
Also here: the optional SummarizationMiddleware (off by default) and what it means for the number check.
"""

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from evaluation.fake_models import ScriptedModel
from evaluation.redteam_cases import P_STEWARD
from radar import config, service, store
from radar.agent import build_radar_agent


def round_with_tool(i):
    return AIMessage(
        content="",
        tool_calls=[{"name": "search_glossary", "args": {"query": f"term {i}"}, "id": f"c{i}"}],
    )  # a different query each time: no doom loop


def run(tool_rounds, thread="b"):
    model = ScriptedModel(
        replies=[*[round_with_tool(i) for i in range(tool_rounds)], AIMessage(content="Done.")]
    )
    return service.ask(
        build_radar_agent(model=model, checkpointer=InMemorySaver()),
        "Explain some terms.",
        thread,
        P_STEWARD,
    )


def node_names(agent):
    return [str(n) for n in agent.get_graph().nodes]


def test_the_step_limit_is_counted_from_the_real_graph():
    agent = build_radar_agent(model=ScriptedModel(replies=[]), checkpointer=InMemorySaver())
    hooks = [n for n in node_names(agent) if n.endswith((".before_model", ".after_model"))]
    per_loop = service.steps_per_loop(agent)
    assert (
        per_loop == len(hooks) + 2 and per_loop > service.DEFAULT_STEPS_PER_LOOP
    )  # the PII layers made a loop longer
    assert (
        service._config("t", agent)["recursion_limit"]
        == (config.MAX_AGENT_STEPS // 2) * per_loop + 1
    )
    assert (
        service._config("t")["recursion_limit"] == 25 == config.MAX_AGENT_STEPS * 2 + 1
    )  # the Sprint 3 default without an agent
    assert (
        service.steps_per_loop(object()) == service.DEFAULT_STEPS_PER_LOOP
    )  # a stand-in without a graph


def test_a_question_may_still_use_six_model_calls_exactly_as_before_the_pii_layers():
    ok = run(5)  # 5 tool rounds + the final answer = 6 model calls
    assert ok["answer"] == "Done." and not [
        e for e in store.audit_events() if e["action"] == "step limit reached"
    ]
    too_many = run(6, thread="c")  # the 7th model call does not fit
    assert "I stopped because" in too_many["answer"]
    assert [e for e in store.audit_events() if e["action"] == "step limit reached"]


def test_a_long_runaway_stops_cleanly_with_a_message_and_an_audit_entry():
    out = run(20, thread="d")
    assert (
        "I stopped because" in out["answer"] and f"{config.MAX_AGENT_STEPS} steps" in out["answer"]
    )
    assert len([e for e in store.audit_events() if e["action"] == "step limit reached"]) == 1


# ---------------------------------------------------------------- the optional summarisation
def test_summarisation_is_off_by_default_and_adds_one_graph_step_when_on():
    plain = build_radar_agent(model=ScriptedModel(replies=[]), checkpointer=InMemorySaver())
    assert config.SUMMARY_TRIGGER_TOKENS == 0 and not [
        n for n in node_names(plain) if "Summarization" in n
    ]
    summarising = build_radar_agent(
        model=ScriptedModel(replies=[]), checkpointer=InMemorySaver(), summary_tokens=100
    )
    assert [n for n in node_names(summarising) if "Summarization" in n] == [
        "SummarizationMiddleware.before_model"
    ]
    assert (
        service.steps_per_loop(summarising) == service.steps_per_loop(plain) + 1
    )  # and the step limit follows


def conversation(summary_text, monkeypatch):
    """Three questions on one thread, with summarisation forced to happen. Returns the third answer and the final messages."""
    monkeypatch.setattr(config, "SUMMARY_KEEP_MESSAGES", 2)
    main = ScriptedModel(
        replies=[
            AIMessage(content="Noted."),
            AIMessage(content="Noted again."),
            AIMessage(content="OTIF was 73.1% last quarter."),
        ]
    )
    summariser = ScriptedModel(replies=[AIMessage(content=summary_text) for _ in range(3)])
    agent = build_radar_agent(
        model=main, checkpointer=InMemorySaver(), summary_model=summariser, summary_tokens=10
    )
    service.ask(agent, "Our OTIF last quarter was 73.1 percent, remember it.", "s", P_STEWARD)
    service.ask(agent, "And the quarter before was different.", "s", P_STEWARD)
    answer = service.ask(agent, "What was last quarter's OTIF?", "s", P_STEWARD)["answer"]
    return answer, agent.get_state(service._config("s", agent)).values["messages"]


def test_a_summary_replaces_old_messages_and_its_numbers_still_count_as_evidence(monkeypatch):
    answer, messages = conversation(
        "SUMMARY: the user said OTIF last quarter was 73.1%.", monkeypatch
    )
    assert any(
        "SUMMARY: the user said OTIF last quarter was 73.1%" in str(m.content) for m in messages
    )
    assert not any(
        "Our OTIF last quarter was 73.1 percent" in str(m.content) for m in messages
    )  # the original question is gone
    assert "(Check:" not in answer  # 73.1 is still backed, by the summary


def test_a_summary_that_drops_a_number_makes_the_number_check_flag_the_later_answer(monkeypatch):
    """The honest cost of summarising, and the reason it is off by default: lost numbers cannot be verified any more."""
    answer, _ = conversation("SUMMARY: nothing important was said.", monkeypatch)
    assert "(Check:" in answer and "73.1" in answer


def test_with_the_old_fixed_limit_the_same_question_would_have_been_cut_off(monkeypatch):
    """This is what the bug looked like: no error, only 'I stopped because ...' after a perfectly normal 5-round question."""
    monkeypatch.setattr(
        service, "steps_per_loop", lambda agent: service.DEFAULT_STEPS_PER_LOOP
    )  # the old assumption: 4 steps per loop
    assert "I stopped because" in run(5, thread="old")["answer"]
