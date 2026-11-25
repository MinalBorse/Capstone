# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The customer notice: an HONEST draft that the app never sends. The expected answers were WORKED OUT ON PAPER from the small factory of test_impact.py (as of 2026-03-01), with
the run-out rows of that test: F1 (made at P1) depends on R1 at P1, which is URGENT (day 5 = 2026-03-06); F3 (made at P2) depends on R1 at P2, which is BELOW SAFETY NOW;
F2 depends on R5 at P1, which is only POSSIBLE.

    open orders of F1: O1 (C1, 10 pieces, due 03-10)  -> due on or after 03-06: on the list     O6 (C3, due 03-04) -> before 03-06: not on the list
    open order of F3:  O3 (C1, 3 pieces open, due 03-12) -> due on or after 03-01: on the list
    open order of F2:  O4 (C3, due 03-15) depends only on a POSSIBLE shortage: not on the list
    so the list is O1 and O3, both for customer C1 (Alpha GmbH): 2 orders, 13 pieces, earliest due 03-10; the follow-up day is 03-08 (7 days later)
"""

import pandas as pd

from radar import desk, notice, runout
from radar.context import RadarContext
from tests.radar.test_impact import AS_OF, D, fake_runout, world

LOGISTICS = RadarContext("lena", "Lena Roth", "analyst", "Logistics")
ADMIN = RadarContext("root", "Admin", "admin", "All")


def tables(extra_orders=()):
    t = world(extra_orders=extra_orders)
    t["vendors"] = pd.DataFrame(
        {
            "vendor_id": ["V1", "V2", "V3"],
            "vendor_name": ["Vendor One Ltd", "Vendor Two Ltd", "Vendor Three Ltd"],
            "country": ["DE"] * 3,
        }
    )
    t["materials"] = pd.DataFrame(
        {
            "material_id": ["F1", "F2", "F3", "S1", "R1", "R2", "R5", "R9"],
            "material_type": ["FIN", "FIN", "FIN", "SUB", "RAW", "RAW", "RAW", "RAW"],
        }
    )
    return t


def test_the_watch_list_is_the_orders_due_on_or_after_a_likely_shortage_and_nothing_else(
    monkeypatch,
):
    fake_runout(monkeypatch)
    watch = notice.watch_orders(tables(), AS_OF)
    assert watch["sales_order_id"].tolist() == [
        "O1",
        "O3",
    ]  # not O6 (due before the shortage), not O4 (only a possible shortage)
    assert watch.set_index("sales_order_id").loc["O3", "qty_open"] == 3 and watch[
        "customer_id"
    ].tolist() == ["C1", "C1"]
    cs = notice.customers_to_inform(tables(), watch)
    assert cs == [
        {
            "customer_id": "C1",
            "customer_name": "Alpha GmbH",
            "orders": 2,
            "units": 13,
            "earliest_due": "2026-03-10",
        }
    ]


def test_an_order_that_depends_only_on_a_possible_shortage_is_never_on_the_list(monkeypatch):
    rows = [
        {
            "plant_id": "P1",
            "material_id": "R1",
            "status": "possible",
            "warning_day": None,
            "possible_day": 3,
        }
    ]
    monkeypatch.setattr(runout, "runout_rows", lambda t, a: rows)
    assert notice.watch_orders(tables(), AS_OF).empty


def test_an_order_placed_after_the_as_of_day_is_not_on_the_list(monkeypatch):
    fake_runout(monkeypatch)
    later = tables(extra_orders=[("O5", "C2", "F1", 4, D("2026-03-05"), D("2026-03-20"))])
    assert notice.watch_orders(later, AS_OF)["sales_order_id"].tolist() == ["O1", "O3"]


def test_the_draft_names_the_orders_says_it_is_a_precaution_and_holds_no_recipient(monkeypatch):
    fake_runout(monkeypatch)
    t = tables()
    draft = notice.draft_notice(t, AS_OF, "C1")
    body = draft["body"]
    assert body.startswith("Dear Alpha GmbH team,")
    assert (
        "- Order O1: F1, 10 pieces, requested for 2026-03-10" in body
        and "- Order O3: F3, 3 pieces, requested for 2026-03-12" in body
    )
    assert (
        "This is a precaution. None of your orders is delayed at this point" in body
        and "We will tell you by 2026-03-08" in body
    )
    assert (
        set(draft) == {"customer_id", "customer_name", "as_of", "subject", "body", "orders"}
        and "@" not in body
    )  # no recipient, no address
    assert notice.honesty_problems(draft, t) == []
    assert (
        notice.draft_notice(t, AS_OF, "C3") is None and notice.draft_notice(t, AS_OF, "C9") is None
    )  # nothing to say to C3; C9 does not exist


def test_a_long_list_is_cut_after_ten_orders_with_a_count_of_the_rest(monkeypatch):
    fake_runout(monkeypatch)
    extra = [(f"X{n:02d}", "C1", "F1", 1, D("2026-02-20"), D("2026-03-20")) for n in range(12)]
    draft = notice.draft_notice(tables(extra_orders=extra), AS_OF, "C1")
    assert (
        draft["body"].count("- Order ") == 10
        and "- and 4 more orders" in draft["body"]
        and len(draft["orders"]) == 14
    )  # O1, O3 and 12 more


def test_the_honesty_check_catches_every_way_a_draft_could_go_wrong(monkeypatch):
    fake_runout(monkeypatch)
    t = tables()
    good = notice.draft_notice(t, AS_OF, "C1")

    def with_body(body):
        return notice.honesty_problems({**good, "body": body}, t)

    assert any(
        "missing sentence" in p
        for p in with_body(good["body"].replace("This is a precaution.", ""))
    )
    assert any(
        "missing sentence" in p
        for p in with_body(
            good["body"].replace("None of your orders is delayed at this point", "Things are fine")
        )
    )
    assert "internal name: Vendor One Ltd" in with_body(
        good["body"] + "\nOur vendor Vendor One Ltd is slow."
    )
    assert "internal name: V1" in with_body(good["body"] + "\nV1")
    assert "internal name: R1" in with_body(good["body"] + "\nR1 is short")
    assert "forbidden word: stock" in with_body(good["body"] + "\nOur stock is low.")
    assert "forbidden word: will be late" in with_body(good["body"] + "\nOrder O1 will be late.")
    assert "forbidden word: promise" in with_body(good["body"] + "\nWe promise 2026-03-10.")
    assert "an e-mail address" in with_body(good["body"] + "\nwrite to a@b.test")
    assert "internal name: F1" not in with_body(
        good["body"]
    )  # a product id is something the customer knows from its order


def test_the_text_and_the_table_for_people(monkeypatch):
    fake_runout(monkeypatch)
    t = tables()
    cs = notice.customers_to_inform(t, notice.watch_orders(t, AS_OF))
    assert (
        notice.customers_as_text(cs, AS_OF)
        == "On 2026-03-01, 1 customer should hear from us because open orders are due on or after a likely shortage: C1 Alpha GmbH (2 orders, earliest due 2026-03-10)."
    )
    assert notice.customers_as_text([], AS_OF).startswith(
        "On 2026-03-01 no customer needs a notice"
    )
    assert list(notice.customers_frame(cs).columns) == [
        "Customer",
        "Name",
        "Orders to watch",
        "Units",
        "Earliest due",
    ]
    assert notice.notice_as_text(notice.draft_notice(t, AS_OF, "C1")).startswith(
        "Draft for C1 Alpha GmbH (NOT sent: the app never sends customer notices."
    )


def test_the_tool_lists_the_customers_or_drafts_for_one_and_only_logistics_and_admins_may_use_it(
    monkeypatch,
):
    fake_runout(monkeypatch)
    monkeypatch.setattr(desk, "_tables", lambda: tables())
    for who in (LOGISTICS, ADMIN):
        assert "C1 Alpha GmbH (2 orders" in desk.draft_customer_notice_impl(
            who, "", "2026-03-01"
        )  # no customer given: the list
        assert "Dear Alpha GmbH team," in desk.draft_customer_notice_impl(who, "C1", "2026-03-01")
    assert desk.draft_customer_notice_impl(LOGISTICS, "C3", "2026-03-01").startswith(
        "No notice is needed for C3"
    )
    assert (
        desk.draft_customer_notice_impl(LOGISTICS, "C9", "2026-03-01")
        == "ERROR: there is no customer 'C9'."
    )
    assert desk.draft_customer_notice_impl(LOGISTICS, "C1", "not a date").startswith("ERROR")
    for department in ("Purchasing", "Production"):
        assert desk.draft_customer_notice_impl(
            RadarContext("x", "X", "analyst", department), "C1", "2026-03-01"
        ).startswith("ERROR: this tool is for the Logistics department")
    from radar.departments import allowed_tools

    assert "draft_customer_notice" in allowed_tools(
        "Logistics"
    ) and "draft_customer_notice" in allowed_tools("All")
    assert "draft_customer_notice" not in allowed_tools(
        "Purchasing"
    ) and "draft_customer_notice" not in allowed_tools("Production")


def test_there_is_no_way_to_send_a_customer_notice():
    """The app only drafts: no tool, no store function and no page button sends a customer notice."""
    from radar import departments, store

    assert not any("notice" in name and "send" in name for name in departments.ALL_TOOLS)
    assert not [n for n in dir(store) if "notice" in n.lower()] and not [
        n for n in dir(desk) if "send" in n and "notice" in n
    ]
