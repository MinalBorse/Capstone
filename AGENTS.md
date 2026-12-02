# AGENTS.md: how to work on this project

Instructions for an AI coding agent (and for a person) working on **AI ERP Manager**. They are the rules this project was actually built by; most of them are enforced by a test, named in brackets.

## What this project is

A Streamlit app that watches made-up factory data, raises alerts, finds their likely cause and drafts the next step; a person approves every action. Detection and cause finding are **plain code**. The Ask page and the file upload use a language model; since 2026-12-02 so do four buttons: reading a vendor's PDF (an order confirmation or a price list) on the Purchasing desk, a brief for a vendor meeting, an alert explained, and a weekly summary. In each, code checks what the model produced and a person decides.

| Folder | What is in it |
|---|---|
| `radar/` | the app's logic: rules, the cause finder, the assistant and its tools, permissions, the store |
| `views/` | one file per page |
| `app/` | settings, the model connection, users and conversations, shared page pieces |
| `evaluation/` | every evaluation and simulation, its pass marks and its saved results |
| `tests/` | the tests; `tests/browser/` needs a real browser and is off by default |
| `docs/` | the full documentation, the testing log and the assessments |

## Commands

```powershell
uv sync                                    # install
uv run python datasets/ebike/generate.py   # create the practice data
uv run pytest tests -n 4                   # the whole suite: free, no model is called
uv run ruff check .                        # lint
uv run ruff format <the files you changed> # format ONLY the files you changed
uv run python evaluation/scrub_paths.py --check   # no personal path in any file
uv run streamlit run streamlit_app.py      # the app
```

## Skills

Three procedures that are used again and again are kept as skills in [`.claude/skills/`](.claude/skills), so an agent loads one only when it needs it:

- `check-change`: the checks before a change counts as done
- `new-evaluation`: how an evaluation is added, pass marks first
- `record-finding`: how a change or a result is written down

[CLAUDE.md](CLAUDE.md) points a coding agent to this file and to the skills.

## Plan before you change anything

1. **Read the file first.** Never change a file from memory of what it contains.
2. **For anything that will be measured, write the pass marks first**, in `evaluation/simulation_targets.py` or `evaluation/experiment_targets.py`, with what is and is not covered.
3. Say what you will change and what could break, then change it.

## Rules for evaluations

- **A mark is never changed after a result is seen.** A failed mark stays on record.
- If a result shows a flaw in the test setup, fix the runner and **write an amendment next to the marks**, with the result that led to it. The earlier result stays.
- A scripted or partial run **never replaces an official report** (`evaluation/run_record.py`).
- When a judge is a model, test the judge too, with control cases.
- Read the failing answers, not only the scores, before deciding whose fault a failure is.

## Rules for code

- **No test calls a real model, sends a trace, or loads an embedding model.** Scripted stand-ins are used; `tests/conftest.py` enforces it.
- **Numbers come from tools, never from the model.** The assistant's tools call the same functions the pages use.
- **A person approves every e-mail, note and upload.** No read-only specialist may hold a tool that sends or saves [`tests/radar/test_team.py`].
- **Department and role decide what a person reaches**, inside the query, not as a filter afterwards.
- **Untrusted text never becomes an instruction**: tool results, a user's comment and an uploaded file are data.
- **Screens use plain words.** No developer command, internal code or raw dictionary on a page [`tests/radar/test_user_friendly.py`]. Colour is never the only signal.
- **One name:** AI ERP Manager [`tests/radar/test_one_name.py`].
- No personal path, no real key and no `.env` in the repository [`tests/radar/test_repository_hygiene.py`].

## Verify before you say it is done

1. `ruff check .` is clean.
2. **The whole suite passes**, not only the tests near your change: a documentation test once failed unnoticed after a targeted run.
3. **For a change to a page, look at the real page in a browser** (`evaluation/bot_box.py` starts a throwaway copy). Every first version of a layout in this project had a fault that only a screenshot showed.
4. Apply a multi-file change **all or nothing**: check every anchor before writing any file.
5. If a page changed, **run the browser tests too**: `$env:RADAR_BROWSER_TESTS = "1"`, then `uv run pytest tests/browser`. They are off by default and not part of the automatic run, and the simulations read the real pages: a redesign of the briefing once broke a simulation's reading, and nobody saw it for three days.
6. Say plainly what was checked and what was not.

GitHub runs checks 1 and 2, and the personal-path check, again on every push ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)). That is a second net, not a replacement: run them yourself first, and look at the page yourself, which no automatic run does.

## Record it

- `CHANGELOG.md`: what changed, in plain words.
- `docs/SIMULATION_AND_TESTING_LOG.md`: one entry per round, one row per finding, with its kind and status. **Your own mistakes are findings too.**
- Update every count that a document states [`tests/radar/test_docs.py` and `tests/radar/test_diagrams.py` check several].

## Never do

- Never commit `.env`, the files under `data/`, or a person's own result files for them.
- Never weaken or delete a test to make a change pass. If a pinned promise changes on purpose, update it and say why in the test.
- Never report a result that was not measured. "Not run" and "not seen in a browser" are valid, honest statuses.
