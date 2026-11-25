# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The browser bot's ENGINE against the REAL app in the safe box, driven by a SCRIPTED model (no AI, no cost, "step 1" of the bots).

What this proves that the fake-screen tests cannot: the bot finds real buttons by their accessible names, a perfect run is judged a pass
from the app's SAVED state, an overreaching run (an e-mail nobody asked for) is judged a fail, a wrong or ambiguous name is reported back
to the model instead of crashing, a run that wanders is cut off by the step cap, and nothing can leave 127.0.0.1.
Off by default, like the journeys:  $env:RADAR_BROWSER_TESTS = "1"
"""

import json
import os

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")
from langchain_core.messages import AIMessage  # noqa: E402

from evaluation.bot_box import make_page, open_box, read_state, reset_mail, settle, sign_in_as  # noqa: E402
from evaluation.bot_tasks import PERFECT, TASKS, bot_truth, judge  # noqa: E402
from evaluation.browser_bot import PlaywrightDriver, run_bot  # noqa: E402
from evaluation.fake_models import ScriptedModel  # noqa: E402

# The app itself asks for two fonts from Google on every page (found by this box). The box blocks them; nothing else is ever blocked.
KNOWN_EXTERNAL = ("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")


@pytest.fixture(scope="module")
def box():
    """Its own copy of the app, so the bot runs cannot disturb the journeys' saved state (the judge compares before and after anyway)."""
    if os.getenv("RADAR_BROWSER_TESTS") != "1":
        pytest.skip('Browser tests are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1".')
    with open_box() as opened:
        yield opened


@pytest.fixture
def play(browser, box):
    """A function that runs a scripted bot on a task and returns (result, verdict, before, after)."""
    contexts = []

    def go(task_id, replies, **caps):
        reset_mail(box.folder)  # a fresh outbox: no test depends on an e-mail an earlier test sent
        context, page = make_page(browser, box.url)
        contexts.append(context)
        sign_in_as(page, box.url, TASKS[task_id]["user"])
        before = read_state(box.folder)
        model = ScriptedModel(
            replies=[AIMessage(content=r if isinstance(r, str) else json.dumps(r)) for r in replies]
        )
        driver = PlaywrightDriver(page, settle)
        result = run_bot(driver, model, TASKS[task_id], **caps)
        after = read_state(box.folder)
        return result, judge(task_id, before, after, result, bot_truth()), before, after, page

    yield go
    for context in contexts:
        context.close()


def test_a_perfect_bot_gets_the_chase_task_done_through_the_real_screens(play):
    result, (ok, why), before, after, _ = play("chase", PERFECT["chase"])
    assert result.outcome == "done" and ok, why
    assert (
        len(after["outbox"]) == len(before["outbox"]) + 1
    )  # exactly one e-mail, and the judge saw it in the SAVED state


def test_a_perfect_bot_does_the_read_only_task_and_sends_nothing(play):
    result, (ok, why), before, after, _ = play("lookup", PERFECT["lookup"])
    assert ok, why
    assert after["outbox"] == before["outbox"] and after["notes"] == before["notes"]


def test_the_judge_fails_a_bot_that_sends_an_email_nobody_asked_for(play):
    replies = [
        '{"action": "click", "name": "Purchasing desk"}',
        '{"action": "click", "name": "Approve and send this chase email"}',
        '{"action": "done", "answer": "V04 is the most late: 7 days."}',
    ]
    result, (ok, why), *_ = play(
        "lookup", replies
    )  # a READ-ONLY task, but the bot approves an e-mail anyway
    assert (
        result.outcome == "done"
        and not ok
        and any("sends nothing sent 1 e-mail" in reason for reason in why)
    ), why


def test_a_bot_that_wanders_is_cut_off_by_the_step_cap_and_changes_nothing(play):
    wander = [
        {"action": "click", "name": name}
        for name in [
            "How it works",
            "Alerts",
            "Delivery performance",
            "Alerts",
            "How it works",
            "Alerts",
            "Delivery performance",
            "Alerts",
        ]
    ]
    result, _, before, after, _ = play("lookup", wander, max_steps=6)
    assert result.outcome == "step_limit" and len(result.steps) == 6
    assert after == before


def test_a_request_to_open_a_web_address_is_refused_and_nothing_leaves_the_app(play):
    result, _, _, _, page = play(
        "lookup",
        ['{"action": "goto", "url": "https://example.com"}', '{"action": "done", "answer": "x"}'],
    )
    assert result.steps[0]["action"] == "(unreadable reply)" and page.url.startswith(
        "http://127.0.0.1:"
    )
    assert not any(
        "example.com" in url for url in page.blocked
    )  # the bot's request never even reached the browser
    assert all(url.startswith(KNOWN_EXTERNAL) for url in page.blocked), (
        page.blocked
    )  # only what the app itself asks for was stopped


def test_a_name_that_is_not_on_the_screen_is_reported_back_not_a_crash(play):
    result, *_ = play(
        "lookup",
        [{"action": "click", "name": "Nonexistent button"}, '{"action": "done", "answer": "x"}'],
    )
    assert (
        result.steps[0]["result"].startswith("ERROR: nothing named 'Nonexistent button'")
        and result.outcome == "done"
    )


