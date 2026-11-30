# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Looking around WITHOUT a password (2026-11-30, radar/guests.py): three guest profiles, one per department, and at most three guests at a time.
An entry without a password is a real door into the app, so every promise about it is pinned here:
it is off unless switched on; a guest can look and ask but never send, save or upload; the only way in is the button, which counts the places.
"""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from streamlit.testing.v1 import AppTest

from app import memory
from radar import agent as agent_module
from radar import config, guests, nav, prompts, service, store
from radar.context import RadarContext
from radar.departments import allowed_tools
from tests.fake_model import ScriptedModel

ROOT = Path(__file__).resolve().parents[2]
GUEST = RadarContext("guestpurchasing", "Guest (Purchasing)", "analyst", "Purchasing")
BUYER = RadarContext("maria", "Maria", "analyst", "Purchasing")

needs_data = pytest.mark.skipif(
    not config.EBIKE_DB_PATH.exists(), reason="the practice data has not been generated"
)


@pytest.fixture
def guests_on(monkeypatch):
    monkeypatch.setattr(config, "GUESTS_ON", True)


def login_page() -> AppTest:
    memory.create_user("root", "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / "login.py"), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def press(at: AppTest, label: str) -> AppTest:
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception
    return at


# ---------------------------------------------------------------- off unless switched on
def test_the_guest_entry_is_off_unless_it_is_switched_on():
    # The default is checked in the code itself, not in the setting of this computer: the first version of this test read the real .env
    # and failed on the author's laptop, where guests were switched on (tests/conftest.py now switches them off for every test).
    assert (
        config.is_on(None) is False
        and config.is_on("") is False
        and config.is_on("off") is False
        and config.is_on("maybe") is False
    )
    assert (
        config.is_on("on") and config.is_on(" ON ") and config.is_on("1") and config.is_on("true")
    )
    assert 'GUESTS_ON = is_on(os.getenv("RADAR_GUESTS"))' in (
        ROOT / "radar" / "config.py"
    ).read_text(encoding="utf-8")  # no line in .env = off
    assert config.GUESTS_ON is False and config.GUEST_LIMIT == 3 and config.GUEST_IDLE_MINUTES == 20
    at = login_page()
    assert not [
        b for b in at.button if b.label in ("Purchasing", "Logistics", "Production")
    ]  # no guest button on the sign-in page
    assert guests.take_place("guestpurchasing") is None and not guests.keep_place(
        "anything"
    )  # and no way round the page
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert (
        "# RADAR_GUESTS=on" in example
        and "OFF by default" in example
        and "a real door into the app" in example
    )


# ---------------------------------------------------------------- three profiles, the lowest role
def test_there_are_three_guest_profiles_one_per_department_with_the_lowest_role(guests_on):
    assert sorted(p["department"] for p in guests.PROFILES.values()) == [
        "Logistics",
        "Production",
        "Purchasing",
    ]
    guests.ensure_accounts()
    guests.ensure_accounts()  # safe to call again
    for user_id, profile in guests.PROFILES.items():
        assert user_id.isalnum() and guests.is_guest(user_id)
        assert memory.get_user(user_id).display_name == profile["name"]
        assert (
            store.get_profile(user_id) == {"department": profile["department"], "role": "analyst"}
            or store.get_profile(user_id)["role"] == "analyst"
        )
    assert not guests.is_guest("maria") and not guests.is_guest("") and not guests.is_guest(None)
    store.set_profile(
        "guestpurchasing", "All", "admin"
    )  # somebody changes a guest profile by hand ...
    guests.ensure_accounts()
    assert (
        store.get_profile("guestpurchasing")["role"] == "analyst"
        and store.get_profile("guestpurchasing")["department"] == "Purchasing"
    )  # ... and it is put back


def test_the_sign_in_page_offers_the_three_guests_and_one_click_signs_a_guest_in(guests_on):
    at = login_page()
    labels = [b.label for b in at.button]
    assert all(name in labels for name in ("Purchasing", "Logistics", "Production"))
    words = " ".join(c.value for c in at.caption)
    assert (
        "No password" in words
        and "nothing is sent or saved" in words
        and "0 of 3 places are in use" in words
    )
    press(at, "Logistics")
    assert (
        at.session_state["user_id"] == "guestlogistics"
        and len(at.session_state["guest_visit"]) == 32
    )
    assert guests.places() == (1, 3)
    assert [e["user_id"] for e in store.audit_events("guest signed in")] == [
        "guestlogistics"
    ]  # every guest visit is on record


# ---------------------------------------------------------------- at most three at the same time
def test_a_fourth_guest_is_told_that_every_place_is_in_use_and_is_not_let_in(guests_on):
    taken = [guests.take_place(user_id) for user_id in guests.PROFILES]
    assert all(taken) and len(set(taken)) == 3 and guests.places() == (3, 3)
    assert (
        guests.take_place("guestpurchasing") is None
    )  # the same profile may be used twice, but not a fourth place
    at = press(login_page(), "Purchasing")
    assert "user_id" not in at.session_state
    assert any("All 3 guest places are in use" in w.value for w in at.warning)
    assert len(store.audit_events("guest refused")) == 1
    guests.leave(taken[0])  # one guest leaves ...
    assert guests.places() == (2, 3) and guests.take_place(
        "guestproduction"
    )  # ... and the place is free at once


def test_a_place_is_given_back_after_twenty_minutes_without_a_click(guests_on, monkeypatch):
    start = guests._now()
    visits = [guests.take_place("guestpurchasing") for _ in range(3)]
    monkeypatch.setattr(guests, "_now", lambda: start + timedelta(minutes=19))
    assert guests.keep_place(visits[0]) and guests.places() == (3, 3)  # a click keeps the place
    monkeypatch.setattr(guests, "_now", lambda: start + timedelta(minutes=30))
    assert guests.places() == (1, 3)  # the two that did not click have lost theirs
    assert guests.keep_place(
        visits[1]
    )  # an idle guest who comes back while a place is free simply goes on
    newcomer = guests.take_place("guestlogistics")
    assert newcomer and guests.places() == (3, 3)
    assert not guests.keep_place(visits[2])  # an idle guest whose place went to someone else is out
    assert not guests.keep_place("no-such-visit") and not guests.keep_place("")


# ---------------------------------------------------------------- the only way in is the button
def test_a_guest_profile_cannot_be_entered_with_a_password_even_a_known_one(guests_on):
    guests.ensure_accounts()
    assert (
        memory.reset_password("guestpurchasing", "known-password-1") is None
    )  # somebody sets a password on a guest profile
    at = login_page()
    at.text_input[0].set_value("guestpurchasing")
    at.text_input[1].set_value("known-password-1")
    press(at, "Sign in")
    assert "user_id" not in at.session_state and any(
        "Wrong username or password" in e.value for e in at.error
    )
    assert guests.places() == (0, 3)  # no place was taken behind the count


# ---------------------------------------------------------------- a guest looks and asks, and nothing else
@pytest.mark.parametrize("guest_id", list(guests.PROFILES))
def test_a_guest_has_no_page_that_uploads_approves_or_runs_the_app(guest_id):
    department = guests.PROFILES[guest_id]["department"]
    ctx = RadarContext(guest_id, "Guest", "analyst", department)
    keys = nav.visible_page_keys(ctx, False)
    assert not set(keys) & guests.BLOCKED_PAGES and {"alerts", "briefing", "ask", "help"} <= set(
        keys
    )
    same_department_user = nav.visible_page_keys(
        RadarContext("someone", "Someone", "analyst", department), False
    )
    assert set(same_department_user) - set(keys) <= {
        "upload"
    }  # the only page an ordinary analyst has and a guest has not
    assert "upload" not in nav.visible_page_keys(
        RadarContext(guest_id, "Guest", "admin", "All"), True
    )  # even if the profile were raised by hand


class Recorder(BaseChatModel):
    """A stand-in model that only writes down which tools it was offered."""

    offered: list = []

    @property
    def _llm_type(self) -> str:
        return "recorder"

    def bind_tools(self, tools, **kwargs):
        self.offered = sorted(
            getattr(t, "name", None) or (t.get("function", {}) or {}).get("name") or t.get("name")
            for t in tools
        )
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content="Nothing to report."))]
        )


def test_a_guest_is_never_offered_a_tool_that_sends_or_saves_and_an_ordinary_user_still_is():
    assert {
        "send_alert_email",
        "send_chase_email",
        "add_vendor_note",
    } == guests.BLOCKED_TOOLS and allowed_tools("Purchasing") >= guests.BLOCKED_TOOLS
    for ctx, expected_blocked in ((GUEST, True), (BUYER, False)):
        model = Recorder()
        service.ask(
            agent_module.build_radar_agent(model=model, checkpointer=InMemorySaver()),
            "what is open?",
            f"t-{ctx.user_id}",
            ctx,
        )
        assert (
            bool(model.offered)
            and (not set(model.offered) & guests.BLOCKED_TOOLS) == expected_blocked
        )
    assert (
        set(allowed_tools("Purchasing")) - guests.BLOCKED_TOOLS
    )  # a guest still has the tools that read


@needs_data
def test_a_model_that_asks_for_such_a_tool_anyway_is_refused_and_nothing_is_saved():
    call = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "add_vendor_note",
                "args": {"vendor_id": "V04", "note": "V04 is always late in March."},
                "id": "c1",
                "type": "tool_call",
            }
        ],
    )
    agent = agent_module.build_radar_agent(
        model=ScriptedModel(replies=[call, AIMessage(content="I cannot save that.")]),
        checkpointer=InMemorySaver(),
    )
    out = service.ask(agent, "save a note about V04", "t-guest-note", GUEST)
    # Found by this test's first run: the pause for approval comes BEFORE the tool is checked, so the run waited and only the second lock held.
    # A guest's run must never wait: the request is rejected at once and the model reads the refusal.
    assert out["pending_email"] is None and out["answer"] == "I cannot save that."
    assert store.list_vendor_notes("V04") == [] and store.list_outbox() == []
    assert any("add_vendor_note" in e["detail"] for e in store.audit_events("blocked tool"))


@needs_data
def test_a_guest_cannot_approve_an_action_that_is_waiting_only_reject_it():
    """The second lock. A guest is never offered these tools, so a waiting action cannot arise for one; if it ever did, the approval counts as a rejection."""
    call = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "add_vendor_note",
                "args": {"vendor_id": "V04", "note": "V04 is always late in March."},
                "id": "c1",
                "type": "tool_call",
            }
        ],
    )
    agent = agent_module.build_radar_agent(
        model=ScriptedModel(replies=[call, AIMessage(content="Not saved.")]),
        checkpointer=InMemorySaver(),
    )
    waiting = service.ask(
        agent, "save a note about V04", "t-second-lock", BUYER
    )  # an ordinary buyer's run pauses for approval
    assert waiting["pending_email"] and waiting["pending_email"]["tool"] == "add_vendor_note"
    service.decide(agent, "t-second-lock", GUEST, approve=True)  # a guest presses Approve on it
    assert store.list_vendor_notes("V04") == []
    assert any(
        "a guest tried to approve" in e["detail"] for e in store.audit_events("blocked tool")
    )


def test_the_assistant_is_told_that_it_is_talking_to_a_guest_and_the_approved_rules_still_come_last():
    store.add_answer_rule("Do not end an answer with an offer of more help.", "root")
    for_guest, for_buyer = prompts.get_radar_prompt(GUEST), prompts.get_radar_prompt(BUYER)
    assert (
        "## This person is a guest" in for_guest
        and "You can NOT send an e-mail or save a note" in for_guest
    )
    assert "This person is a guest" not in for_buyer
    assert for_guest.rstrip().endswith(
        "Do not end an answer with an offer of more help."
    )  # the rules an admin approved still win


def test_a_guests_conversation_is_not_kept_because_the_next_guest_uses_the_same_profile(
    guests_on, monkeypatch
):
    guests.ensure_accounts()
    agent = agent_module.build_radar_agent(
        model=ScriptedModel(replies=[AIMessage(content="V02 first.")]), checkpointer=InMemorySaver()
    )
    monkeypatch.setattr(agent_module, "build_radar_agent", lambda *a, **k: agent)
    at = AppTest.from_file(str(ROOT / "views" / "radar_ask.py"), default_timeout=30)
    at.session_state["user_id"] = "guestpurchasing"
    at.run()
    assert not at.exception, at.exception
    assert any("your conversation is not kept after you leave" in c.value for c in at.caption)
    at.chat_input[0].set_value("which vendors need attention?").run()
    assert not at.exception, at.exception
    assert [m["role"] for m in at.session_state["radar_chat"]] == [
        "user",
        "assistant",
    ]  # the guest did get an answer ...
    assert (
        memory.list_conversations("guestpurchasing") == []
    )  # ... and nothing of it is listed for the next guest


# ---------------------------------------------------------------- the app itself: the visit is checked on every click
def test_the_code_checks_a_guests_visit_on_every_click_and_gives_the_place_back_on_leave():
    main = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert (
        "guests.is_guest(user.user_id)" in main
        and "guests.keep_place(" in main
        and "st.session_state.guest_ended = True" in main
    )
    assert '"Leave" if is_guest else "Sign out"' in main and "guests.leave(" in main
    session = (ROOT / "app" / "ui" / "session.py").read_text(encoding="utf-8")
    assert '"guest_visit"' in session  # a sign-out never leaves the key of a visit behind
    login = (ROOT / "views" / "login.py").read_text(encoding="utf-8")
    assert (
        "Your guest visit has ended" in login
        and "guests.is_guest(username.strip().lower())" in login
    )
