# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Scripted journeys: a script does what a person does in the REAL app in a REAL browser, and the judge reads the saved state afterwards.

No AI is involved (no model, no key, no cost). Each journey is a task from docs/USER_TEST.md or a promise the app makes (a menu per role,
approval before anything is sent). They would have caught the crashed sign-in page that the page tests missed.
"""

import re
import time

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")
from playwright.sync_api import expect  # noqa: E402

expect.set_options(timeout=60000)  # a real laptop under load needs more than the default 5 seconds

from evaluation.bot_box import reset_mail, settle  # noqa: E402
from tests.browser.conftest import USERS  # noqa: E402

LABELS = [
    "Alerts",
    "Daily briefing",
    "Ask the radar",
    "Delivery performance",
    "Purchasing desk",
    "Upload a file",
    "Planning desk",
    "Production desk",
    "Approvals and audit",
    "Admin",
    "How it works",
]
MENUS = {
    "admin": LABELS,
    "maria": [
        "Alerts",
        "Daily briefing",
        "Ask the radar",
        "Delivery performance",
        "Purchasing desk",
        "Upload a file",
        "Approvals and audit",
        "How it works",
    ],
    "lena": [
        "Alerts",
        "Daily briefing",
        "Ask the radar",
        "Delivery performance",
        "Planning desk",
        "Approvals and audit",
        "How it works",
    ],
    "paul": ["Alerts", "Daily briefing", "Ask the radar", "Production desk", "How it works"],
    "newbie": ["Alerts", "How it works"],
}
FORBIDDEN = [
    r"uv run",
    r"evaluation/",
    r"datasets/",
    r"\.py\b",
    r"Traceback",
    r"ImportError",
    r"\bCTS\b",
    r"\(VC\)",
    r"\bbridge\b",
    r"duckdb",
]  # what a person must never read on a page


def sign_in(page, url, user):
    page.goto(url)
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
    page.get_by_label("Username").fill(user)
    page.get_by_label("Password", exact=True).fill(USERS[user][0])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("link", name="Alerts", exact=True)).to_be_visible(timeout=90000)


def wait_for(read, done, seconds=90):
    """Poll the app's SAVED state until `done(state)` is true. A fixed sleep is a guess; the saved state is the truth."""
    deadline = time.time() + seconds
    while True:
        saved = read()
        if done(saved) or time.time() > deadline:
            return saved
        time.sleep(1.5)


def menu(page):
    texts = page.get_by_role("navigation", name="App pages").get_by_role("link").all_inner_texts()
    return [
        t.strip().splitlines()[-1] for t in texts
    ]  # the link text starts with the name of its icon ("notifications"); the label is the last line


def open_page(page, label):
    page.get_by_role("link", name=label, exact=True).click()
    expect(page.get_by_role("heading", name=label, level=1, exact=True)).to_be_visible(
        timeout=90000
    )


def assert_calm(page, where):
    """No red error box, and none of the words a person must never read."""
    page.wait_for_timeout(500)
    assert page.locator('[data-testid="stException"]').count() == 0, f"an error screen on {where}"
    text = page.locator("body").inner_text()
    for pattern in FORBIDDEN:
        assert not re.search(pattern, text), f"'{pattern}' is visible on {where}"
    assert page.errors == [], f"the browser reported errors on {where}: {page.errors[:2]}"


# ---------------------------------------------------------------------------
# The box itself
# ---------------------------------------------------------------------------
def test_the_browser_can_reach_only_the_app_and_nothing_else(new_page, app_server):
    page = new_page()
    with pytest.raises(Exception, match="ERR_FAILED|net::"):
        page.goto("https://example.com", timeout=15000)
    assert any(
        "example.com" in url for url in page.blocked
    )  # the request was stopped by the box, not by luck
    other = new_page()  # a fresh window (the first one is left on an error page)
    other.goto(app_server["url"])  # the app itself is reachable
    assert other.blocked == [] or all("127.0.0.1" not in u for u in other.blocked)


