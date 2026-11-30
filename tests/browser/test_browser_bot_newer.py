# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The four jobs for the newer pages, done by SCRIPTED perfect bots in a real browser. Off by default like every browser test:
    $env:RADAR_BROWSER_TESTS = "1"     (about 1.5 minutes: it starts its own throwaway copy of the app)
A real model plays them with  uv run python evaluation/run_browser_bot_newer.py --model SLUG
"""

import os

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")


@pytest.mark.skipif(
    os.getenv("RADAR_BROWSER_TESTS") != "1",
    reason='Browser tests are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1"',
)
def test_scripted_perfect_bots_can_do_the_four_jobs_on_the_newer_pages_and_the_judge_passes_them():
    from langchain_core.messages import AIMessage
    from playwright.sync_api import sync_playwright

    from evaluation import run_browser_bot_newer as rb
    from evaluation.bot_box import in_own_thread, open_box
    from evaluation.bot_tasks_newer import TASKS, newer_truth, perfect_replies
    from evaluation.fake_models import ScriptedModel

    truth = newer_truth(rb.MARKS["today"])
    replies = perfect_replies(truth)

    def make_model(task_id):
        return ScriptedModel(replies=[AIMessage(content=text) for text in replies[task_id]])

    def play():
        with open_box(today=rb.MARKS["today"]) as box, sync_playwright() as pw:
            browser = pw.chromium.launch()
            results, _ = rb.run_all(box, browser, list(TASKS), 1, make_model, truth=truth)
            browser.close()
        return results

    # This test starts a browser of its own, so it runs in a thread of its own: in a full run the shared
    # browser of the journeys is already running in the main thread, and a second one is refused there.
    results = in_own_thread(play)
    assert [(r["task"], r["problems"]) for r in results if not r["ok"]] == []
    assert len(results) == 4
