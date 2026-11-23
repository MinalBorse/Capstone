# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Run the agent with a REAL SQLite checkpointer, the same kind the app uses.

WHY THIS FILE EXISTS
    The first version only tested the agent with an in-memory saver. In the real app the agent saves every
    step to SQLite, which refuses numpy numbers ("Type is not msgpack serializable: numpy.float64").
    The cause-finder graph runs INSIDE a tool, so it inherited that checkpointer and tried to save numpy
    numbers. These tests would have caught it. They now guard against it (and against anything similar).
"""

import sqlite3

import pandas as pd
import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from radar import agent as agent_module
from radar import detectors, service, store
from radar import investigation_graph as ig
from radar.alerts import Alert
from radar.context import RadarContext
from tests.fake_model import ScriptedModel, tool_call

ADMIN = RadarContext("root", "Admin", "admin", "All")
STEWARD = RadarContext("maria", "Maria Keller", "steward", "Purchasing")

CASES = [  # (rule, day, type, entity)
    (detectors.detect_leadtime_drift, "2026-01-25", "LEADTIME_DRIFT", "V04|R06"),
    (detectors.detect_scrap_spike, "2026-02-25", "SCRAP_SPIKE", "F03"),
    (detectors.detect_price_jump, "2026-06-10", "PRICE_JUMP", "V07|R10"),
    (detectors.detect_master_data_gap, "2026-02-27", "MASTER_DATA_LEADTIME_GAP", "P1|R04"),
    (detectors.detect_stock_cover_breach, "2026-04-16", "STOCK_COVER_BREACH", "P3|R13"),
]


def sqlite_agent(replies):
    """An agent with the scripted fake AI and a REAL SqliteSaver (in memory, but the real serializer)."""
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    return agent_module.build_radar_agent(
        model=ScriptedModel(replies=list(replies)), checkpointer=SqliteSaver(connection)
    )


def saved_alert(tables, rule, day, alert_type, entity) -> Alert:
    """Make a REAL alert from the rule (so its evidence has pandas numbers in it) and store it."""
    found = [
        a
        for a in rule(tables, pd.Timestamp(day))
        if a["alert_type"] == alert_type and a["entity"] == entity
    ][0]
    alert = Alert(
        alert_id=f"{alert_type}:{entity}:{found['as_of']}",
        alert_type=alert_type,
        entity=entity,
        department=found["department"],
        severity=found["severity"],
        first_detected=found["as_of"],
        message=found["message"],
        evidence=found["evidence"],
    )
    store.save_alerts([alert])
    return alert


@pytest.mark.parametrize("rule,day,alert_type,entity", CASES)
def test_investigate_alert_works_inside_the_agent_for_every_alert_type(
    tables, rule, day, alert_type, entity
):
    alert = saved_alert(tables, rule, day, alert_type, entity)
    agent = sqlite_agent(
        [
            tool_call("investigate_alert", {"alert_id": alert.alert_id}, "c1"),
            AIMessage(content="done"),
        ]
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "why did this happen?"}]},
        config={"configurable": {"thread_id": "t"}},
        context=ADMIN,
    )
    tool_text = [m.content for m in result["messages"] if m.type == "tool"][0]
    assert result["messages"][-1].content == "done"
    assert "cause" in tool_text.lower() or "human review" in tool_text.lower()


def test_every_tool_works_through_the_sqlite_checkpointer(tables):
    alert = saved_alert(tables, *CASES[0])
    replies = [
        tool_call("list_open_alerts", {}, "c1"),
        tool_call("get_alert_details", {"alert_id": alert.alert_id}, "c2"),
        tool_call("investigate_alert", {"alert_id": alert.alert_id}, "c3"),
        tool_call(
            "run_radar_sql",
            {"query": "SELECT material_id, unit_price FROM purchase_orders LIMIT 3"},
            "c4",
        ),
        tool_call("search_glossary", {"query": "lead time"}, "c5"),
        tool_call(
            "explain_cost_change",
            {"product": "F03", "from_month": "2026-01", "to_month": "2026-02"},
            "c6",
        ),
        AIMessage(content="done"),
    ]
    result = sqlite_agent(replies).invoke(
        {"messages": [{"role": "user", "content": "check everything"}]},
        config={"configurable": {"thread_id": "t"}},
        context=ADMIN,
    )
    tool_texts = [m.content for m in result["messages"] if m.type == "tool"]
    assert len(tool_texts) == 6 and not any(t.startswith("ERROR") for t in tool_texts)


def test_email_approval_works_with_the_sqlite_checkpointer(tables):
    alert = saved_alert(tables, *CASES[2])  # the price alert
    args = {
        "alert_id": alert.alert_id,
        "subject": "Price rise",
        "body": "Price of R10 from V07 is 14% above the usual price.",
    }
    agent = sqlite_agent([tool_call("send_alert_email", args, "c1"), AIMessage(content="sent")])
    first = service.ask(agent, "email the steward", "t-sql", STEWARD)
    assert first["pending_email"] and store.list_outbox() == []  # paused, nothing sent
    service.decide(agent, "t-sql", STEWARD, approve=True)
    assert len(store.list_outbox()) == 1


@pytest.mark.parametrize("rule,day,alert_type,entity", CASES)
def test_everything_the_graph_returns_can_be_saved_by_the_checkpointer(
    tables, rule, day, alert_type, entity
):
    alert = saved_alert(tables, rule, day, alert_type, entity)
    run = ig.investigate(ig.build_investigation_graph(tables), store.get_alert(alert.alert_id))
    JsonPlusSerializer().dumps_typed(run)  # raises TypeError if a numpy number is hiding in there
    assert all(type(f["confidence"]) is float for f in run["findings"])


def test_the_rules_give_plain_python_numbers_in_their_evidence(tables):
    """Scan one day in every 12 across the whole year, so no rule can hide a numpy number."""
    for day in pd.date_range("2025-10-01", "2026-09-30", freq="12D"):
        for found in detectors.run_all_detectors(tables, day):
            for key, value in found["evidence"].items():
                assert type(value).__module__ == "builtins", (
                    f"{found['alert_type']}.{key} is {type(value)}"
                )
