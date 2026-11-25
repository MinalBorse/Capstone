# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The generated data must be repeatable, complete, and must really contain the planted problems."""

from datasets.ebike.generate import simulate

EXPECTED_TABLES = {
    "plants",
    "vendors",
    "materials",
    "bom",
    "info_records",
    "material_plant",
    "material_changes",
    "customers",
    "purchase_orders",
    "inspection_lots",
    "production_orders",
    "consumption",
    "production_costs",
    "sales_orders",
    "deliveries",
    "stock_snapshot",
}

DEMONSTRATION_TABLES = {
    "machine_downtime",
    "safety_inspections",
    "near_misses",
}  # invented demonstration data, added in batch E


def test_all_tables_exist_and_are_not_empty(raw_tables):
    extra = set(raw_tables) - EXPECTED_TABLES
    assert set(raw_tables) >= EXPECTED_TABLES
    assert (
        extra in (set(), DEMONSTRATION_TABLES)
    )  # none of the three invented maintenance and safety tables (a database made before batch E) or all three (after regenerating), never some of them
    assert all(len(frame) > 0 for name, frame in raw_tables.items() if name != "material_changes")


def test_same_seed_gives_the_same_data(raw_tables):
    tables, key = simulate("dev", 42)  # a second run with the same seed
    assert len(tables["production_orders"]) == len(raw_tables["production_orders"])
    assert len(tables["purchase_orders"]) == len(raw_tables["purchase_orders"])
    assert len(key) == 5


def test_there_are_duplicate_purchase_rows_to_clean(raw_tables):
    po = raw_tables["purchase_orders"]
    assert po.duplicated(subset=["po_id", "po_item"]).sum() > 0  # the planted mess


def test_incident_1_vendor_lead_time_rises(tables):
    po = tables["purchase_orders"]
    mine = po[(po["material_id"] == "R06") & po["goods_receipt_date"].notna()]
    before = mine[mine["order_date"] < "2025-11-28"]["lead_time_days"].mean()
    after = mine[mine["order_date"] > "2026-01-01"]["lead_time_days"].mean()
    assert after - before > 6  # planted: +9 days


def test_incident_2_scrap_spikes_on_the_bad_batch(tables):
    prod = tables["production_orders"]
    f03 = prod[prod["material_id"] == "F03"]
    bad = f03[(f03["actual_start"] >= "2026-02-20") & (f03["actual_start"] <= "2026-03-04")]
    normal = f03[f03["actual_start"] < "2026-02-01"]
    assert bad["qty_scrap"].sum() / bad["qty_started"].sum() > 0.04
    assert normal["qty_scrap"].sum() / normal["qty_started"].sum() < 0.03


def test_incident_4_price_jumps(tables):
    po = tables["purchase_orders"]
    r10 = po[po["material_id"] == "R10"]
    assert (
        r10[r10["order_date"] > "2026-06-15"]["unit_price"].mean()
        > 1.10 * r10[r10["order_date"] < "2026-05-01"]["unit_price"].mean()
    )


def test_incident_5_wrong_planned_lead_time(tables):
    po = tables["purchase_orders"]
    mine = po[
        (po["material_id"] == "R04") & (po["plant_id"] == "P1") & (po["order_date"] > "2026-03-15")
    ]
    assert (mine["planned_lead_days"] == 3).all()  # the wrong master data
    assert mine["lead_time_days"].median() > 10  # the real lead time


def test_incident_3_stock_nearly_runs_out_during_the_surge(tables):
    snap = tables["stock_snapshot"].merge(tables["material_plant"], on=["material_id", "plant_id"])
    surge = snap[
        (snap["plant_id"] == "P3")
        & (snap["material_id"] == "R13")
        & (snap["snapshot_date"] >= "2026-03-28")
        & (snap["snapshot_date"] <= "2026-04-25")
    ]
    assert (
        surge["stock_qty"] / surge["safety_stock_qty"]
    ).min() < 0.25  # far below half of safety stock


def test_the_clean_window_is_quiet(tables):
    prod = tables["production_orders"]
    early = prod[prod["actual_start"] < "2025-10-01"]
    assert (
        (early["actual_start"] - early["planned_start"]).dt.days > 2
    ).sum() == 0  # no delayed orders


def test_answer_key_has_five_incidents_with_all_columns():
    from radar import simulator
    from radar.config import PROJECT_ROOT

    key = simulator.load_answer_key(PROJECT_ROOT / "datasets" / "ebike" / "answer_key_dev.csv")
    assert [r["incident_id"] for r in key] == ["I1", "I2", "I3", "I4", "I5"]
    assert {"entities", "expected_alert_type", "start_date", "window_end", "true_cause"} <= set(
        key[0]
    )
