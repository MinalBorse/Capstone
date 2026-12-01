# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The alerts of an uploaded file can be removed again (2026-12-01).
Found in the author's manual test: a file she had loaded while trying the app had raised the same alerts as the factory's own data,
so the assistant reported the same problem twice. There was no way to take the file's alerts away again.
"""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import memory
from radar import store
from radar.alerts import Alert

ROOT = Path(__file__).resolve().parents[2]


def alert(alert_id: str) -> Alert:
    return Alert(
        alert_id=alert_id,
        alert_type="PRICE_JUMP",
        entity="V07|R10",
        department="Purchasing",
        severity="warn",
        first_detected="2026-07-04",
        message="Price of R10 from V07 is 14% above the usual price.",
        evidence={"change_pct": 0.14},
    )


def three_kinds_of_alert() -> None:
    store.save_alerts(
        [
            alert("PRICE_JUMP:V07|R10:2026-07-04"),  # the factory's own
            alert(
                "UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-07-04"
            ),  # the same problem, from a loaded file
            alert("UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-06-04"),
            alert("UPLOAD-0badf00d:PRICE_JUMP:V07|R10:2026-07-04"),  # a second file
        ]
    )


def test_the_loaded_files_are_listed_with_the_number_of_their_alerts_and_the_factorys_alerts_are_not():
    assert store.list_uploads() == []
    three_kinds_of_alert()
    listed = {item["tag"]: item["alerts"] for item in store.list_uploads()}
    assert listed == {"UPLOAD-a87874cc": 2, "UPLOAD-0badf00d": 1}


def test_removing_a_file_takes_away_its_alerts_only_and_is_written_to_the_audit_log():
    three_kinds_of_alert()
    assert store.remove_upload("UPLOAD-a87874cc", "root") == 2
    left = sorted(a["alert_id"] for a in store.list_alerts())
    assert left == [
        "PRICE_JUMP:V07|R10:2026-07-04",
        "UPLOAD-0badf00d:PRICE_JUMP:V07|R10:2026-07-04",
    ]  # the factory's alert and the other file stay
    logged = store.audit_events("upload removed")
    assert (
        len(logged) == 1
        and logged[0]["user_id"] == "root"
        and "UPLOAD-a87874cc: 2 alerts" in logged[0]["detail"]
    )
    assert (
        store.remove_upload("UPLOAD-a87874cc", "root") == 0
        and len(store.audit_events("upload removed")) == 1
    )  # nothing left to remove: nothing logged


def test_the_factorys_own_alerts_cannot_be_removed_this_way_whatever_name_is_given():
    three_kinds_of_alert()
    for not_an_upload in (
        "PRICE_JUMP",
        "",
        "%",
        "UPLOAD-%",
        "UPLOAD-",
        "UPLOAD-a87874cc:PRICE_JUMP",
        "upload-a87874cc",
        "UPLOAD-a87874c",
        None,
    ):
        assert store.remove_upload(not_an_upload, "root") == 0, not_an_upload
    assert len(store.list_alerts()) == 4 and store.audit_events("upload removed") == []


def upload_page(user_id: str) -> AppTest:
    at = AppTest.from_file(str(ROOT / "views" / "radar_upload.py"), default_timeout=30)
    at.session_state["user_id"] = user_id
    at.run()
    assert not at.exception, at.exception
    return at


def test_a_steward_removes_a_files_alerts_on_the_upload_page_only_after_ticking_the_box():
    memory.create_user("maria", "Maria", "secret12345", "analyst")
    store.set_profile("maria", "Purchasing", "steward")
    three_kinds_of_alert()
    at = upload_page("maria")
    button = next(b for b in at.button if b.key == "remove_UPLOAD-a87874cc")
    assert button.disabled  # one click cannot remove anything
    at.checkbox(key="sure_UPLOAD-a87874cc").check().run()
    next(b for b in at.button if b.key == "remove_UPLOAD-a87874cc").click().run()
    assert not at.exception, at.exception
    assert [item["tag"] for item in store.list_uploads()] == ["UPLOAD-0badf00d"]
    assert store.audit_events("upload removed")[0]["user_id"] == "maria"


def test_an_analyst_sees_the_loaded_files_but_has_no_button_to_remove_them():
    memory.create_user("tom", "Tom", "secret12345", "analyst")
    store.set_profile("tom", "Purchasing", "analyst")
    three_kinds_of_alert()
    at = upload_page("tom")
    assert not [b for b in at.button if str(b.key).startswith("remove_UPLOAD")]
    assert any("A steward or an admin can remove these alerts" in c.value for c in at.caption)
    assert len(store.list_uploads()) == 2
