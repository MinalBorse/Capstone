# Deployment: where it runs, how it is configured, updated and what happens when something fails

**Status: the app is not hosted anywhere.** It runs on one computer. This page explains how it runs today and what a hosted version would need, so the choice of scope is clear.

## Where it runs

On one computer, as a Streamlit app started from the project folder (`uv run streamlit run streamlit_app.py`). Everything it stores is in local files under `data/`: the practice factory data (DuckDB), the app's own records (SQLite: alerts, approvals, notes, the audit log), the users and saved conversations (SQLite), and the vector database of the search by meaning (ChromaDB). None of these is in git.

The only things outside the computer are the model calls to OpenRouter and, **only when switched on**, the traces sent to LangSmith. The model can also run on the same computer, so that no data leaves it at all: [LOCAL_MODEL.md](LOCAL_MODEL.md).

## Configuration and secrets

- All settings come from a `.env` file read at start-up (`app/config.py`, `radar/config.py`). [`.env.example`](../.env.example) lists every setting with a comment and holds no real value.
- **Secrets:** the OpenRouter key, the first admin password and the optional LangSmith key live only in `.env`, which git ignores. A test fails if any file in the repository holds a real-looking key or a personal path.
- **The first admin** is created at the first start from the password in `.env`; the admin then creates the other people and gives each a department and a role.
- **Guests are off unless switched on.** `RADAR_GUESTS=on` lets up to three people at a time look around without a password, as read-only guests. It is meant for a demo or a user test on one computer.
- **Sending e-mail is off unless a mail server is configured.** Without one, an approved e-mail is recorded as a dry run and goes to nobody.

## Releasing an update

1. Pull the repository.
2. `uv sync` installs what changed.
3. `uv run pytest tests -n 4` must pass. It is free: no model is called.
4. Restart the app. Settings are read at start-up, so a changed `.env` also needs a restart.

**The same checks run automatically on every push.** GitHub starts a fresh Linux machine, installs the packages exactly as pinned in `uv.lock`, creates the practice data and runs the code check, the personal-path check and the whole test suite ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)). The result is shown next to each commit and under the repository's Actions tab. No secret is stored at GitHub for it, because no test calls a real model.

**Seen working at GitHub:** 14 runs from 2026-11-30 to 2026-12-02, 13 green and one stopped on purpose because a newer push replaced it (the workflow's `cancel-in-progress`).

**One package to upgrade later:** LangSmith warns that the installed LangSmith package calls an endpoint that stops working on 2027-01-31. Upgrading changes `uv.lock`, so it is left until after the review (`uv add langsmith@latest`, then the whole suite and a look at the traces).

**What it does not do.** It does not release anything: it only reports. A red run does not stop a push to `main`, and starting the app is still done by hand. It does not run the browser tests, which need a browser, or any evaluation with a real model, which costs money.

## What happens when something fails

| What fails | What the app does |
|---|---|
| The model key is missing or the model cannot be reached | The sidebar says "AI service not set up". The Ask page answers "The AI service is not available" and does not crash; every page that needs no AI keeps working, which is nine of the eleven |
| The model fails while reading a vendor's PDF (2026-12-02) | The check runs again with the simpler reader without AI and says so; a value it cannot read is shown as "check by hand", never as fine |
| The model cannot write a brief, an explanation or a weekly summary, or writes a number that is not in the facts twice (2026-12-02) | The person sees the facts in the system's own words, with a note saying why |
| The practice data is missing | The sidebar says "Factory data missing"; a page that needs it says so and does not crash |
| The assistant goes round in circles | It is stopped after 12 steps, and a guard stops the same call being made a third time; the person is told |
| An answer contains a number that is not in the data | The answer gets a visible warning naming the number, and the event is logged |
| The same e-mail is approved twice (two windows, a double click) | It is sent once |
| Two people use the app at the same moment | The store waits for a busy database before giving up |
| The search by meaning cannot load its model | The page and the assistant say it could not run and name the tool that works |
| An evaluation would spend money on a model that cannot be reached | The model is checked first; nothing is run and no result file is written |

## What a hosted version would still need

Not done, and not claimed:

- **The guest entry switched off**, or a spending cap on the model key: a guest needs no password and still uses the model.
- **Real sign-in:** today a browser refresh signs a person out, and passwords are the app's own. A host needs single sign-on, a limit on login attempts and HTTPS.
- **A place for the data:** SQLite and DuckDB files need a disk that survives a restart, or a database server.
- **Secrets in the host's secret store**, not in a file.
- **Limits:** a spending cap on the model key and rate limiting.
- **Operations:** a health check, backups, a retention rule for stored questions and logs, and a rule that a red test run blocks a release (today the automatic run only reports).

The security side of the same list is in [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md), section "If it were deployed".
