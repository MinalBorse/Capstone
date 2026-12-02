# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_purchasing.py - Purchasing desk: overdue orders, chase emails, vendor scorecard and notes (no AI needed),
and the check of a vendor's order confirmation (since 2026-12-02: the AI reads the PDF, code compares, a person approves).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import (
    config,
    confirmation,
    desk,
    impact,
    price_list,
    purchasing,
    store,
    vendor_risk,
    writeups,
)
from radar import page as radar_page
from radar import ui as radar_ui
from radar.departments import ROLES_THAT_CAN_REQUEST_EMAIL

user, ctx = radar_page.start(
    "Purchasing desk",
    "Chase late orders and prepare for vendor meetings. The text of every email is written by the system, never by the AI.",
)

radar_page.require_department(
    ctx, ("Purchasing", "All"), "The Purchasing desk is for the Purchasing department and admins."
)

tables = desk.get_tables(str(config.EBIKE_DB_PATH))
today = st.date_input(
    "Today in the practice factory",
    value=pd.Timestamp(config.SIM_TODAY).date(),
    min_value=date(2025, 10, 2),
    max_value=date(2026, 9, 30),
    key="desk_day",
)
as_of = pd.Timestamp(today)

late = purchasing.find_overdue(tables, as_of)
if late.empty:
    st.info("No purchase order is more than 3 days past its promised date on this day.")
else:
    summary = purchasing.overdue_by_vendor(late)
    st.write(
        purchasing.overdue_sentence(summary)
    )  # the same facts as text: the table below is a picture to a screen reader
    st.dataframe(pd.DataFrame(summary), hide_index=True, width="stretch")
    vendor = st.selectbox(
        "Write a chase email for",
        [v["vendor_id"] for v in summary],
        key="desk_chase_vendor",
    )
    draft = purchasing.draft_chase_email(tables, vendor, as_of)
    st.text_input("To (chosen by code, not by the AI)", draft["recipient"], disabled=True)
    st.text_input("Subject", draft["subject"], disabled=True)
    st.text_area("Body (written by code)", draft["body"], height=260, disabled=True)
    if ctx.role in ROLES_THAT_CAN_REQUEST_EMAIL:
        if st.button("Approve and send this chase email", type="primary"):
            store.save_chase_draft(draft)
            store.set_chase_status(draft["draft_id"], "approved")  # your click IS the approval
            store.log_event(user.user_id, "chase email approved", draft["draft_id"])
            message = desk.send_chase_email_impl(ctx, draft["draft_id"])
            if message.startswith("ERROR"):
                st.error(radar_ui.plain_message(message))
            else:
                st.success(message)
    else:
        st.caption("Only data stewards and admins may send chase emails.")

# ---- a vendor's order confirmation (added 2026-12-02): the AI reads the PDF, code checks and compares, a person approves
st.markdown("#### Check a vendor's order confirmation")
st.caption(
    "Upload the PDF a vendor sent. The AI reads the order number, material, quantity, price and delivery date. "
    "Code checks that each value stands in the document and compares it with our purchase order. Nothing is sent without your approval."
)
upload = st.file_uploader("Order confirmation (PDF)", type=["pdf"], key="confirm_pdf")
if upload is None:
    st.session_state.pop("confirm_result", None)  # a new file starts a new check
elif st.button("Check against our order", key="confirm_check"):
    raw = upload.getvalue()
    llm = None
    try:
        from app.llm import get_llm
        from app.memory import current_model

        llm = get_llm(current_model())  # the same model as the rest of the app
    except Exception:  # noqa: BLE001  no key, no internet: the check still works, with the simpler reader
        st.warning(
            'The AI isn\'t available right now, so a simpler reader is used. It reads only lines like "Quantity: 420".'
        )
    st.session_state.pop("confirm_result", None)
    with st.spinner("Reading the confirmation..."):
        try:
            st.session_state["confirm_result"] = confirmation.check_for(ctx, raw, tables, llm)
        except confirmation.ConfirmationError as error:
            st.error(str(error))
        except Exception:  # noqa: BLE001  the model failed on the way: read it without AI rather than lose the check
            st.warning(
                "The AI could not read the document just now, so the simpler reader was used."
            )
            try:
                st.session_state["confirm_result"] = confirmation.check_for(ctx, raw, tables, None)
            except confirmation.ConfirmationError as error:
                st.error(str(error))
