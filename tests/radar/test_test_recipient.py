# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""A real e-mail to a TEST address (added 2026-12-07 at the author's request, to see an approved e-mail arrive).

Every recipient in the practice data is a made-up address on example.test, which cannot receive mail. With RADAR_SMTP_HOST
and RADAR_TEST_RECIPIENT set, every e-mail goes to that one address instead; its subject names the intended recipient, the
outbox keeps the intended recipient, and the app and the assistant say that it went to the test address only.
No real mail server is used here: smtplib.SMTP is replaced by a fake that keeps the message.
"""

from radar import desk, prompts, store
from radar.context import RadarContext

TEST_TO = "tester@example.test"


class FakeSMTP:
    sent: list = []

    def __init__(self, host, port):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, message):
        FakeSMTP.sent.append(message)


def _send(monkeypatch, test_to: str | None):
    FakeSMTP.sent = []
    monkeypatch.setattr(store.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("RADAR_SMTP_HOST", "mail.example.test")
    if test_to is None:
        monkeypatch.delenv("RADAR_TEST_RECIPIENT", raising=False)
    else:
        monkeypatch.setenv("RADAR_TEST_RECIPIENT", test_to)
    return store.send_email(
        "CHASE:V04:2026-09-30",
        "orders@v04.example.test",
        "Open purchase orders",
        "Dear Vendor 04 team, ...",
        "root",
    )


def test_with_a_test_address_every_email_goes_there_and_names_who_it_was_meant_for(monkeypatch):
    mode = _send(monkeypatch, TEST_TO)
    assert mode == "smtp-test"
    message = FakeSMTP.sent[-1]
    assert message["To"] == TEST_TO and "orders@v04.example.test" not in message["To"]
    assert message["Subject"] == "[TEST, meant for orders@v04.example.test] Open purchase orders"
    row = store.list_outbox()[0]
    assert row["to_addr"] == "orders@v04.example.test" and row["mode"] == "smtp-test"


def test_without_a_test_address_the_mail_server_sends_to_the_real_recipient_as_before(monkeypatch):
    mode = _send(monkeypatch, None)
    assert mode == "smtp" and FakeSMTP.sent[-1]["To"] == "orders@v04.example.test"
    assert not FakeSMTP.sent[-1]["Subject"].startswith("[TEST")


def test_without_a_mail_server_a_test_address_changes_nothing_it_stays_a_dry_run(monkeypatch):
    FakeSMTP.sent = []
    monkeypatch.setattr(store.smtplib, "SMTP", FakeSMTP)
    monkeypatch.delenv("RADAR_SMTP_HOST", raising=False)
    monkeypatch.setenv("RADAR_TEST_RECIPIENT", TEST_TO)
    assert store.send_email("A1", "steward@example.test", "s", "b", "root") == "outbox"
    assert FakeSMTP.sent == []


def test_the_person_and_the_assistant_are_told_it_went_to_the_test_address_only(monkeypatch):
    said = desk.sent_sentence("Chase email", "orders@v04.example.test", "smtp-test")
    assert "TEST address only" in said and "not to orders@v04.example.test" in said
    buyer = RadarContext("maria", "Maria", "steward", "Purchasing")
    monkeypatch.setenv("RADAR_SMTP_HOST", "mail.example.test")
    monkeypatch.setenv("RADAR_TEST_RECIPIENT", TEST_TO)
    told = prompts.get_radar_prompt(buyer)
    assert (
        "only to a TEST address" in told and TEST_TO not in told
    )  # the address itself never reaches the model
    monkeypatch.delenv("RADAR_TEST_RECIPIENT")
    assert "An approved e-mail is sent by the mail server." in prompts.get_radar_prompt(buyer)


def test_no_personal_address_is_written_into_the_code_or_the_template():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for path in ("radar/store.py", "radar/desk.py", "radar/prompts.py", ".env.example"):
        text = (root / path).read_text(encoding="utf-8")
        assert "@gmail.com" not in text.replace("your-address@gmail.com", "")
