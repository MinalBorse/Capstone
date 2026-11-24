# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
tests/browser/conftest.py - the fixtures for the browser journeys and the scripted-bot tests. The safe box itself is in evaluation/bot_box.py
(one copy of the safety code, shared with the browser bots): a throwaway copy of the project with no .env, localhost only, e-mail as a dry run.

THEY ARE OFF BY DEFAULT. Turn them on with   $env:RADAR_BROWSER_TESTS = "1"   and, once:
    uv add --dev playwright     then     uv run playwright install chromium
"""

import os

import pytest

from evaluation.bot_box import USERS, make_page, open_box, read_state  # noqa: F401  (USERS is used by the journeys)


@pytest.fixture(scope="session")
def app_server():
    """The real app in a throwaway copy, with accounts and alerts. Skipped unless the browser tests are switched on."""
    if os.getenv("RADAR_BROWSER_TESTS") != "1":
        pytest.skip(
            'Browser journeys are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1"  (see tests/browser/conftest.py).'
        )
    with open_box() as box:
        yield {"url": box.url, "folder": box.folder}


@pytest.fixture
def state(app_server):
    """A function that reads what the app SAVED (outbox, notes, audit, users). The judge never trusts the screen."""
    return lambda: read_state(app_server["folder"])


@pytest.fixture(scope="session")
def browser():
    pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        chromium = pw.chromium.launch()
    except Exception as error:  # noqa: BLE001
        pw.stop()
        pytest.skip(
            f"No browser installed. Run:  uv run playwright install chromium   ({str(error)[:80]})"
        )
    yield chromium
    chromium.close()
    pw.stop()


@pytest.fixture
def new_page(browser, app_server):
    """A function that opens a fresh browser window that may only reach the app on 127.0.0.1."""
    opened = []

    def make():
        context, page = make_page(browser, app_server["url"])
        opened.append(context)
        return page

    yield make
    for context in opened:
        context.close()