result = st.session_state.get("confirm_result")
if upload is not None and result:
    findings = result["findings"]
    if findings["instructions_removed"]:
        removed = findings["instructions_removed"]
        st.warning(
            f"{purchasing.count_of(removed, 'line')} in the document tried to give orders to the AI. "
            + ("It was" if removed == 1 else "They were")
            + " removed before the AI read the document."
        )
    if findings["personal_kinds"]:
        st.caption(
            f"Personal data in the document ({', '.join(findings['personal_kinds'])}) was hidden before the AI read it."
        )
    if result["dropped"]:
        st.caption(
            "The reader returned a value that does not stand in the document for: "
            + ", ".join(confirmation.FIELD_NAMES[f].lower() for f in result["dropped"])
            + ". It is shown as not read."
        )
    st.write(result["summary"])
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Field": r["field"],
                    "Our order": r["ours"],
                    "Their confirmation": r["theirs"],
                    "Result": r["verdict"],
                    "Note": r["note"],
                }
                for r in result["rows"]
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Read by: {'the AI' if result['reader'] == 'AI' else 'the simpler reader, without AI'}. Compared by code."
    )
    query = confirmation.draft_query_email(tables, result, as_of)
    if query is not None:
        st.text_input(
            "To (our vendor's address, chosen by code)",
            query["recipient"],
            disabled=True,
            key=f"confirm_to_{query['draft_id']}",
        )
        st.text_input(
            "Subject", query["subject"], disabled=True, key=f"confirm_subject_{query['draft_id']}"
        )
        st.text_area(
            "Body (written by code)",
            query["body"],
            height=220,
            disabled=True,
            key=f"confirm_body_{query['draft_id']}",
        )
        if ctx.role in ROLES_THAT_CAN_REQUEST_EMAIL:
            if st.button(
                "Approve and send this query email",
                type="primary",
                key=f"confirm_send_{query['draft_id']}",
            ):
                store.save_chase_draft(query)
                store.set_chase_status(query["draft_id"], "approved")  # your click IS the approval
                store.log_event(user.user_id, "confirmation query approved", query["draft_id"])
                message = desk.send_chase_email_impl(ctx, query["draft_id"])
                if message.startswith("ERROR"):
                    st.error(radar_ui.plain_message(message))
                else:
                    st.success(message)
        else:
            st.caption("Only data stewards and admins may send emails to vendors.")
    elif result["order"] is not None and result["differences"] == 0 and result["unread"] == 0:
        st.success("Nothing to ask the vendor: the confirmation matches our order.")

# ---- a vendor's new price list (added 2026-12-02): the person picks the vendor, the AI reads the PDF, code compares, a person approves
st.markdown("#### Check a vendor's new price list")
st.caption(
    "Pick the vendor and upload the PDF of its new prices. The AI reads which material costs what. Code checks that each price stands "
    "in the document and compares it with what we pay now (our last order). Nothing is sent without your approval."
)
list_vendor = st.selectbox(
    "The price list comes from", sorted(tables["vendors"]["vendor_id"]), key="price_list_vendor"
)
list_upload = st.file_uploader("Price list (PDF)", type=["pdf"], key="price_list_pdf")
list_key = (list_vendor, f"{as_of:%Y-%m-%d}", list_upload.name if list_upload is not None else "")
if list_upload is None:
    st.session_state.pop("price_list_result", None)
elif st.button("Compare with what we pay", key="price_list_check"):
    model = writeups.model_or_none()
    if model is None:
        st.warning(
            "The AI isn't available right now, so a simpler reader is used. It reads one material and its first price per line."
        )
    st.session_state.pop("price_list_result", None)
    with st.spinner("Reading the price list..."):
        try:
            st.session_state["price_list_result"] = (
                list_key,
                price_list.check_for(
                    ctx, list_upload.getvalue(), tables, list_vendor, as_of, model
                ),
            )
        except price_list.PriceListError as error:
            st.error(str(error))
        except Exception:  # noqa: BLE001  the model failed on the way: read it without AI rather than lose the check
            st.warning("The AI could not read the list just now, so the simpler reader was used.")
            try:
                st.session_state["price_list_result"] = (
                    list_key,
                    price_list.check_for(
                        ctx, list_upload.getvalue(), tables, list_vendor, as_of, None
                    ),
                )
            except price_list.PriceListError as error:
                st.error(str(error))