# ---------------------------------------------------------------------------
# Sign in and out
# ---------------------------------------------------------------------------
def test_a_wrong_password_is_refused_then_the_right_one_signs_in_and_out_signs_out(
    new_page, app_server
):
    page = new_page()
    page.goto(app_server["url"])
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
    expect(
        page.get_by_text("A person approves every action")
    ).to_be_visible()  # the tagline: this page crashed once
    page.get_by_label("Username").fill("maria")
    page.get_by_label("Password", exact=True).fill("not-the-password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_text("Wrong username or password.")).to_be_visible()
    page.get_by_label("Password", exact=True).fill(USERS["maria"][0])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("link", name="Alerts", exact=True)).to_be_visible(timeout=90000)
    page.get_by_text("Maria").first.click()  # the user card
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=60000)


def test_refreshing_the_browser_signs_you_out_a_known_limitation(new_page, app_server):
    """KNOWN LIMITATION: who is signed in lives in the browser session, so pressing F5 starts a new session. If this ever fails
    because a refresh keeps you signed in, that is an IMPROVEMENT: update the limitation in the README."""
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    page.reload()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)


# ---------------------------------------------------------------------------
# Who sees what
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("user", list(MENUS))
def test_each_role_sees_its_own_menu_and_nothing_else(new_page, app_server, user):
    page = new_page()
    sign_in(page, app_server["url"], user)
    assert menu(page) == MENUS[user]


def test_typing_the_address_of_a_page_you_may_not_see_gives_no_data(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "paul")  # Production: no delivery numbers
    page.goto(app_server["url"] + "/radar-delivery")
    page.wait_for_timeout(4000)
    text = page.locator("body").inner_text()
    assert "On time and in full" not in text and "Who is worst?" not in text


def test_a_person_without_a_department_is_told_what_to_do(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "newbie")
    expect(page.get_by_text("You have no department yet.")).to_be_visible(timeout=60000)
    assert_calm(page, "the Alerts page of a person without a department")


# ---------------------------------------------------------------------------
# Every page, in plain words, with no error screen
# ---------------------------------------------------------------------------
def test_every_page_opens_without_an_error_screen_and_its_heading_matches_its_menu_label(
    new_page, app_server
):
    page = new_page()
    sign_in(page, app_server["url"], "admin")
    for label in LABELS:
        open_page(page, label)  # fails if the heading is not exactly the menu label
        assert_calm(page, label)


def test_the_delivery_page_shows_its_tiles_in_plain_words_in_both_tabs(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "admin")
    open_page(page, "Delivery performance")
    expect(
        page.get_by_role("heading", name="Is it getting better or worse? (3-month average)")
    ).to_be_visible(timeout=240000)  # the data is drawn
    settle(page)
    text = page.locator("body").inner_text()
    assert "On time" in text and "In full" in text and "(CTS)" not in text and "(VC)" not in text
    page.get_by_role("tab", name="Customers (sales orders)").click()
    expect(page.get_by_role("heading", name="Who is worst?")).to_be_visible(timeout=90000)
    assert_calm(page, "Delivery performance, customers tab")