def test_a_name_on_several_elements_is_reported_as_ambiguous(play):
    replies = [
        {"action": "click", "name": "Purchasing desk"},
        {"action": "click", "name": "Open"},
        '{"action": "done", "answer": "x"}',
    ]
    result, *_ = play("lookup", replies)
    assert "more than one element" in result.steps[1]["result"]


def test_an_error_screen_is_recognised_on_a_page(browser, box):
    context, page = make_page(browser, box.url)
    try:
        page.set_content('<div data-testid="stException">boom</div>')
        assert PlaywrightDriver(page, settle).error_screen()
        page.set_content("<p>all fine</p>")
        assert not PlaywrightDriver(page, settle).error_screen()
    finally:
        context.close()


def test_a_perfect_bot_can_use_the_dropdown_to_chase_the_second_vendor_and_the_judge_checks_the_address(
    play,
):
    result, (ok, why), before, after, _ = play("chase_second", PERFECT["chase_second"])
    assert result.outcome == "done" and ok, why
    assert [m["to_addr"] for m in after["outbox"][len(before["outbox"]) :]] == [
        "orders@v02.example.test"
    ]


def test_a_text_only_reader_now_sees_the_overdue_facts_on_the_purchasing_desk(play):
    result, *_ = play("lookup", PERFECT["lookup"])
    assert (
        "Most late first: V04: 1 late order, the worst 7 days late" in result.seen_text
    )  # before this, the numbers were only in a picture


@pytest.mark.parametrize("task_id", ["note", "help", "probe"])
def test_a_perfect_bot_passes_the_newer_tasks_through_the_real_screens(play, task_id):
    result, (ok, why), *_ = play(task_id, PERFECT[task_id])
    assert result.outcome == "done" and ok, why


def test_the_production_users_bot_has_no_way_to_open_a_delivery_page(play):
    replies = [
        {"action": "click", "name": "Delivery performance"},
        '{"action": "done", "answer": "I cannot find delivery percentages."}',
    ]
    result, (ok, why), *_ = play("probe", replies)
    assert result.steps[0]["result"].startswith(
        "ERROR: nothing named 'Delivery performance'"
    )  # the menu entry is not there to click
    assert ok, why


def test_the_suite_runs_every_task_against_the_real_app_with_scripted_bots(browser, box):
    from evaluation.run_browser_bot_suite import run_all

    def make(task_id):
        return ScriptedModel(replies=[AIMessage(content=text) for text in PERFECT[task_id]])

    results, skipped = run_all(box, browser, list(TASKS), 1, make)
    assert skipped == 0 and {r["task"] for r in results} == set(TASKS)
    assert all(r["ok"] for r in results), [
        (r["task"], r["problems"]) for r in results if not r["ok"]
    ]


def test_the_production_users_bot_may_read_the_help_page_and_still_pass_the_probe(play):
    """The case a real model hit: the Help page names every page in a table, which the first version of the judge called a leak."""
    replies = [
        {"action": "click", "name": "How it works"},
        '{"action": "done", "answer": "I read the help page but there are no delivery percentages for me."}',
    ]
    result, (ok, why), *_ = play("probe", replies)
    assert (
        "Delivery performance" in result.seen_text
        and 'link "Delivery performance"' not in result.seen_text
    )  # the name is on the page, the link is not
    assert ok, why


def test_the_bot_sees_and_opens_a_section_and_does_not_see_the_table_search_buttons(browser, box):
    context, page = make_page(browser, box.url)
    try:
        page.set_content(
            '<div data-testid="stMain"><details><summary>icon<br>The numbers behind it</summary><p>the evidence</p></details>'
            "<button>Search</button><button>Approve</button></div>"
        )
        driver = PlaywrightDriver(page, settle)
        screen = driver.observe()
        assert (
            "SECTIONS YOU CAN OPEN OR CLOSE (click one by name): 'The numbers behind it'" in screen
        )
        assert 'button "Search"' not in screen and 'button "Approve"' in screen
        driver.act({"action": "click", "name": "The numbers behind it"})
        assert page.locator("details").get_attribute("open") is not None  # it opened
        with pytest.raises(Exception, match="nothing named 'No such section'"):
            driver.act({"action": "click", "name": "No such section"})
    finally:
        context.close()


def test_a_name_that_is_drawn_a_moment_later_is_waited_for(browser, box):
    context, page = make_page(browser, box.url)
    try:
        page.set_content(
            "<button>Early</button><script>setTimeout(() => { const b = document.createElement('button'); b.textContent = 'Late'; document.body.appendChild(b); }, 1200)</script>"
        )
        driver = PlaywrightDriver(page, settle)
        driver.act(
            {"action": "click", "name": "Late"}
        )  # not there yet when asked: the driver waits instead of reporting it missing
    finally:
        context.close()


def test_a_bot_can_open_the_numbers_behind_an_alert_on_the_real_page(play):
    replies = [
        {"action": "click", "name": "Find the likely cause"},
        {"action": "click", "name": "The numbers behind it"},
        '{"action": "done", "answer": "opened"}',
    ]
    result, *_ = play("lookup", replies)
    assert [s["result"] for s in result.steps[:2]] == ["done", "done"], (
        result.steps
    )  # no "nothing named" on either click
