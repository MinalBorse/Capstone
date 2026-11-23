# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""Each rule must fire on its planted problem, stay quiet in the clean window, and never look into the future."""

import pandas as pd

from radar import detectors


def _find(alerts, alert_type, entity):
    return [a for a in alerts if a["alert_type"] == alert_type and a["entity"] == entity]


def test_leadtime_drift_is_found(tables):
    assert _find(
        detectors.detect_leadtime_drift(tables, pd.Timestamp("2026-01-25")),
        "LEADTIME_DRIFT",
        "V04|R06",
    )


def test_scrap_spike_is_found_and_names_a_suspect_batch(tables):
    hits = _find(
        detectors.detect_scrap_spike(tables, pd.Timestamp("2026-02-25")), "SCRAP_SPIKE", "F03"
    )
    assert hits and hits[0]["evidence"]["suspect_vendor"] == "V06"


def test_stock_breach_is_found(tables):
    assert detectors.detect_stock_cover_breach(tables, pd.Timestamp("2026-04-16"))


def test_price_jump_is_found(tables):
    hit = _find(
        detectors.detect_price_jump(tables, pd.Timestamp("2026-06-10")), "PRICE_JUMP", "V07|R10"
    )
    assert hit and hit[0]["evidence"]["change_pct"] > 0.08


def test_master_data_gap_is_found_on_the_day(tables):
    hit = _find(
        detectors.detect_master_data_gap(tables, pd.Timestamp("2026-02-27")),
        "MASTER_DATA_LEADTIME_GAP",
        "P1|R04",
    )
    assert hit and hit[0]["severity"] == "urgent"


def test_harmless_master_data_changes_are_ignored(tables):
    for day in ("2025-10-10", "2025-10-30"):  # the two small, sensible changes
        assert detectors.detect_master_data_gap(tables, pd.Timestamp(day)) == []


def test_everything_is_quiet_in_the_clean_window(tables):
    for day in pd.date_range("2025-10-01", "2025-11-15", freq="5D"):
        assert detectors.run_all_detectors(tables, day) == []


def test_no_peeking_into_the_future(tables):
    # a day BEFORE each incident must not show it
    assert not _find(
        detectors.detect_price_jump(tables, pd.Timestamp("2026-05-20")), "PRICE_JUMP", "V07|R10"
    )
    assert not detectors.detect_master_data_gap(tables, pd.Timestamp("2026-02-20"))
    assert not _find(
        detectors.detect_scrap_spike(tables, pd.Timestamp("2026-02-15")), "SCRAP_SPIKE", "F03"
    )


def test_prepare_removes_duplicate_purchase_rows(raw_tables, tables):
    assert len(tables["purchase_orders"]) < len(raw_tables["purchase_orders"])
    assert not tables["purchase_orders"].duplicated(subset=["po_id", "po_item"]).any()


def test_every_alert_has_the_same_shape(tables):
    alerts = detectors.run_all_detectors(tables, pd.Timestamp("2026-04-16"))
    for a in alerts:
        assert set(a) == {
            "alert_type",
            "entity",
            "department",
            "severity",
            "as_of",
            "message",
            "evidence",
        }