# ---------------------------------------------------------------------------
# The tasks of the user test, in the real app
# ---------------------------------------------------------------------------
def test_alerts_are_listed_and_the_likely_cause_can_be_found(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    expect(page.get_by_text("Alerts raised")).to_be_visible(timeout=90000)
    expect(page.get_by_text("Based on factory data up to 2026-03-31")).to_be_visible()
    page.get_by_role("button", name="Find the likely cause").click()
    settle(page)
    assert_calm(page, "the Alerts page after finding the cause")


def test_the_chase_email_is_sent_only_after_the_steward_approves(new_page, app_server, state):
    page = new_page()
    reset_mail(
        app_server["folder"]
    )  # start from an empty outbox: an earlier journey may have sent this e-mail already
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    expect(page.get_by_role("button", name="Approve and send this chase email")).to_be_visible(
        timeout=90000
    )
    assert state()["outbox"] == []  # looking at the draft sends nothing
    page.get_by_role("button", name="Approve and send this chase email").click()
    saved = wait_for(state, lambda st: len(st["outbox"]) >= 1)
    assert [m["to_addr"] for m in saved["outbox"]] == [
        "orders@v04.example.test"
    ]  # exactly one e-mail, to the address the code chose
    assert saved["outbox"][0]["subject"].endswith(
        "(1 order)"
    )  # the singular fix, seen in the saved e-mail
    assert any("approved" in e["action"] for e in saved["audit"]), [
        e["action"] for e in saved["audit"]
    ]
    assert_calm(page, "the Purchasing desk after approving")


def test_a_vendor_note_is_saved_but_one_with_personal_data_is_refused(new_page, app_server, state):
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    note = page.get_by_label("Add a short note about this vendor (no personal data)")
    note.fill("Promised weekly status calls.")
    note.press("Enter")
    page.get_by_role("button", name="Save note").click()
    saved = wait_for(state, lambda st: any("weekly status calls" in n["note"] for n in st["notes"]))
    assert any("weekly status calls" in n["note"] for n in saved["notes"])
    note.fill("Contact Anna at anna.weber@example.test")
    note.press("Enter")
    page.get_by_role("button", name="Save note").click()
    settle(page)
    page.wait_for_timeout(
        3000
    )  # a refusal leaves nothing to poll for, so the screen gets time to answer
    assert not any("anna.weber" in n["note"] for n in state()["notes"])  # refused, never stored


def test_the_planning_desk_calculates_a_what_if_without_an_error(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    page.get_by_role("button", name="Calculate").click()
    settle(page)
    assert_calm(page, "the Planning desk after Calculate")


def test_the_planning_desk_says_in_one_sentence_which_stocks_will_run_low(new_page, app_server):
    """The run-out table may be drawn as a picture, so a plain sentence must say what it shows: a bot or a screen reader reads that."""
    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    assert page.get_by_text("Which stocks will run low?").first.is_visible()
    sentence = page.get_by_text(" stocks ").filter(has_text="safety level").first
    sentence.wait_for(timeout=15000)
    text = sentence.inner_text()
    assert "safety level" in text and "stocks" in text, text
    assert "a projection, not a promise" in page.inner_text("body")
    assert_calm(page, "the Planning desk with the run-out section")


def test_the_planning_desk_traces_a_vendor_to_its_customers_in_a_sentence(new_page, app_server):
    """Logistics sees the whole chain, with a plain sentence a bot or a screen reader can read."""
    import re

    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    assert page.get_by_text("Who depends on a vendor?").first.is_visible()
    sentence = page.get_by_text(re.compile("depends? on it")).first
    sentence.wait_for(timeout=15000)
    assert "Vendor " in sentence.inner_text()
    assert "does not predict late deliveries" in page.inner_text("body")
    assert_calm(page, "the Planning desk with the impact chain")


def test_the_purchasing_desk_shows_which_products_depend_on_a_vendor_and_no_customer_data(
    new_page, app_server
):
    """Purchasing may see the PRODUCT level only: no customers, no order counts, no stock."""
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    settle(page)
    assert page.get_by_text("Which products depend on this vendor?").first.is_visible()
    body = page.inner_text("body")
    assert "Basis: this shows which products depend on the vendor" in body
    assert (
        "open customer order" not in body
        and "Customer 0" not in body
        and "below safety" not in body.split("Which products depend on this vendor?")[1]
    )
    assert_calm(page, "the Purchasing desk with the product view")


def test_the_planning_desk_offers_an_honest_draft_for_a_customer_and_never_a_send_button(
    new_page, app_server
):
    """The notice is a draft to copy: it says it is a precaution, holds no address, and there is no way to send it from the page."""
    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    page.get_by_text("Which customers should hear from us?").first.wait_for(
        timeout=20000
    )  # the page may take a few seconds to draw
    assert "never sends anything" in page.inner_text("body")
    draft = page.get_by_role("textbox", name="Draft (not sent: the app never sends it)")
    draft.wait_for(timeout=15000)
    text = draft.input_value()
    assert (
        "This is a precaution. None of your orders is delayed at this point" in text
        and "@" not in text
    )
    assert (
        page.get_by_role("button", name="Send").count() == 0
        and page.get_by_role("button", name="Approve and send").count() == 0
    )
    assert_calm(page, "the Planning desk with the customer notice")


def test_the_planning_desk_values_the_orders_behind_a_vendor_at_cost_for_a_manager(
    new_page, app_server
):
    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    page.get_by_text("What could a delay cost?").first.wait_for(
        timeout=20000
    )  # the page may take a few seconds to draw
    body = page.inner_text("body")
    assert (
        "AT COST" in body and "customer orders have no price" in body and "not a forecast" in body
    )
    assert_calm(page, "the Planning desk with the cost of delay")


def test_the_production_desk_says_in_one_sentence_which_batches_look_bad(new_page, app_server):
    import re

    page = new_page()
    sign_in(page, app_server["url"], "paul")
    open_page(page, "Production desk")
    settle(page)
    page.get_by_text("Which batches look bad?").first.wait_for(
        timeout=20000
    )  # the page may take a few seconds to draw
    sentence = page.get_by_text(re.compile(r"no batch shows|batch(?:es)? shows?")).first
    sentence.wait_for(timeout=15000)
    assert "scrap rate of 5% or more" in sentence.inner_text()
    assert_calm(page, "the Production desk")


def test_the_purchasing_desk_ranks_the_vendors_by_warning_signs_in_a_sentence(new_page, app_server):
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    settle(page)
    page.get_by_text("Which vendors need attention first?").first.wait_for(
        timeout=20000
    )  # the page may take a few seconds to draw
    body = page.inner_text("body")
    assert "Vendors to look at first on" in body and "does not say whose fault anything is" in body
    assert_calm(page, "the Purchasing desk with the vendor ranking")


# ---------------------------------------------------------------------------
# Admin: add a person, who can then sign in and sees the right menu
# ---------------------------------------------------------------------------
def test_an_admin_adds_a_person_who_can_then_sign_in_with_the_right_menu(
    new_page, app_server, state
):
    page = new_page()
    sign_in(page, app_server["url"], "admin")
    open_page(page, "Admin")
    page.get_by_text("Add a person").first.click()
    page.get_by_label("Username (letters and digits)").fill("pia")
    page.get_by_label("Full name").fill("Pia Planner")
    page.get_by_label("Password (at least 8 characters)", exact=True).fill("PiaPass12345")
    page.get_by_role("button", name="Add person").click()
    saved = wait_for(state, lambda st: "pia" in st["users"])
    assert "pia" in saved["users"] and saved["profiles"]["pia"] == {
        "department": "Purchasing",
        "role": "manager",
    }
    assert any(e["action"] == "person added" for e in saved["audit"])
    second = new_page()  # a different window: the new person signs in
    second.goto(app_server["url"])
    expect(second.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
    second.get_by_label("Username").fill("pia")
    second.get_by_label("Password", exact=True).fill("PiaPass12345")
    second.get_by_role("button", name="Sign in").click()
    expect(second.get_by_role("link", name="Alerts", exact=True)).to_be_visible(timeout=90000)
    assert "Purchasing desk" in menu(second) and "Admin" not in menu(second)


def test_the_purchasing_desk_says_in_one_sentence_what_its_table_shows(new_page, app_server):
    """The table is a picture to a screen reader or a bot. The sentence is the same fact as text."""
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    expect(
        page.get_by_text("Most late first: V04: 1 late order, the worst 7 days late")
    ).to_be_visible(timeout=90000)


def test_approving_the_same_chase_email_twice_sends_it_only_once(new_page, app_server, state):
    """Found by a bot's judge: the second approval used to reset the draft to 'approved', so the vendor got the same e-mail twice."""
    page = new_page()
    reset_mail(
        app_server["folder"]
    )  # start from an empty outbox: an earlier journey may have sent this e-mail already
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Purchasing desk")
    approve = page.get_by_role("button", name="Approve and send this chase email")
    expect(approve).to_be_visible(timeout=90000)
    before = len(state()["outbox"])
    approve.click()
    wait_for(state, lambda st: len(st["outbox"]) > before)
    settle(page)
    approve.click()  # the double click, a second visit, an impatient second try
    settle(page)
    page.wait_for_timeout(2000)
    assert len(state()["outbox"]) == before + 1
    expect(page.get_by_text("already sent")).to_be_visible()


def test_the_daily_briefing_gives_each_department_its_own_numbers_and_nothing_else(
    new_page, app_server
):
    """Purchasing, Production and Logistics each open the briefing: a plain sentence per item, and nobody sees another department's data."""
    for user, department in (
        ("maria", "Purchasing"),
        ("paul", "Production"),
        ("lena", "Logistics"),
    ):
        page = new_page()
        sign_in(page, app_server["url"], user)
        open_page(page, "Daily briefing")
        settle(page)
        page.get_by_text(f"Daily briefing for {department}").first.wait_for(timeout=15000)
        body = page.inner_text("body")
        assert "decides nothing" in body, user
        if department == "Purchasing":
            assert (
                "Open orders past their date" in body
                and "Customer 0" not in body
                and "Production orders short" not in body
            )
        if department == "Production":
            assert (
                "Production orders short of material" in body
                and "Customer 0" not in body
                and "Open orders past their date" not in body
            )
        if department == "Logistics":
            assert (
                "Customers who should hear from us" in body
                and "Vendors to look at first" not in body
            )
        assert_calm(page, f"the Daily briefing for {department}")


def test_the_production_desk_says_in_one_sentence_which_orders_are_short_of_material(
    new_page, app_server
):
    import re

    page = new_page()
    sign_in(page, app_server["url"], "paul")
    open_page(page, "Production desk")
    settle(page)
    assert page.get_by_text("Which orders are short of material?").first.is_visible()
    sentence = page.get_by_text(
        re.compile("start in the next 7 days|no production order is planned")
    ).first
    sentence.wait_for(timeout=15000)
    assert "A warning, not a promise" in page.inner_text("body")
    assert_calm(page, "the Production desk with the readiness section")


def test_the_planning_desk_says_in_one_sentence_where_the_safety_stock_looks_wrong(
    new_page, app_server
):
    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    page.get_by_text("Is the safety stock right?").first.wait_for(
        timeout=30000
    )  # the page computes many sections one after the other: the last one is drawn last
    sentence = page.get_by_text("to raise the safety stock of").first
    sentence.wait_for(timeout=15000)
    assert "decision for a person" in page.inner_text("body")
    assert_calm(page, "the Planning desk with the safety stock advice")


def test_the_planning_desk_says_in_one_sentence_whether_a_carrier_or_a_customer_is_causing_trouble(
    new_page, app_server
):
    import re

    page = new_page()
    sign_in(page, app_server["url"], "lena")
    open_page(page, "Planning desk")
    settle(page)
    page.get_by_text("Are carriers or customers causing trouble?").first.wait_for(timeout=30000)
    sentence = page.get_by_text(
        re.compile("none of the three logistics rules fires|logistics rules? fires?")
    ).first
    sentence.wait_for(timeout=30000)
    assert "says where to look, not why" in page.inner_text("body")
    assert_calm(page, "the Planning desk with the logistics rules")


def test_the_ask_page_offers_the_team_of_specialists_as_a_switch_that_says_it_only_reads(
    new_page, app_server
):
    page = new_page()
    sign_in(page, app_server["url"], "maria")
    open_page(page, "Ask the radar")
    settle(page)
    switch = page.get_by_text("Ask the team of specialists").first
    switch.wait_for(timeout=20000)
    assert switch.is_visible()
    assert "The team only reads: it never sends or saves anything" in page.inner_text(
        "body"
    )  # visible on the page, not only in a hover tooltip
    assert_calm(page, "the Ask page with the team switch")


def test_the_production_desk_shows_downtime_safety_and_the_plant_rules_each_marked_as_demonstration_data(
    new_page, app_server
):
    page = new_page()
    sign_in(page, app_server["url"], "paul")
    open_page(page, "Production desk")
    settle(page)
    for heading in (
        "Machines and downtime (demonstration data)",
        "Safety (demonstration data, no personal data)",
        "Do the plant rules fire today? (demonstration data)",
    ):
        page.get_by_role("heading", name=heading).wait_for(timeout=30000)
    body = page.inner_text("body")
    assert (
        body.count("Demonstration data") >= 2
        or body.count("no machine downtime data") + body.count("no safety data") >= 1
    )
    assert (
        "reporter" not in body.lower() and "employee" not in body.lower()
    )  # nothing here can point to a person
    assert_calm(page, "the Production desk with downtime and safety")
