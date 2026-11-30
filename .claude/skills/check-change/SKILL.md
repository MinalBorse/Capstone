---
name: check-change
description: Checks a code change in this project before it counts as done - lint, the personal-path check, the whole test suite, and a look at any changed page in a real browser. Use after editing code or tests, before saying a change is finished, and before a commit.
---

Run these in the project folder, in this order. Stop at the first one that fails and fix it.

1. `uv run ruff check .`
   Use the project's own pinned checker through `uv run`, not another copy of ruff: a newer one once hid three findings.
2. `uv run python evaluation/scrub_paths.py --check`
   No personal path or key may be in any file.
3. `uv run pytest tests -n 4`
   The WHOLE suite, not only the tests near the change. It is free: no test calls a real model.
4. If a page changed (anything in `views/`, `app/ui/` or `streamlit_app.py`): look at the real page.
   Start a throwaway copy of the app with `evaluation/bot_box.py`, open the page, take a screenshot and read it.
   Every first version of a layout in this project had a fault that no test showed.
   Then run the browser tests, which are off by default: set `RADAR_BROWSER_TESTS` to `1`, then `uv run pytest tests/browser`.
   The simulations read the real pages; a redesign once broke one of them unnoticed.

Then report, in plain words:

- what was checked and passed
- what was NOT checked (for example: "not looked at in a browser", "not run with a real model")

Never weaken or delete a test to make a change pass. If a pinned promise changes on purpose, change the test and write the reason in it.
