# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
SENT IS FINAL. Found by a browser bot's judge: the Purchasing desk's approve button set the draft to "approved" even when it had already
been SENT, which switched off the "already sent" check, so a second click sent the vendor the same e-mail again. The AI's own approval step
(radar/service.py) did the same. The fix is in the store, so every path is covered at once.
"""

from radar import desk, store
from radar.context import RadarContext
from tests.radar.test_user_friendly import a_sample_alert, make_admin, run_page

DRAFT = {
    "draft_id": "CHASE:V04:2026-09-30",
    "vendor_id": "V04",
    "as_of": "2026-09-30",
    "subject": "s",
    "body": "b",
    "orders": 1,
}


def test_a_sent_chase_draft_stays_sent_when_something_approves_it_again():
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    store.set_chase_status(DRAFT["draft_id"], "sent")
    store.set_chase_status(DRAFT["draft_id"], "approved")  # the second approval
    store.set_chase_status(DRAFT["draft_id"], "rejected")
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "sent"


def test_the_normal_order_of_statuses_still_works_and_a_draft_that_was_not_sent_can_be_rejected():
    store.save_chase_draft(DRAFT)
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "new"
    store.set_chase_status(DRAFT["draft_id"], "approved")
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "approved"
    store.set_chase_status(DRAFT["draft_id"], "rejected")
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "rejected"


def test_a_sent_alert_stays_sent_when_something_approves_it_again():
    alert = a_sample_alert()
    store.save_alerts([alert])
    store.set_status(alert.alert_id, "approved")
    store.set_status(alert.alert_id, "sent")
    store.set_status(alert.alert_id, "approved")
    assert [a for a in store.list_alerts() if a["alert_id"] == alert.alert_id][0][
        "status"
    ] == "sent"


def test_the_send_function_refuses_a_second_send_of_the_same_draft():
    make_admin()
    ctx = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    first = desk.send_chase_email_impl(ctx, DRAFT["draft_id"])
    store.set_chase_status(DRAFT["draft_id"], "approved")  # someone approves it again
    second = desk.send_chase_email_impl(ctx, DRAFT["draft_id"])
    assert (
        first.startswith("Chase email sent")
        and second == "ERROR: this chase email was already sent."
    )
    assert len(store.list_outbox()) == 1


def test_clicking_approve_twice_on_the_purchasing_desk_sends_one_email():
    make_admin()
    at = run_page("purchasing")
    assert not at.exception

    def approve():
        button = next(b for b in at.button if b.label == "Approve and send this chase email")
        button.click()
        at.run()

    approve()
    approve()
    assert len(store.list_outbox()) == 1
    assert any(
        "already sent" in e.value for e in at.error
    )  # the person is told, not silently ignored
