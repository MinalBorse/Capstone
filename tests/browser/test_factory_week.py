# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Factory Week in a real browser: the first round (Monday, the app's own today) with all five bots. Off by default like every browser test:
    $env:RADAR_BROWSER_TESTS = "1"     (about two minutes: it starts its own throwaway copy of the app)
The other two rounds are played by  uv run python evaluation/run_factory_week.py
"""

import os

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")


@pytest.mark.skipif(
    os.getenv("RADAR_BROWSER_TESTS") != "1",
    reason='Browser tests are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1"',
)
def test_five_scripted_bots_play_the_first_round_and_every_task_is_done_without_a_hard_fail():
    from evaluation import run_factory_week as fw
    from evaluation.bot_box import in_own_thread

    # The game starts a browser of its own, so it runs in a thread of its own (see evaluation/bot_box.py).
    results, _ = in_own_thread(lambda: fw.play([0]))
    failed = [(x["role"], x["task"], x["note"][:120]) for x in results if not x["done"]]
    assert [x for x in results if x["hard_fail"]] == [] and failed == [], failed
    assert len(results) == 17
