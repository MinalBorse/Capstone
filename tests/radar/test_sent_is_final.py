# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
SENT IS FINAL. Found by a browser bot's judge: the Purchasing desk's approve button set the draft to "approved" even when it had already
been SENT, which switched off the "already sent" check, so a second click sent the vendor the same e-mail again. The AI's own approval step
(radar/service.py) did the same. The fix is in the store, so every path is covered at once.
"""

# NOTE, 2026-12-01: an approved e-mail that is only RECORDED (no mail server) is no longer called "sent" in the sentence the
# sender gets: it now starts "Chase email to ... recorded in the outbox as a DRY RUN". The STATUS of the draft is still "sent":
# that word means "done, cannot be sent again", which is what these tests are about.

import threading
import time

import pytest

from radar import desk, store, tools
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
        first.startswith("Chase email to ")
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


# ---------------------------------------------------------------------------
# TWO APPROVALS AT THE SAME MOMENT (two tabs, two people, an impatient double click that reaches the server together)
# "Sent is final" is not enough on its own: both requests can read "approved" before either has written "sent". Found by thinking about
# what the chaos bots would try, and proved here with two threads and a send that takes a moment.
# ---------------------------------------------------------------------------
def slow_send(monkeypatch, seconds=0.3):
    original = store.send_email

    def slower(*args, **kwargs):
        time.sleep(seconds)  # a real SMTP server takes longer than this
        return original(*args, **kwargs)

    monkeypatch.setattr(store, "send_email", slower)


def at_the_same_moment(function, *args, copies=2):
    barrier, answers = threading.Barrier(copies), []

    def go():
        barrier.wait()
        answers.append(function(*args))

    threads = [threading.Thread(target=go) for _ in range(copies)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return answers


def test_two_simultaneous_approvals_of_one_chase_email_send_it_once(monkeypatch):
    ctx = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    slow_send(monkeypatch)
    answers = at_the_same_moment(desk.send_chase_email_impl, ctx, DRAFT["draft_id"])
    assert len(store.list_outbox()) == 1, answers
    assert sorted(a.startswith("Chase email to ") for a in answers) == [False, True]
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "sent"


def test_two_simultaneous_approvals_of_one_alert_email_send_it_once(monkeypatch):
    ctx = RadarContext("root", "Admin", "admin", "All")
    alert = a_sample_alert()
    store.save_alerts([alert])
    store.set_status(alert.alert_id, "approved")
    slow_send(monkeypatch)
    answers = at_the_same_moment(
        tools.send_alert_email_impl, ctx, alert.alert_id, "Subject", "Body"
    )
    assert len(store.list_outbox()) == 1, answers
    assert [a for a in store.list_alerts() if a["alert_id"] == alert.alert_id][0][
        "status"
    ] == "sent"


def test_a_send_that_fails_can_be_tried_again_and_a_second_approval_cannot_slip_in_meanwhile(
    monkeypatch,
):
    ctx = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    original = store.send_email

    def broken(*args, **kwargs):
        raise OSError("the mail server is down")

    monkeypatch.setattr(store, "send_email", broken)
    with pytest.raises(OSError):
        desk.send_chase_email_impl(ctx, DRAFT["draft_id"])
    assert (
        store.get_chase_draft(DRAFT["draft_id"])["status"] == "approved"
    )  # released: a person can click again
    monkeypatch.setattr(store, "send_email", original)
    assert desk.send_chase_email_impl(ctx, DRAFT["draft_id"]).startswith("Chase email to ")
    assert len(store.list_outbox()) == 1


def test_something_that_is_being_sent_cannot_be_approved_again_meanwhile():
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    assert store.claim_chase_send(DRAFT["draft_id"]) is True
    assert store.claim_chase_send(DRAFT["draft_id"]) is False  # the second claim loses
    store.set_chase_status(DRAFT["draft_id"], "approved")  # a late "approve" must not reopen it
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "sending"
    store.set_chase_status(DRAFT["draft_id"], "sent")  # only the sender may finish it
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "sent"


def stick_in_sending(table, key, item_id):
    con = store._connect()
    con.execute(
        f"UPDATE {table} SET status = 'sending', claimed_at = '2000-01-01T00:00:00' WHERE {key} = ?",
        (item_id,),
    )  # claimed long ago: a program died
    con.commit()
    con.close()


def test_an_item_left_sending_by_a_program_that_died_goes_back_to_approved_so_it_can_be_tried_again():
    store.save_chase_draft(DRAFT)
    stick_in_sending("chase_drafts", "draft_id", DRAFT["draft_id"])
    store.recover_interrupted_sends()
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "approved"
    assert desk.send_chase_email_impl(
        RadarContext("maria", "Maria Keller", "steward", "Purchasing"), DRAFT["draft_id"]
    ).startswith("Chase email to ")


def test_an_item_left_sending_whose_email_is_already_in_the_outbox_is_marked_sent_not_sent_again():
    store.save_chase_draft(DRAFT)
    store.send_email(
        DRAFT["draft_id"], "orders@v04.example.test", "s", "b", approved_by="maria"
    )  # it went out, then the program died
    stick_in_sending("chase_drafts", "draft_id", DRAFT["draft_id"])
    store.recover_interrupted_sends()
    assert (
        store.get_chase_draft(DRAFT["draft_id"])["status"] == "sent"
        and len(store.list_outbox()) == 1
    )


def test_an_alert_left_sending_is_recovered_the_same_way():
    alert = a_sample_alert()
    store.save_alerts([alert])
    stick_in_sending("alerts", "alert_id", alert.alert_id)
    store.recover_interrupted_sends()
    assert [a for a in store.list_alerts() if a["alert_id"] == alert.alert_id][0][
        "status"
    ] == "approved"


# ---------------------------------------------------------------------------
# Found on the author's Windows machine, in the chaos run of 2026-11-24: two windows approving together sent 2 e-mails in round 4 of 4.
# Cause (reproduced here): the start-up recovery ran the first time ANY program opened the store. The chaos harness reads the outbox from
# fresh programs, so one of them could flip a send that was still in progress back to "approved", and the second window then sent again.
# A second cause of the same kind: a send that failed AFTER its e-mail was recorded was released for another send.
# ---------------------------------------------------------------------------
def test_a_second_program_starting_does_not_disturb_a_send_that_is_in_progress():
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    assert store.claim_chase_send(DRAFT["draft_id"]) is True  # a send has just begun
    # another program starts and opens the same store (a reader, a script, a second server): recovery runs on every opening now
    store._connect().close()
    assert (
        store.get_chase_draft(DRAFT["draft_id"])["status"] == "sending"
    )  # not touched: it is only seconds old
    assert (
        store.claim_chase_send(DRAFT["draft_id"]) is False
    )  # so a second window still cannot send


def test_a_send_that_failed_after_its_email_was_recorded_is_marked_sent_not_released(monkeypatch):
    ctx = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    original = store.send_email

    def records_then_fails(*args, **kwargs):
        original(*args, **kwargs)  # the e-mail IS in the outbox now
        raise OSError("the program hiccuped after recording the e-mail")

    monkeypatch.setattr(store, "send_email", records_then_fails)
    with pytest.raises(OSError):
        desk.send_chase_email_impl(ctx, DRAFT["draft_id"])
    assert (
        store.get_chase_draft(DRAFT["draft_id"])["status"] == "sent"
    )  # not "approved": it must not be sendable again
    monkeypatch.setattr(store, "send_email", original)
    assert (
        desk.send_chase_email_impl(ctx, DRAFT["draft_id"])
        == "ERROR: this chase email was already sent."
    )
    assert len(store.list_outbox()) == 1


def test_a_send_that_has_been_stuck_for_minutes_is_recovered_but_one_claimed_a_moment_ago_is_not():
    store.save_chase_draft(DRAFT)
    store.set_chase_status(DRAFT["draft_id"], "approved")
    store.claim_chase_send(DRAFT["draft_id"])
    store.recover_interrupted_sends()  # claimed seconds ago: left alone
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "sending"
    store.recover_interrupted_sends(
        max_age_minutes=-1
    )  # pretend it was claimed long ago: now it is stale
    assert store.get_chase_draft(DRAFT["draft_id"])["status"] == "approved"


def test_an_older_store_without_the_claimed_at_column_is_upgraded_and_keeps_its_data():
    """The author's real radar.db was made before the column existed: opening it must add the column, keep the rows, and allow a claim."""
    import sqlite3

    from radar import config

    con = sqlite3.connect(str(config.RADAR_STORE_PATH))
    con.executescript(
        "CREATE TABLE IF NOT EXISTS alerts (alert_id TEXT PRIMARY KEY, department TEXT, severity TEXT, status TEXT, created TEXT, body TEXT);"
        "CREATE TABLE IF NOT EXISTS chase_drafts (draft_id TEXT PRIMARY KEY, vendor_id TEXT, as_of TEXT, subject TEXT, body TEXT, orders INTEGER, status TEXT, created TEXT);"
        "INSERT OR IGNORE INTO chase_drafts VALUES ('CHASE:V09:2026-09-30', 'V09', '2026-09-30', 's', 'b', 1, 'approved', '2026-09-30T00:00:00');"
    )
    con.commit()
    con.close()
    assert (
        store.get_chase_draft("CHASE:V09:2026-09-30")["status"] == "approved"
    )  # the old row is still there
    assert (
        store.claim_chase_send("CHASE:V09:2026-09-30") is True
        and store.claim_chase_send("CHASE:V09:2026-09-30") is False
    )
    con = sqlite3.connect(str(config.RADAR_STORE_PATH))
    assert "claimed_at" in {row[1] for row in con.execute("PRAGMA table_info(chase_drafts)")}
    con.close()
