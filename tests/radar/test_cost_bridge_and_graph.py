# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The cost bridge must add up exactly, and the investigation graph must name the planted causes."""

import pandas as pd
import pytest

from radar import cost_bridge, detectors
from radar import investigation_graph as ig
from radar.alerts import Alert


@pytest.mark.parametrize(
    "product,a,b",
    [
        ("F03", "2026-01", "2026-02"),
        ("F03", "2026-04", "2026-08"),
        ("F04", "2026-04", "2026-08"),
        ("F06", "2025-11", "2025-12"),
        ("F01", "2025-12", "2026-03"),
        ("F05", "2026-02", "2026-04"),
    ],
)
def test_the_effects_add_up_to_the_total_change(tables, product, a, b):
    result = cost_bridge.cost_bridge(tables, product, a, b)
    assert abs(result["change"] - result["sum_of_effects"]) < 0.003  # rounding only


def test_scrap_is_the_top_driver_of_the_scrap_incident(tables):
    result = cost_bridge.cost_bridge(tables, "F03", "2026-01", "2026-02")
    assert {e["kind"] for e in result["effects"][:2]} == {"scrap_material", "scrap_conversion"}


def test_price_of_r10_is_the_top_driver_of_the_price_incident(tables):
    for product in ("F03", "F04"):
        result = cost_bridge.cost_bridge(tables, product, "2026-04", "2026-08")
        assert result["effects"][0]["driver"] == "Price of R10"


def test_an_empty_month_gives_an_error_not_a_crash(tables):
    assert "error" in cost_bridge.cost_bridge(tables, "F03", "2024-01", "2026-02")


# ---- the investigation graph -------------------------------------------------
def _alert(tables, rule, day, alert_type, entity):
    found = [
        a
        for a in rule(tables, pd.Timestamp(day))
        if a["alert_type"] == alert_type and a["entity"] == entity
    ][0]
    return Alert(
        alert_id="t",
        alert_type=alert_type,
        entity=entity,
        department=found["department"],
        severity=found["severity"],
        first_detected=found["as_of"],
        message=found["message"],
        evidence=found["evidence"],
    ).model_dump()


CASES = [  # (rule, day, type, entity, true cause)
    (detectors.detect_leadtime_drift, "2026-01-25", "LEADTIME_DRIFT", "V04|R06", "vendor_slowdown"),
    (detectors.detect_scrap_spike, "2026-02-25", "SCRAP_SPIKE", "F03", "bad_batch"),
    (detectors.detect_price_jump, "2026-06-10", "PRICE_JUMP", "V07|R10", "price_increase"),
    (
        detectors.detect_master_data_gap,
        "2026-02-27",
        "MASTER_DATA_LEADTIME_GAP",
        "P1|R04",
        "master_data_error",
    ),
    (
        detectors.detect_stock_cover_breach,
        "2026-04-16",
        "STOCK_COVER_BREACH",
        "P3|R13",
        "demand_surge",
    ),
]


@pytest.mark.parametrize("rule,day,alert_type,entity,cause", CASES)
def test_the_graph_names_the_planted_cause(tables, rule, day, alert_type, entity, cause):
    graph = ig.build_investigation_graph(tables)
    run = ig.investigate(graph, _alert(tables, rule, day, alert_type, entity))
    assert run["ranking"][0]["cause"] == cause
    assert run["verdict"] == "report"


def test_specialists_ran_in_parallel_and_their_findings_were_merged(tables):
    """The reducer (operator.add) keeps the findings of ALL branches instead of only the last one."""
    graph = ig.build_investigation_graph(tables)
    run = ig.investigate(
        graph,
        _alert(
            tables,
            detectors.detect_stock_cover_breach,
            "2026-04-16",
            "STOCK_COVER_BREACH",
            "P3|R13",
        ),
    )
    assert (
        len({f["specialist"] for f in run["findings"]}) >= 2
    )  # more than one specialist wrote to the shared list


def test_an_unclear_alert_goes_to_a_human(tables):
    """The conditional edge: with no clear cause the verdict is human_review."""
    graph = ig.build_investigation_graph(tables)
    vague = Alert(
        alert_id="v",
        alert_type="STOCK_COVER_BREACH",
        entity="P2|R09",
        department="Logistics",
        severity="warn",
        first_detected="2025-11-15",
        message="m",
        evidence={"plant_id": "P2", "material_id": "R09"},
    ).model_dump()
    run = ig.investigate(graph, vague)
    assert run["verdict"] == "human_review" and "human review" in run["summary"]
