# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Delivery performance: CTS, VC and OTIF for suppliers and customers.

What is protected here
  * the numbers are right (small cases worked out by hand, for BOTH sides)
  * no peeking into the future
  * the bridge ALWAYS adds up exactly (worked cases and 40 random data sets)
  * the signal-or-noise test behaves
  * the charts keep the fixes found by LOOKING at them (the hidden OTIF line, the labels on the target line)
  * access rules: suppliers for Purchasing and Logistics, customers for Logistics, Production gets neither
  * the old datasets are unchanged by the new generator code, and the new dataset really contains its problems
"""

import random
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from datasets.ebike import catalog as cat
from datasets.ebike import generate
from evaluation import delivery_targets as goals
from evaluation import run_delivery_eval as ev
from radar import charts, delivery, detectors, store
from radar import delivery_tools as tools
from radar import ui as radar_ui
from radar.context import RadarContext
from radar.departments import ALL_TOOLS
from radar.tools import RADAR_TOOLS

ROOT = Path(__file__).resolve().parents[2]
D = delivery.Definition()  # window -3..+1 days, quantity 98..110 percent, target 95 percent


def ts(text):
    return pd.Timestamp(text)


# ---------------------------------------------------------------- small hand-made tables
def supplier_tables():
    rows = [  # id, receipt, posting, received (ordered 100, promised 2026-03-10)
        ("A", "2026-03-10", "2026-03-10", 100),  # on the day
        ("B", "2026-03-11", "2026-03-11", 100),  # +1 day: still on time
        ("C", "2026-03-12", "2026-03-12", 100),  # +2 days: late
        ("D", "2026-03-07", "2026-03-07", 100),  # -3 days: still on time
        ("E", "2026-03-06", "2026-03-06", 100),  # -4 days: too early
        ("F", "2026-03-10", "2026-03-10", 98),  # 98 percent: in full
        ("G", "2026-03-10", "2026-03-10", 97),  # 97 percent: short
        ("H", "2026-03-10", "2026-03-10", 111),  # 111 percent: over-delivered
        ("I", "2026-03-12", "2026-03-12", 90),  # late and short
        ("J", "2026-03-10", "2026-03-20", 100),  # booked AFTER the day we look from: unknown yet
        ("K", None, None, None),  # not received at all
    ]
    po = pd.DataFrame(
        {
            "po_id": [r[0] for r in rows],
            "po_item": 10,
            "vendor_id": "V01",
            "plant_id": "P1",
            "material_id": "R01",
            "order_date": ts("2026-02-10"),
            "qty_ordered": 100.0,
            "unit_price": 2.0,
            "promised_date": ts("2026-03-10"),
            "goods_receipt_date": [ts(r[1]) if r[1] else pd.NaT for r in rows],
            "gr_posting_date": [ts(r[2]) if r[2] else pd.NaT for r in rows],
            "qty_received": [r[3] for r in rows],
            "batch_id": "B",
        }
    )
    return {
        "purchase_orders": po,
        "vendors": pd.DataFrame({"vendor_id": ["V01"], "vendor_name": ["Vendor 01"]}),
    }


def test_supplier_lines_are_worked_out_by_hand():
    lines = delivery.supplier_lines(supplier_tables(), "2026-03-15", D).set_index("document")
    assert list(lines.index) == list(
        "ABCDEFGHI"
    )  # J (booked later) and K (never received) are not known
    assert lines["otif"].to_dict() == {
        "A": True,
        "B": True,
        "C": False,
        "D": True,
        "E": False,
        "F": True,
        "G": False,
        "H": False,
        "I": False,
    }
    assert (
        lines.loc["C", "reason"] == "Late"
        and lines.loc["E", "reason"] == "Too early"
        and lines.loc["G", "reason"] == "Short"
    )
    assert (
        lines.loc["H", "reason"] == "Over-delivered"
        and lines.loc["I", "reason"] == "Late and short"
    )
    k = delivery.kpis(lines)
    assert (
        k["lines"] == 9
        and k["otif"] == pytest.approx(4 / 9)
        and k["cts"] == pytest.approx(6 / 9)
        and k["vc"] == pytest.approx(6 / 9)
    )
    assert k["late_lines"] == 2 and k["avg_days_late"] == pytest.approx(2.0)


def test_a_wider_window_changes_the_answer_exactly_as_expected():
    wide = delivery.Definition(early_days=5, late_days=2)
    lines = delivery.supplier_lines(supplier_tables(), "2026-03-15", wide).set_index("document")
    assert (
        lines.loc["C", "otif"] and lines.loc["E", "otif"]
    )  # +2 days and -4 days now fit the window


def customer_tables():
    orders = [  # id, due, qty
        ("S1", "2026-03-10", 10),
        ("S2", "2026-03-10", 10),
        ("S3", "2026-03-10", 10),
        ("S4", "2026-03-10", 10),
        ("S5", "2026-03-01", 10),
        ("S6", "2026-03-15", 10),
        ("S7", "2026-03-20", 10),
        ("S8", "2026-03-05", 10),
    ]
    shipped = {
        "S1": ("2026-03-05", 10),
        "S2": ("2026-03-11", 10),
        "S3": ("2026-03-12", 10),
        "S4": ("2026-03-08", 9),
        "S8": ("2026-03-20", 10),
    }
    so = pd.DataFrame(
        {
            "sales_order_id": [o[0] for o in orders],
            "customer_id": "C1",
            "material_id": "F01",
            "qty": [o[2] for o in orders],
            "order_date": [ts(o[1]) - pd.Timedelta(days=7) for o in orders],
            "requested_date": [ts(o[1]) for o in orders],
        }
    )
    de = pd.DataFrame(
        {
            "delivery_id": [f"D{k}" for k in shipped],
            "sales_order_id": list(shipped),
            "ship_date": [ts(v[0]) for v in shipped.values()],
            "qty_shipped": [v[1] for v in shipped.values()],
            "freight_cost": 1.0,
        }
    )
    return {
        "sales_orders": so,
        "deliveries": de,
        "customers": pd.DataFrame({"customer_id": ["C1"], "customer_name": ["Customer 1"]}),
    }


def test_customer_lines_are_worked_out_by_hand_and_early_shipping_is_never_a_miss():
    lines = delivery.customer_lines(customer_tables(), "2026-03-15", D).set_index("document")
    assert set(lines.index) == {
        "S1",
        "S2",
        "S3",
        "S4",
        "S5",
        "S8",
    }  # S6 is due today (grace day), S7 is not due yet
    assert lines["otif"].to_dict() == {
        "S1": True,
        "S2": True,
        "S3": False,
        "S4": False,
        "S5": False,
        "S8": False,
    }
    assert (
        lines.loc["S1", "days_late"] == -5 and lines.loc["S1", "otif"]
    )  # shipped 5 days early: fine
    assert lines.loc["S4", "reason"] == "Short" and lines.loc["S5", "reason"] == "Not shipped"
    assert (
        lines.loc["S8", "reason"] == "Not shipped"
    )  # shipped on 03-20, which is AFTER 03-15: no peeking
    assert delivery.kpis(lines)["otif"] == pytest.approx(2 / 6)


def test_the_worst_lines_put_orders_that_never_shipped_first():
    lines = delivery.customer_lines(customer_tables(), "2026-03-15", D)
    assert delivery.worst_lines(lines, 3)["document"].tolist()[0] in ("S5", "S8")
    assert delivery.worst_lines(lines, 10).shape[0] == 4  # S3, S4, S5, S8 missed


# ---------------------------------------------------------------- no peeking, on the real data
def test_an_earlier_day_never_sees_receipts_or_shipments_of_a_later_day(tables):
    early, late = (
        delivery.supplier_lines(tables, "2026-03-01", D),
        delivery.supplier_lines(tables, "2026-09-30", D),
    )
    assert set(early["document"]) < set(late["document"])
    booked = tables["purchase_orders"].set_index("po_id")["gr_posting_date"]
    assert (booked.loc[early["document"]] <= ts("2026-03-01")).all()
    early_c, late_c = (
        delivery.customer_lines(tables, "2026-03-01", D),
        delivery.customer_lines(tables, "2026-09-30", D),
    )
    assert (
        set(early_c["document"]) < set(late_c["document"])
        and (early_c["promised_date"] <= ts("2026-03-01")).all()
    )


def test_a_definition_must_make_sense_and_describes_itself_in_correct_english():
    for bad in (
        {"early_days": -1},
        {"late_days": -1},
        {"qty_low": 0},
        {"qty_low": 1.2},
        {"qty_high": 0.9},
        {"target": 0},
        {"target": 1.5},
    ):
        with pytest.raises(ValueError):
            delivery.Definition(**bad)
    assert (
        "1 day after" in D.describe("supplier")
        and "3 days before" in D.describe("supplier")
        and "98% to 110%" in D.describe("supplier")
    )
    assert "shipping early is fine" in D.describe("customer")
    with pytest.raises(ValueError):
        delivery.lines_for({}, "nonsense", "2026-01-01")
    with pytest.raises(ValueError):
        delivery.as_timestamp("2026-13-45")


# ---------------------------------------------------------------- the bridge
def fake_lines(spec):
    """spec: list of (entity, 'YYYY-MM-DD', hit). Every flag is the same, so the bridge of otif, on_time and in_full agree."""
    return pd.DataFrame(
        {
            "entity": [s[0] for s in spec],
            "period_date": [ts(s[1]) for s in spec],
            "otif": [s[2] for s in spec],
            "on_time": [s[2] for s in spec],
            "in_full": [s[2] for s in spec],
            "days_late": 0,
        }
    )


def block(entity, day, lines, hits):
    return [(entity, day, i < hits) for i in range(lines)]


JAN, FEB = ("2026-01-01", "2026-01-31"), ("2026-02-01", "2026-02-28")


def test_the_bridge_worked_out_by_hand_when_one_vendor_gets_worse():
    spec = (
        block("A", "2026-01-10", 10, 10)
        + block("B", "2026-01-10", 10, 10)
        + block("A", "2026-02-10", 10, 5)
        + block("B", "2026-02-10", 10, 10)
    )
    b = delivery.bridge(fake_lines(spec), JAN, FEB).rows.set_index("entity")
    assert (
        b.loc["A", "total_points"] == pytest.approx(-25.0)
        and b.loc["A", "performance_points"] == pytest.approx(-25.0)
        and b.loc["A", "mix_points"] == pytest.approx(0.0)
    )
    assert b.loc["B", "total_points"] == pytest.approx(0.0)


def test_the_bridge_worked_out_by_hand_when_only_the_share_of_the_lines_changes():
    spec = (
        block("A", "2026-01-10", 10, 10)
        + block("B", "2026-01-10", 10, 5)
        + block("A", "2026-02-10", 6, 6)
        + block("B", "2026-02-10", 14, 7)
    )
    result = delivery.bridge(fake_lines(spec), JAN, FEB)
    rows = result.rows.set_index("entity")
    assert result.change_points == pytest.approx(-10.0)  # 75 percent -> 65 percent
    assert rows.loc["A", "performance_points"] == pytest.approx(0.0) and rows.loc[
        "A", "mix_points"
    ] == pytest.approx(-5.0)
    assert rows.loc["B", "performance_points"] == pytest.approx(0.0) and rows.loc[
        "B", "mix_points"
    ] == pytest.approx(-5.0)


@pytest.mark.parametrize("seed", range(40))
def test_the_bridge_always_adds_up_exactly_even_when_vendors_appear_or_disappear(seed):
    rng = random.Random(seed)
    entities = [f"E{i}" for i in range(rng.randint(2, 8))]
    rows = []
    for month in ("2026-01", "2026-02"):
        for entity in rng.sample(
            entities, rng.randint(1, len(entities))
        ):  # some vendors are missing in one period
            for _ in range(rng.randint(1, 30)):
                rows.append(
                    {
                        "entity": entity,
                        "period_date": ts(f"{month}-{rng.randint(1, 28):02d}"),
                        "otif": rng.random() < 0.7,
                        "on_time": rng.random() < 0.8,
                        "in_full": rng.random() < 0.9,
                    }
                )
    frame = pd.DataFrame(rows)
    for measure in ("otif", "on_time", "in_full"):
        assert delivery.bridge(frame, JAN, FEB, measure).check() < 1e-9


def test_the_bridge_refuses_empty_periods_and_unknown_measures_with_a_clear_message():
    frame = fake_lines(block("A", "2026-01-10", 3, 3))
    with pytest.raises(ValueError, match="after"):
        delivery.bridge(frame, JAN, FEB)
    with pytest.raises(ValueError, match="before"):
        delivery.bridge(frame, FEB, JAN)
    with pytest.raises(ValueError, match="measure"):
        delivery.bridge(frame, JAN, JAN, "nonsense")
    with pytest.raises(ValueError):
        delivery.in_period(frame, "2026-02-01", "2026-01-01")


def test_the_signal_or_noise_test():
    yes, no = pd.Series([True] * 20), pd.Series([True] * 5 + [False] * 15)
    assert delivery._noise_test(yes, no)[1] == "signal"
    assert (
        delivery._noise_test(
            pd.Series([True] * 8 + [False] * 2), pd.Series([True] * 7 + [False] * 3)
        )[1]
        == "within noise"
    )
    assert delivery._noise_test(yes, yes) == (0.0, "within noise")
    assert delivery._noise_test(pd.Series([], dtype=bool), yes)[1] == "new or gone"


def test_the_explanation_text_is_written_by_code_and_marks_chance():
    spec = (
        block("A", "2026-01-10", 20, 20)
        + block("A", "2026-02-10", 20, 5)
        + block("B", "2026-01-10", 8, 6)
        + block("B", "2026-02-10", 8, 5)
    )
    text = delivery.bridge(fake_lines(spec), JAN, FEB).as_text({"A": "Vendor A"})
    assert (
        "A Vendor A" in text and "difference" in text and "could be chance" in text
    )  # B changed only a little with 8 lines


# ---------------------------------------------------------------- tables over time
def test_the_rolling_months_use_counts_not_an_average_of_averages():
    spec = block("A", "2026-01-10", 10, 10) + block("A", "2026-02-10", 90, 0)
    frame = fake_lines(spec)
    frame["month"] = frame["period_date"].dt.strftime("%Y-%m")
    plain, rolled = delivery.monthly(frame, 1), delivery.monthly(frame, 2)
    assert plain["otif"].tolist() == [1.0, 0.0] and rolled["otif"].tolist() == [
        1.0,
        pytest.approx(0.1),
    ]  # 10 of 100, not 50 percent


def test_the_entity_table_is_worst_first_and_marks_too_few_lines():
    spec = block("GOOD", "2026-01-10", 12, 12) + block("BAD", "2026-01-10", 9, 1)
    table = delivery.by_entity(fake_lines(spec)).set_index("entity")
    assert (
        list(table.index) == ["BAD", "GOOD"]
        and bool(table.loc["BAD", "small"])
        and not bool(table.loc["GOOD", "small"])
    )


def test_the_fairness_check_names_vendors_whose_promise_is_shorter_than_reality():
    def vendor(name, promised, real, hits, n=12):
        return pd.DataFrame(
            {
                "entity": name,
                "side": "supplier",
                "otif": [i < hits for i in range(n)],
                "order_date": ts("2026-01-01"),
                "promised_date": ts("2026-01-01") + pd.Timedelta(days=promised),
                "actual_date": ts("2026-01-01") + pd.Timedelta(days=real),
            }
        )

    lines = pd.concat(
        [
            vendor("V04", 25, 34, 2),
            vendor("V05", 25, 34, 12),
            vendor("V06", 25, 34, 2, n=5),
            vendor("V07", 25, 26, 2),
        ]
    )
    notes = delivery.promise_gap(lines, D)
    assert (
        len(notes) == 1
        and notes[0].startswith("V04")
        and "25 days" in notes[0]
        and "34 days" in notes[0]
    )
    lines["side"] = "customer"
    assert delivery.promise_gap(lines, D) == []


# ---------------------------------------------------------------- the tools
BUYER, PLANNER, MAKER, BOSS = (
    RadarContext("u", "U", "analyst", d) for d in ("Purchasing", "Logistics", "Production", "All")
)


def test_every_tool_the_agent_has_is_known_to_the_department_rules():
    assert {t.name for t in RADAR_TOOLS} == ALL_TOOLS and len(
        ALL_TOOLS
    ) == 30  # 29 until 2026-11-27, when the search by meaning (find_similar_alerts) was added


def test_the_delivery_tools_obey_the_access_rules(ebike_dev_path):
    assert tools.delivery_summary_impl(BUYER, "supplier").startswith(
        "Supplier delivery performance"
    )
    assert tools.delivery_summary_impl(BUYER, "customer").startswith(
        "ERROR: customer delivery numbers are for the Logistics department"
    )
    assert "Purchasing and Logistics departments" in tools.delivery_summary_impl(MAKER, "supplier")
    for ctx in (PLANNER, BOSS):
        assert not tools.delivery_summary_impl(ctx, "supplier").startswith(
            "ERROR"
        ) and not tools.delivery_summary_impl(ctx, "customer").startswith("ERROR")
    for call in (tools.explain_delivery_change_impl, tools.worst_delivery_lines_impl):
        assert call(MAKER, "supplier").startswith("ERROR") and call(BUYER, "customer").startswith(
            "ERROR"
        )
    assert tools.delivery_summary_impl(BUYER, "nonsense").startswith("ERROR: side must be")


def test_the_tool_numbers_are_exactly_the_calculated_numbers(ebike_dev_path, tables):
    text = tools.delivery_summary_impl(BUYER, "supplier", "2026-07-03", "2026-09-30")
    now = delivery.in_period(
        delivery.supplier_lines(tables, "2026-09-30", D), "2026-07-03", "2026-09-30"
    )
    k = delivery.kpis(now)
    assert (
        f"Lines: {k['lines']}. OTIF {k['otif']:.1%}" in text
        and D.describe("supplier") in text
        and "Fairness: V04" in text
    )


def test_the_delivery_tools_reject_bad_input_with_a_helpful_message(ebike_dev_path):
    assert "not a date" in tools.delivery_summary_impl(BUYER, "supplier", "2026-13-01")
    assert "end date is before" in tools.delivery_summary_impl(
        BUYER, "supplier", "2026-09-30", "2026-01-01"
    )
    assert tools.delivery_summary_impl(PLANNER, "customer", group_by="plant").startswith(
        "ERROR: group_by"
    )
    assert tools.explain_delivery_change_impl(BUYER, "supplier", "2026-01-01").startswith(
        "ERROR: give all four dates"
    )
    assert "must end before" in tools.explain_delivery_change_impl(
        BUYER, "supplier", "2026-05-01", "2026-06-30", "2026-06-01", "2026-07-30"
    )
    assert (
        len(tools.worst_delivery_lines_impl(BUYER, "supplier", limit=999).splitlines())
        <= tools.MAX_ROWS + 1
    )


def test_the_why_tool_gives_the_exact_bridge_and_the_fairness_note(ebike_dev_path):
    text = tools.explain_delivery_change_impl(
        BOSS, "supplier", "2025-10-01", "2026-03-31", "2026-04-01", "2026-09-30"
    )
    assert (
        text.count("difference") == 1 and "V04 Vendor 04" in text and "All parts add up to" in text
    )
    assert "Fairness: V04" in text


def test_the_tool_and_the_page_show_the_same_numbers_for_a_past_period(ebike_dev_path, tables):
    """Regression: the tool used to look from the END of an old period and printed other numbers than the page."""
    lines = delivery.in_period(
        delivery.supplier_lines(tables, "2026-09-30", D), "2026-01-01", "2026-03-31"
    )  # the page's way: look from today
    k = delivery.kpis(lines)
    text = tools.delivery_summary_impl(BUYER, "supplier", "2026-01-01", "2026-03-31")
    assert f"Lines: {k['lines']}. OTIF {k['otif']:.1%}" in text and "as known on 2026-09-30" in text
    page_bridge = delivery.bridge(
        delivery.supplier_lines(tables, "2026-09-30", D),
        ("2025-10-01", "2025-12-31"),
        ("2026-02-01", "2026-04-30"),
    )
    assert f"to {page_bridge.otif_after:.1%}" in tools.explain_delivery_change_impl(
        BOSS, "supplier", "2025-10-01", "2025-12-31", "2026-02-01", "2026-04-30"
    )


# ---------------------------------------------------------------- the charts (regressions found by looking at them)
def datasets_of(chart):
    return chart.to_dict()["datasets"]


def test_the_trend_chart_draws_otif_last_so_it_is_never_hidden_and_marks_the_target(tables):
    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    spec = charts.trend_chart(delivery.monthly(lines, 3), 0.95).to_dict()
    measures = [
        spec["datasets"][layer["data"]["name"]][0]["measure"]
        for layer in spec["layer"]
        if layer.get("mark", {}).get("type") == "line"
    ]
    assert measures == [
        "In full",
        "On time",
        "On time and in full",
    ]  # the main measure is drawn on top
    rule = next(layer for layer in spec["layer"] if layer.get("mark", {}).get("type") == "rule")
    assert spec["datasets"][rule["data"]["name"]][0]["target"] == 0.95


def test_the_entity_chart_keeps_its_labels_clear_of_the_target_line(tables):
    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    table = delivery.by_entity(lines)
    data = next(
        rows
        for rows in datasets_of(charts.entity_chart(table, 0.95)).values()
        if "label_x" in rows[0]
    )
    assert len(data) == len(table) and all(
        row["label_x"] > 1.0 for row in data
    )  # labels sit right of 100 percent, so right of the target
    assert {row["status"] for row in data} <= set(charts.STATUS_COLOURS)


def test_the_status_words_follow_the_target():
    assert (
        charts.status(0.96, 0.95) == "On target" and charts.status(0.90, 0.95) == "Close to target"
    )
    assert (
        charts.status(0.80, 0.95) == "Below target"
        and charts.status(None, 0.95) == "No data"
        and charts.status(float("nan"), 0.95) == "No data"
    )


def test_the_heat_map_writes_a_number_in_every_cell_with_enough_lines(tables):
    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    data = next(
        rows
        for rows in datasets_of(charts.heatmap_chart(delivery.heatmap_data(lines), 0.95)).values()
        if "cell" in rows[0]
    )
    assert all((row["cell"] == "") == (row["lines"] < 3) for row in data)


def test_the_lateness_chart_counts_every_shipped_line_and_marks_the_window_per_side(tables):
    sup = delivery.supplier_lines(tables, "2026-09-30", D)
    rows = next(
        r
        for r in datasets_of(charts.lateness_chart(sup, 3, 1, "supplier")).values()
        if "where" in r[0]
    )
    marks = {r["days"]: r["where"] for r in rows}
    assert sum(r["lines"] for r in rows) == len(sup)
    assert marks[-3] == "Inside the window" and marks[-4] == "Outside the window"
    cus = delivery.customer_lines(tables, "2026-09-30", D)
    rows = next(
        r
        for r in datasets_of(charts.lateness_chart(cus, 3, 1, "customer")).values()
        if "where" in r[0]
    )
    marks = {r["days"]: r["where"] for r in rows}
    assert marks[-10] == "Inside the window" and marks[2] == "Outside the window"


def test_the_reasons_chart_counts_exactly_the_missed_lines(tables):
    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    rows = next(iter(datasets_of(charts.reasons_chart(lines)).values()))
    assert sum(r["lines"] for r in rows) == int((~lines["otif"]).sum())


def test_the_bridge_chart_carries_the_signal_flag_so_noise_can_be_drawn_pale(tables):
    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    result = delivery.bridge(lines, ("2025-10-01", "2025-12-31"), ("2026-02-01", "2026-04-30"))
    spec = charts.bridge_chart(result.rows).to_dict()
    assert any(
        "signal" in row for rows in spec["datasets"].values() for row in rows
    ) and "0.35" in str(spec)


# ---------------------------------------------------------------- the tiles
def test_the_tiles_escape_text_clamp_the_bar_and_say_the_status_in_words():
    html_text = radar_ui.delivery_tiles_html(
        [
            {
                "label": "<b>x</b>",
                "rate": 1.4,
                "target": 0.95,
                "change": -4.2,
                "previous_label": "the 90 days before",
            }
        ]
    )
    assert "<b>x</b>" not in html_text and "&lt;b&gt;" in html_text
    assert (
        "width:100.0%" in html_text
        and "left:95.0%" in html_text
        and "On target" in html_text
        and "down 4.2 points vs the 90 days before" in html_text
    )
    low = radar_ui.delivery_tiles_html([{"label": "OTIF", "rate": -0.2, "target": 0.95}])
    assert "width:0.0%" in low and "Below target" in low
    none = radar_ui.delivery_tiles_html([{"label": "OTIF", "rate": None, "target": 0.95}])
    assert "no data" in none and "No data" in none
    count = radar_ui.delivery_tiles_html([{"label": "Lines", "value": 215, "caption": "62 late"}])
    assert "215" in count and "62 late" in count and "rr-bar" not in count


def test_the_status_colours_are_readable_on_white():
    def lum(c):
        ch = [int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in ch]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    def ratio(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    for colour in (charts.GOOD, charts.WARN, charts.BAD):
        assert (
            ratio(colour, "#FFFFFF") >= 4.5 and ratio(colour, "#E9EAEC") >= 3.0
        )  # as text on white, and as a bar on its grey track


# ---------------------------------------------------------------- the page
def run_page(user_id):
    at = AppTest.from_file(str(ROOT / "views" / "radar_delivery.py"), default_timeout=60)
    at.session_state["user_id"] = user_id
    return at.run()


def make_user(user_id, role="manager", department=None):
    memory.create_user(user_id, user_id.title(), "secret12345", role)
    if department:
        store.set_profile(user_id, department, "analyst")


def test_each_department_sees_only_the_tabs_it_may(ebike_dev_path):
    make_user("buyer", department="Purchasing")
    make_user("planner", department="Logistics")
    make_user("maker", department="Production")
    make_user("root", "admin")
    assert [t.label for t in run_page("buyer").tabs] == ["Suppliers (purchase orders)"]
    assert [t.label for t in run_page("planner").tabs] == [
        "Suppliers (purchase orders)",
        "Customers (sales orders)",
    ]
    assert [t.label for t in run_page("root").tabs] == [
        "Suppliers (purchase orders)",
        "Customers (sales orders)",
    ]
    at = run_page("maker")
    assert (
        not at.exception
        and any("Purchasing and Logistics" in i.value for i in at.info)
        and not at.tabs
    )


def test_the_page_draws_the_tiles_and_all_six_charts_per_tab(ebike_dev_path):
    make_user("buyer", department="Purchasing")
    at = run_page("buyer")
    assert not at.exception, at.exception
    assert (
        len(at.get("vega_lite_chart")) == 6 and len(at.dataframe) == 2
    )  # the table of what changed, and the worst lines
    page = " ".join(m.value for m in at.markdown)
    captions = " ".join(c.value for c in at.caption)
    assert (
        page.count("rr-kpi'>")
        == 6  # four tiles at the top, plus Before and After of 'What changed?' (its third tile is green or red)
        and "Below target" in page
        and "Definition: on time = received from 3 days before" in captions
    )


def test_changing_the_target_changes_the_status_words(ebike_dev_path):
    make_user("buyer", department="Purchasing")
    at = run_page("buyer")
    assert "Below target" in " ".join(m.value for m in at.markdown)
    at.slider(key="dlv_target").set_value(60).run()
    page = " ".join(m.value for m in at.markdown)
    assert not at.exception and "On target" in page and "target 60%" in page


# ---------------------------------------------------------------- the generator and the third dataset
@pytest.fixture(scope="module")
def simulated():
    return {
        name: generate.simulate(name, seed)
        for name, seed in (("dev", 42), ("heldout", 7), ("validation", 2026))
    }


FINGERPRINTS = {
    "dev": {
        "po_rows": 1015,
        "po_received": 1428360.8,
        "so_rows": 7680,
        "so_qty": 126712,
        "del_rows": 7608,
        "del_qty": 125576,
        "stock_sum": 24121518.5,
    },
    "heldout": {
        "po_rows": 1012,
        "po_received": 1438210.2,
        "so_rows": 7680,
        "so_qty": 126804,
        "del_rows": 7580,
        "del_qty": 125232,
        "stock_sum": 26341397.5,
    },
}


def fingerprint(tables):
    po = tables["purchase_orders"]
    return {
        "po_rows": len(po),
        "po_received": round(float(po["qty_received"].sum()), 1),
        "so_rows": len(tables["sales_orders"]),
        "so_qty": int(tables["sales_orders"]["qty"].sum()),
        "del_rows": len(tables["deliveries"]),
        "del_qty": int(tables["deliveries"]["qty_shipped"].sum()),
        "stock_sum": round(float(tables["stock_snapshot"]["stock_qty"].sum()), 1),
    }


@pytest.mark.parametrize("name", ["dev", "heldout"])
def test_the_new_generator_code_did_not_change_the_old_datasets(simulated, name):
    tables, key = simulated[name]
    assert fingerprint(tables) == FINGERPRINTS[name]
    assert [row["incident_id"] for row in key] == [
        "I1",
        "I2",
        "I3",
        "I4",
        "I5",
    ]  # no new incident leaked into them


def test_the_validation_dataset_contains_the_two_new_planted_problems(simulated):
    tables, key = simulated["validation"]
    tables = detectors.prepare(tables)
    ids = {row["incident_id"]: row for row in key}
    assert ids["I6"]["incident_type"] == "SHORT_SHIPMENT" and ids["I6"]["entities"] == "V05"
    assert ids["I7"]["incident_type"] == "CUSTOMER_HOLD" and ids["I7"]["entities"] == "C012"
    start, plan = pd.Timestamp(*cat.START_DATE), cat.INCIDENT_PLANS["validation"]
    po = tables["purchase_orders"].copy()
    po["goods_receipt_date"] = pd.to_datetime(po["goods_receipt_date"])
    po = po[(po["vendor_id"] == "V05") & po["qty_received"].notna()]
    fill = po["qty_received"] / po["qty_ordered"]
    day = (po["goods_receipt_date"] - start).dt.days
    inside = (day >= plan["I6"]["from_day"]) & (day <= plan["I6"]["to_day"])
    assert (
        inside.sum() >= 5
        and ((fill[inside] - 0.8).abs() < 0.01).all()
        and (fill[~inside] >= 0.98).all()
    )
    orders = tables["sales_orders"].merge(tables["deliveries"], on="sales_order_id", how="left")
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    orders["ship_date"] = pd.to_datetime(orders["ship_date"])
    placed = (orders["order_date"] - start).dt.days
    held = orders[
        (orders["customer_id"] == "C012")
        & (placed >= plan["I7"]["from_day"])
        & (placed <= plan["I7"]["to_day"])
    ]
    release = start + pd.Timedelta(days=plan["I7"]["release_day"])
    assert (
        len(held) >= 10 and (held["ship_date"].isna() | (held["ship_date"] >= release)).all()
    )  # nothing of theirs shipped before the release
    others = orders[
        (orders["customer_id"] != "C012")
        & (placed >= plan["I7"]["from_day"])
        & (placed <= plan["I7"]["to_day"])
    ]
    assert (
        others["ship_date"] <= others["order_date"] + pd.Timedelta(days=7)
    ).mean() > 0.8  # everybody else was served normally


# ---------------------------------------------------------------- the evaluation
def test_the_evaluation_applies_the_pre_registered_targets_to_the_validation_dataset():
    outcome = ev.evaluate(datasets=(("validation", 2026),))
    frame, verdicts = outcome["rows"], outcome["verdicts"]
    assert set(verdicts) == set(goals.TARGETS)
    assert verdicts["T1_exact"] and verdicts["T2_short_vendor"] and verdicts["T3_held_customer"]
    assert frame[frame["comparison"].str.startswith("I6")]["planted"].tolist() == ["V05"]
    assert frame[frame["comparison"].str.startswith("I7")]["planted"].tolist() == ["C012"]
    assert (frame["check"] < goals.EXACT_TOLERANCE).all()
    text = ev.report(outcome)
    assert "NOT pre-registered" in text and all(key in text for key in goals.TARGETS)


def test_the_saved_evaluation_report_lists_every_target_with_a_verdict_and_labels_the_safeguard():
    text = (ROOT / "evaluation" / "results" / "delivery_eval.md").read_text(encoding="utf-8")
    assert all(f"| {key}:" in text for key in goals.TARGETS)
    assert text.count("**PASS**") + text.count("**FAIL**") == len(
        goals.TARGETS
    )  # nothing is dropped or hidden
    assert "Added after T5 failed (NOT pre-registered)" in text


# ---------------------------------------------------------------- the 'What changed?' section, redesigned on 2026-11-26 (the names were cut off and the text was a wall)
def test_the_what_changed_chart_names_every_bar_in_full_writes_its_number_and_colours_it_by_direction(
    tables,
):
    import re

    lines = delivery.supplier_lines(tables, "2026-09-30", D)
    result = delivery.bridge(lines, ("2025-10-01", "2025-12-31"), ("2026-02-01", "2026-04-30"))
    spec = charts.bridge_chart(result.rows, {"V04": "Vendor 04 Cells"}).to_dict()
    text = str(spec)
    assert "'labelLimit': 320" in text  # a long name is not cut off
    marks = [
        layer["mark"]["type"] if isinstance(layer["mark"], dict) else layer["mark"]
        for layer in spec["layer"]
    ]
    assert (
        marks.count("text") == 2 and "bar" in marks and "rule" in marks
    )  # the bars, their numbers on both sides of zero, and the zero line
    rows = next(rows for rows in spec["datasets"].values() if rows and "label" in rows[0])
    assert rows and all(
        re.fullmatch(r"[+-]\d+\.\d", row["label"]) for row in rows
    )  # every bar carries its number with a sign
    for row in rows:
        expected = {"within noise": "Could be chance", "new or gone": "New or gone"}.get(
            row["signal"], "Worse" if row["total_points"] < 0 else "Better"
        )
        assert row["kind"] == expected
    assert (
        charts.BAD in text
        and charts.GOOD in text
        and "Its own performance" in text
        and "Lines before" in text
    )  # red and green, and the split is in the tooltip


def test_the_change_table_puts_the_worst_first_with_a_symbol_a_word_and_a_marker_for_chance():
    import pandas as pd

    rows = pd.DataFrame(
        {
            "entity": ["A", "B", "C"],
            "total_points": [0.6, -2.7, 0.0],
            "performance_points": [0.5, -2.8, 0.0],
            "mix_points": [0.1, 0.1, 0.0],
            "signal": ["within noise", "signal", "new or gone"],
            "otif_before": [0.8, 0.9, float("nan")],
            "otif_after": [0.85, 0.7, 0.5],
            "lines_before": [10, 30, 0],
            "lines_after": [11, 30, 4],
        }
    )
    table = radar_ui.change_table(rows, {"B": "Vendor B"}, "Vendor")
    assert list(table["Vendor"]) == ["B Vendor B", "C", "A"]  # the worst first
    assert list(table["Trend"]) == ["▼ Worse", "– No change", "▲ Better"]  # a symbol AND a word
    assert list(table["Reading"]) == ["Likely real", "New or gone", "⚠ Could be chance"]
    assert (
        table.loc[0, "Change"] == -2.7
        and table.loc[0, "Lines"] == "30 → 30"
        and table.loc[0, "Before"] == 90
    )
    assert round(float(table["Change"].sum()), 1) == round(
        float(rows["total_points"].sum()), 1
    )  # the rows still add up
    assert all(
        abs(c - (o + s)) < 0.11
        for c, o, s in zip(table["Change"], table["Own"], table["Share"], strict=True)
    )  # Change = Own + Share, as the page says


def test_a_tile_can_be_green_for_better_and_red_for_worse_and_an_unknown_tone_is_ignored():
    from app.ui import styles

    html_text = radar_ui.kpi_html(
        [
            {"label": "a", "value": "▲ +0.3 points", "tone": "good"},
            {"label": "b", "value": "▼ -1.0 points", "tone": "urgent"},
            {"label": "c", "value": "x", "tone": "<evil>"},
        ]
    )
    assert (
        "rr-kpi rr-kpi-good" in html_text
        and "rr-kpi rr-kpi-urgent" in html_text
        and "evil" not in html_text
    )
    assert ".rr-kpi-good .rr-kpi-value" in styles.FACTORY_CSS


def test_the_what_changed_section_has_tiles_a_warning_or_an_all_clear_a_table_a_download_and_its_words(
    ebike_dev_path,
):
    make_user("root", "admin")
    at = run_page("root")
    assert not at.exception, at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Before ·" in text and "After ·" in text and " points" in text  # the three tiles
    assert any("could be chance" in w.value for w in at.warning) or any(
        "larger than the usual swing" in s.value for s in at.success
    )
    labels = [e.label for e in at.expander]
    assert "How to read this" in labels and "The same in words" in labels
    assert (
        "Biggest drops" in text or "No entity lowered" in text
    )  # the exact words are still on the page, folded away
    assert any("Trend" in list(frame.value.columns) for frame in at.dataframe)
    assert len(at.get("download_button")) >= 1
