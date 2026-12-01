# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_ask.py - Ask the radar: the AGENT. Every answer shows its steps; every email, note or file needs a person.
"""

import streamlit as st  # the front-end library

from app import memory  # the list of users (for admins), and the checkpointer
from app.costs import format_cost
from radar import config, desk, guests, privacy, purchasing, service, store
from radar import page as radar_page
from radar import ui as radar_ui
from radar.agent import build_radar_agent
from radar.team import build_team_agent

user, ctx = radar_page.start(
    "Ask the radar",
    "Ask in plain words. Every answer shows the steps behind it, and nothing is sent without your approval.",
)

st.session_state.setdefault("radar_thread", memory.new_thread_id())  # one thread = one conversation
st.session_state.setdefault("radar_chat", [])  # the messages shown on screen
st.session_state.setdefault("radar_pending", None)  # an email waiting for a decision
st.session_state.setdefault("radar_deciding", False)  # a decision on the waiting action was clicked
st.session_state.setdefault(
    "radar_working", None
)  # a question the assistant is answering right now

# PREVIOUS CONVERSATIONS: a person can open one of THEIR OWN earlier conversations again (the messages are saved by the checkpointer).
is_guest = guests.is_guest(
    user.user_id
)  # a guest profile is shared: its conversations are not listed and not kept
earlier = [] if is_guest else memory.list_conversations(user.user_id)
if is_guest:
    st.caption("Guest visit: your conversation is not kept after you leave.")
with st.expander(f"Previous conversations ({len(earlier)})", icon=":material/history:"):
    if not earlier:
        st.caption(
            "None yet. A conversation is kept from its first question, and only you can open yours."
        )
    else:
        chosen = st.selectbox(
            "Open one of your earlier conversations",
            [c.thread_id for c in earlier],
            format_func=lambda thread: next(
                f"{c.updated_at[:10]} · {c.title}" for c in earlier if c.thread_id == thread
            ),
            key="radar_open_choice",
        )
        open_it, new_one, _ = st.columns([1, 1, 4])
        pressed = open_it.button("Open", key="radar_open", icon=":material/folder_open:")
        if pressed and memory.owns_conversation(
            user.user_id, chosen
        ):  # the ownership is checked again here: a person only ever opens their own
            st.session_state.radar_thread = chosen
            st.session_state.radar_chat = service.history(build_radar_agent(), chosen)
            st.session_state.radar_pending = None
            st.session_state.radar_working = None
            st.rerun()
        if new_one.button("Start a new one", key="radar_new", icon=":material/add:"):
            st.session_state.radar_thread = memory.new_thread_id()
            st.session_state.radar_chat = []
            st.session_state.radar_pending = None
            st.session_state.radar_working = None
            st.rerun()
        st.caption(
            "An opened conversation shows the questions and answers; the steps behind an old answer are not shown again. Questions asked to the team are kept apart and are not listed here."
        )


def show_trace_and_feedback(index: int, message: dict) -> None:
    """Under an answer: seconds, tokens and cost, the steps behind it, and the Helpful / Not helpful buttons."""
    facts = []
    if message.get("elapsed_s") is not None:
        facts.append(f"{message['elapsed_s']} s")
    if message.get("tokens"):
        facts.append(f"{message['tokens']:,} tokens")
    if message.get("cost_usd") is not None:
        facts.append(format_cost(message["cost_usd"]))
    elif message.get("tokens"):
        facts.append(
            format_cost(None)
        )  # tokens were used but no cost is known: say so, do not show a zero
    if facts:
        st.caption(" · ".join(facts))
    steps = message.get("steps") or []
    if steps:
        with st.expander(
            f"How I got this answer ({len(steps)} step{'s' if len(steps) != 1 else ''})"
        ):
            for number, step in enumerate(steps, start=1):
                with st.container(border=True):
                    st.markdown(
                        f"**{number}. {radar_ui.step_title(step['tool'])}** &nbsp; `{step['tool']}`"
                    )
                    for line in radar_ui.step_inputs(step["args"]):
                        st.markdown(line)
                    st.caption("What came back")
                    st.markdown(radar_ui.step_result(step["result"]))
    if message.get("rated"):
        word = "helpful" if message["rated"] == "up" else "not helpful"
        said = f" Your comment: {message['comment']}" if message.get("comment") else ""
        st.caption(f"Thank you: you rated this answer {word}.{said}")
        return
    question = next(
        (
            m["content"]
            for m in reversed(st.session_state.radar_chat[:index])
            if m["role"] == "user"
        ),
        "",
    )
    helpful, not_helpful, _ = st.columns([1, 1, 6])
    for column, rating, label, icon in (
        (helpful, "up", "Helpful", ":material/thumb_up:"),
        (not_helpful, "down", "Not helpful", ":material/thumb_down:"),
    ):
        if column.button(label, key=f"feedback_{rating}_{index}", icon=icon):
            if (
                rating == "down"
            ):  # ask what was wrong before saving: the comment is what an admin can act on
                st.session_state.radar_commenting = index
            else:
                store.save_feedback(
                    user.user_id,
                    st.session_state.radar_thread,
                    question,
                    message["content"],
                    rating,
                )
                message["rated"] = rating
            st.rerun()
    if st.session_state.get("radar_commenting") == index:
        comment = st.text_input(
            "What was wrong with this answer? (optional)",
            key=f"feedback_comment_{index}",
            placeholder="For example: too long, a wrong vendor, it did not answer my question",
            max_chars=300,
        )
        send, cancel, _ = st.columns([1, 1, 6])
        if send.button(
            "Send rating", key=f"feedback_send_{index}", type="primary", icon=":material/send:"
        ):
            store.save_feedback(
                user.user_id,
                st.session_state.radar_thread,
                question,
                message["content"],
                "down",
                comment.strip(),
            )
            message["rated"], message["comment"] = "down", privacy.redact_text(comment.strip())[0]
            st.session_state.radar_commenting = None
            st.rerun()
        if cancel.button("Cancel", key=f"feedback_cancel_{index}"):
            st.session_state.radar_commenting = None
            st.rerun()
        st.caption(
            "Your comment is read by an admin. It is never given to the assistant, and personal data in it is hidden."
        )


# A QUESTION WITHOUT AN ANSWER. Pressing a switch or a button, or sending the next question, while the assistant is working starts the
# page again, and the answer never reaches the screen (seen by the author on 2026-11-27 and again on 2026-12-01). The assistant still
# finishes and saves it, so the page looks for the saved answer of EVERY question that has none, not only of the last one.
LOOKS = 3  # how often the page looks for the answer of an earlier question before it stops asking
_agents: dict = {}


def _saved_answer(lost: dict) -> str | None:
    thread = lost.get("thread") or st.session_state.radar_thread
    kind = "team" if str(thread).endswith("-team") else "one"
    try:
        if kind not in _agents:
            _agents[kind] = build_team_agent() if kind == "team" else build_radar_agent()
        return service.saved_answer(_agents[kind], thread, lost["content"])
    except Exception:  # noqa: BLE001  looking for a lost answer must never break the page
        return None


_chat = st.session_state.radar_chat
_mended = []
for _place, _message in enumerate(_chat):
    _mended.append(_message)
    _last = _place == len(_chat) - 1
    if _message["role"] != "user" or not (_last or _chat[_place + 1]["role"] == "user"):
        continue  # an answer follows this question
    if _last and st.session_state.radar_pending:
        continue  # it waits for an approval, which is shown below
    _now = st.session_state.radar_working
    if _last and _now and not _now.get("started"):
        continue  # it is being answered in this very run, further down
    if not _last and _message.get("looked", 0) >= LOOKS:
        continue  # an earlier question whose answer was never saved: stop looking
    _found = _saved_answer(_message)
    if _found:
        _message.pop("unanswered", None)
        _mended.append({"role": "assistant", "content": _found, "recovered": True, "steps": []})
    else:
        _message["unanswered"] = True
        _message["looked"] = _message.get("looked", 0) + 1
st.session_state.radar_chat = _mended

for index, message in enumerate(st.session_state.radar_chat):  # draw the conversation so far
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("redacted"):
            st.caption(
                f"Personal data in your question ({', '.join(message['redacted'])}) was hidden before it reached the AI."
            )
        if message.get("recovered"):
            st.caption(
                "This answer was found again after the page was interrupted. The steps behind it are not shown."
            )
        if message.get("unanswered") and index == len(st.session_state.radar_chat) - 1:
            st.warning(
                "This question has no answer yet: the page was interrupted while the assistant was working, for example by pressing a switch or a button. "
                "If the assistant is still working, the answer appears when you press 'Look for the answer'. Otherwise ask again.",
                icon=":material/warning:",
            )
            if st.button("Look for the answer", key="radar_look_again", icon=":material/refresh:"):
                st.rerun()
        elif message.get("unanswered"):
            st.caption(
                "This question got no answer: the page was interrupted while the assistant was working. Ask it again if you still need it."
            )
        if message["role"] == "assistant":
            show_trace_and_feedback(index, message)

pending = st.session_state.radar_pending
if pending:  # the agent PAUSED: a person must decide
    args = pending["args"]
    if pending["tool"] == "send_chase_email":  # a chase email to a VENDOR
        draft = store.get_chase_draft(args["draft_id"])
        st.warning(
            "The radar wants to send this chase email to a vendor. Nothing is sent until you decide."
        )
        if draft:
            to = purchasing.vendor_email(
                desk.get_tables(str(config.EBIKE_DB_PATH)), draft["vendor_id"]
            )
            st.markdown(f"**To:** {to}  \n**Subject:** {draft['subject']}")
            st.text_area("Body", draft["body"], disabled=True, key="radar_email_body", height=260)
    elif pending["tool"] == "add_vendor_note":  # a note for the vendor's memory
        st.warning(
            "The radar wants to save this note. It will show on the vendor's scorecard in future conversations."
        )
        st.markdown(f"**Vendor:** `{args['vendor_id']}`")
        st.text_area("Note", args["note"], disabled=True, key="radar_note_body")
        refused = desk.screen_note(args["note"])
        if refused:
            st.error(f"This note would be refused because it {refused}.")
    else:  # an alert email to the department's data steward
        st.warning("The radar wants to send this alert email. Nothing is sent until you decide.")
        st.markdown(
            f"**To:** {config.DEPARTMENT_EMAILS.get(store.get_alert(args['alert_id'])['department'], '?')}  \n"
            f"**Alert:** `{args['alert_id']}`  \n**Subject:** {args['subject']}"
        )
        st.text_area("Body", args["body"], disabled=True, key="radar_email_body")
    approve_col, reject_col = st.columns(2)
    decision = None
    # ONE DECISION ONLY: after the first click both buttons stop working. Two quick clicks
    # (approve, then reject a second later) used to send both (the author's re-test, 2026-12-01).
    deciding = st.session_state.radar_deciding
    if approve_col.button(
        "Approve" if pending["tool"] == "add_vendor_note" else "Approve and send",
        type="primary",
        disabled=deciding,
    ):
        decision = True
    if reject_col.button("Reject", disabled=deciding):
        decision = False
    if decision is not None and not deciding:  # the person clicked, for the first time
        st.session_state.radar_deciding = True
        try:
            outcome = service.decide(
                build_radar_agent(), st.session_state.radar_thread, ctx, approve=decision
            )
            text = outcome["answer"] or "Done."
        except Exception as error:  # noqa: BLE001  a page must never crash on a model or network problem  # a model or network problem
            text = f"Something went wrong: {error}"
        meta = {}
        try:
            meta = {k: outcome.get(k) for k in ("steps", "tokens", "cost_usd", "elapsed_s")}
        except NameError:  # the AI call failed before an outcome existed
            meta = {}
        if not (
            isinstance(outcome, dict) and outcome.get("ignored")
        ):  # an ignored decision adds no answer
            st.session_state.radar_chat.append({"role": "assistant", "content": text, **meta})
        st.session_state.radar_pending = None
        st.session_state.radar_deciding = False
        st.rerun()  # redraw the page without the approval box

# THE QUESTION BOX IS LOCKED WHILE THE ASSISTANT IS WORKING. A question is taken in two steps: first it is put on the page and the
# page is drawn again with the box and the switch locked; only then is the assistant asked. Before 2026-12-01 the box stayed open,
# and a second question sent in that time cut the first answer off before it was saved: two answers were lost in the author's test.
working = st.session_state.radar_working
if working and working.get("started"):
    # This run began after the assistant had started and before it had finished: something else on the page was pressed.
    # The block above has already looked for the saved answer, or said that there is none. Unlock the box.
    st.session_state.radar_working = None
    st.rerun()
busy = bool(pending) or bool(working)
use_team = st.toggle(
    "Ask the team of specialists",
    key="radar_team",
    disabled=busy,
    help="A supervisor asks specialists for your department. The team can only read: it never sends or saves anything. For an e-mail or a note, switch the team off and ask the normal assistant.",
)
st.caption(
    "The team only reads: it never sends or saves anything. For an e-mail or a note, switch the team off and ask the normal assistant."
)  # visible, not only in the hover help: a bot, a touch screen or a screen reader may never see a tooltip
question = st.chat_input("Ask about the alerts, a cause, a cost change ...", disabled=busy)
if question and not busy:
    thread = st.session_state.radar_thread + (
        "-team" if use_team else ""
    )  # the team has its own conversation: its saved steps look different
    st.session_state.radar_chat.append(
        {"role": "user", "content": question, "thread": thread}
    )  # the thread is kept so a lost answer can be found again
    st.session_state.radar_working = {
        "question": question,
        "thread": thread,
        "team": bool(use_team),
        "started": False,
    }
    st.rerun()  # draw the page again, with the question on it and the box locked; the assistant is asked in that run
if working:
    working["started"] = True
    asked, thread, with_team = working["question"], working["thread"], working["team"]
    try:
        with st.spinner(
            "The radar is working. The question box is locked until the answer is here."
        ):
            agent = build_team_agent() if with_team else build_radar_agent()
            if (
                not with_team and not is_guest
            ):  # remember the conversation under its first question, with personal data hidden, so its owner can open it again
                memory.save_conversation(
                    user.user_id, st.session_state.radar_thread, privacy.redact_text(asked)[0]
                )
            outcome = service.ask(agent, asked, thread, ctx)
    except Exception as error:  # noqa: BLE001  a page must never crash on a model or network problem  # no API key, no internet ...
        outcome = {"answer": f"The AI service is not available: {error}", "pending_email": None}
    st.session_state.radar_working = None
    if outcome["pending_email"]:
        st.session_state.radar_pending = outcome["pending_email"]
        st.session_state.radar_deciding = False  # a new action waits: its buttons work
    else:
        st.session_state.radar_chat.append(
            {
                "role": "assistant",
                "content": outcome["answer"],
                **{
                    k: outcome.get(k)
                    for k in ("steps", "tokens", "cost_usd", "elapsed_s", "redacted")
                },
            }
        )
    st.rerun()
