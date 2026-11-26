# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The banner in a REAL browser: it must stay readable in the narrow column of the sign-in page and stay slim on a work page. Off by default like every browser test:
    $env:RADAR_BROWSER_TESTS = "1"     (about 1.5 minutes: it starts its own throwaway copy of the app)
Why this test exists: on 2026-11-26 the author opened the sign-in page and the title was one letter per line. No test without a browser can see a layout.
"""

import os

import pytest

pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")


@pytest.mark.skipif(
    os.getenv("RADAR_BROWSER_TESTS") != "1",
    reason='Browser tests are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1"',
)
def test_the_banner_is_readable_on_the_sign_in_page_and_slim_on_a_work_page_also_in_a_narrow_window():
    from playwright.sync_api import sync_playwright

    from evaluation.bot_box import make_page, open_box, settle, sign_in_as

    def measure(page):
        page.locator(".pl-band h1").first.wait_for(timeout=30000)
        return page.locator(".pl-band h1").first.bounding_box(), page.locator(
            ".pl-band"
        ).first.bounding_box()

    with open_box() as box, sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (1440, 600):
            context, page = make_page(browser, box.url)
            page.set_viewport_size({"width": width, "height": 900})
            page.goto(box.url)
            settle(page)
            title, band = measure(page)  # the sign-in page: the banner is in a narrow column
            assert title["width"] >= 180 and title["height"] <= 80, (
                f"the title is squeezed on the sign-in page at {width}px: {title}"
            )
            assert band["height"] <= 170, (
                f"the banner is tall on the sign-in page at {width}px: {band}"
            )
            sign_in_as(page, box.url, "maria")
            settle(page)
            title, band = measure(page)  # a work page
            assert title["width"] >= 100 and title["height"] <= 80, (
                f"the title is squeezed on a work page at {width}px: {title}"
            )
            assert band["height"] <= 130, (
                f"the banner takes too much room on a work page at {width}px: {band}"
            )
            context.close()
        browser.close()
