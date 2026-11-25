# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The chaos bots against the real app, as tests (off by default, like the other browser tests:  $env:RADAR_BROWSER_TESTS = "1").

Every scenario must find no problem on the real app, AND the two-windows scenario must still CATCH the bug it was built for: it is run once more
against a throwaway copy whose send lock has been removed (how the app behaved before the fix), and it must report duplicates there.
"""

import os

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")
from evaluation import run_chaos  # noqa: E402
from evaluation.bot_box import open_box  # noqa: E402


@pytest.fixture(scope="module")
def chaos_box():
    if os.getenv("RADAR_BROWSER_TESTS") != "1":
        pytest.skip('Browser tests are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1".')
    with open_box(slow_mail_seconds=run_chaos.SLOW_MAIL_SECONDS) as opened:
        yield opened


@pytest.mark.parametrize("name", list(run_chaos.SCENARIOS))
def test_every_chaos_scenario_finds_no_problem_on_the_real_app(browser, chaos_box, name):
    (outcome,) = run_chaos.run_scenarios(chaos_box, browser, [name])
    assert outcome["ok"], outcome["problems"]


def test_the_two_windows_scenario_still_catches_a_duplicate_when_the_send_lock_is_removed(browser):
    if os.getenv("RADAR_BROWSER_TESTS") != "1":
        pytest.skip("Browser tests are off.")
    with open_box(slow_mail_seconds=run_chaos.SLOW_MAIL_SECONDS, break_send_lock=True) as broken:
        problem_lists = run_chaos.two_tabs_same_draft(broken, browser, rounds=2)[0]
    assert any(p.startswith("DUPLICATE:") for p in problem_lists), (
        "the chaos bot no longer notices the bug it was built to catch"
    )