saved_list = st.session_state.get("price_list_result")
if list_upload is not None and saved_list and saved_list[0] == list_key:
    prices = saved_list[1]
    if prices["findings"]["instructions_removed"]:
        removed = prices["findings"]["instructions_removed"]
        st.warning(
            f"{purchasing.count_of(removed, 'line')} in the document tried to give orders to the AI. "
            + ("It was" if removed == 1 else "They were")
            + " removed before the AI read the document."
        )
    if prices["findings"]["personal_kinds"]:
        st.caption(
            f"Personal data in the document ({', '.join(prices['findings']['personal_kinds'])}) was hidden before the AI read it."
        )
    st.write(prices["summary"])
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Material": r["material"],
                    "We pay now": r["we_pay"],
                    "Since": r["since"],
                    "New price": r["new"],
                    "Change": r["change"],
                    "Result": r["verdict"],
                }
                for r in prices["rows"]
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Read by: {'the AI' if prices['reader'] == 'AI' else 'the simpler reader, without AI'}. Compared by code with our last order of each material."
    )
    price_query = price_list.draft_query_email(tables, list_vendor, prices, as_of)
    if price_query is not None:
        st.text_input(
            "To (our vendor's address, chosen by code)",
            price_query["recipient"],
            disabled=True,
            key=f"price_to_{price_query['draft_id']}",
        )
        st.text_input(
            "Subject",
            price_query["subject"],
            disabled=True,
            key=f"price_subject_{price_query['draft_id']}",
        )
        st.text_area(
            "Body (written by code)",
            price_query["body"],
            height=220,
            disabled=True,
            key=f"price_body_{price_query['draft_id']}",
        )
        if ctx.role in ROLES_THAT_CAN_REQUEST_EMAIL:
            if st.button(
                "Approve and send this query email",
                type="primary",
                key=f"price_send_{price_query['draft_id']}",
            ):
                store.save_chase_draft(price_query)
                store.set_chase_status(
                    price_query["draft_id"], "approved"
                )  # your click IS the approval
                store.log_event(user.user_id, "price list query approved", price_query["draft_id"])
                message = desk.send_chase_email_impl(ctx, price_query["draft_id"])
                if message.startswith("ERROR"):
                    st.error(radar_ui.plain_message(message))
                else:
                    st.success(message)
        else:
            st.caption("Only data stewards and admins may send emails to vendors.")

st.markdown("#### Which vendors need attention first?")
_ranking = vendor_risk.rank_vendors(tables, as_of)
st.text(vendor_risk.ranking_as_text(_ranking, as_of, 3))
st.dataframe(vendor_risk.ranking_frame(_ranking), hide_index=True, width="stretch")
st.markdown("#### Vendor scorecard")
card_vendor = st.selectbox("Vendor", sorted(tables["vendors"]["vendor_id"]), key="desk_card_vendor")
st.text(desk.get_vendor_scorecard_impl(ctx, card_vendor, f"{as_of:%Y-%m-%d}"))
new_note = st.text_input(
    "Add a short note about this vendor (no personal data)",
    key="desk_note",
    max_chars=desk.MAX_NOTE_CHARS,
)
if st.button("Save note") and new_note:
    message = desk.add_vendor_note_impl(
        ctx, card_vendor, new_note
    )  # screened for hidden instructions and personal data
    # A line that is only an expression is shown on the page: "st.rerun() if ... else None" put the word None under a refused
    # note (seen by the author on 2026-12-01).
    if message.startswith("ERROR"):
        st.error(radar_ui.plain_message(message))
    else:
        st.rerun()
for note in store.list_vendor_notes(card_vendor):
    st.write(f"#{note['id']} ({note['created'][:10]}, {note['author']}): {note['note']}")
    if st.button("Forget this note", key=f"forget_note_{note['id']}"):
        store.forget_vendor_note(note["id"])
        st.rerun()
st.markdown("#### Which products depend on this vendor?")
st.text(
    impact.impact_as_text(
        impact.impact_of_vendor(tables, as_of, card_vendor, with_runout=False), "product", 10
    )
)

# ---- a one-page brief for a meeting with this vendor (added 2026-12-02): code collects, the AI writes, code checks every number
st.markdown("#### Prepare for a meeting with this vendor")
st.caption(
    "The AI writes a one-page brief from the scorecard, the late orders, the products that depend on the vendor and the notes. "
    "Code checks every number in it against those facts."
)
brief_key = (card_vendor, f"{as_of:%Y-%m-%d}")
if st.button(f"Write a brief for {card_vendor}", key=f"brief_{card_vendor}"):
    brief_facts = writeups.vendor_facts(
        tables, card_vendor, as_of, store.list_vendor_notes(card_vendor)
    )
    with st.spinner("Writing the brief..."):
        st.session_state["vendor_brief"] = (
            brief_key,
            writeups.for_person(ctx, brief_facts, writeups.model_or_none()),
            brief_facts,
        )
saved_brief = st.session_state.get("vendor_brief")
if saved_brief and saved_brief[0] == brief_key:  # only the brief of the vendor and day on screen
    writeups.show(st, saved_brief[1], saved_brief[2])
