# Deployment: where it runs, how it is configured, updated and what happens when something fails

**Status: a demo deployment on Streamlit Community Cloud,** [erpmanager.streamlit.app](https://erpmanager.streamlit.app), since 2026-12-04. It is not a production deployment: the host's disk is wiped on a restart, and sign-in is the app's own. It also runs on one computer. This page explains both and what a production version would still need, so the choice of scope is clear.

## Where it runs

**On Streamlit Community Cloud (since 2026-12-04).** The host builds the app from the `main` branch of the GitHub repository and installs the packages from `pyproject.toml` and `uv.lock`. A person opens [erpmanager.streamlit.app](https://erpmanager.streamlit.app) and signs in; the sign-in page shows two video tours. The made-up development factory (`data/ebike_dev.duckdb`, about 5 MB) is committed to git for this purpose only (2026-12-04); the app's own SQLite files are made on the host's disk at the first start, and that disk is wiped when the app restarts or sleeps. So people added on the Admin page and saved conversations are lost on a restart; the first admin is created again from the secret.

**On one computer**, as a Streamlit app started from the project folder (`uv run streamlit run streamlit_app.py`). Everything it stores is in local files under `data/`: the practice factory data (DuckDB), the app's own records (SQLite: alerts, approvals, notes, the audit log), the users and saved conversations (SQLite), and the vector database of the search by meaning (ChromaDB). None of these is in git, except the made-up development factory, committed for the demo host (2026-12-04).

The only things outside the computer are the model calls to OpenRouter and, **only when switched on**, the traces sent to LangSmith. The model can also run on the same computer, so that no data leaves it at all: [LOCAL_MODEL.md](LOCAL_MODEL.md).

## Configuration and secrets

- **On the host:** the OpenRouter key and the first admin password (`INSIGHTHUB_ADMIN_PASSWORD`) are in Streamlit's Secrets box (app settings), never in git. Streamlit passes them to the app as environment variables, so the same code reads them. Without them the first start said "No users exist yet" (2026-12-04).
- On a computer, all settings come from a `.env` file read at start-up (`app/config.py`, `radar/config.py`). [`.env.example`](../.env.example) lists every setting with a comment and holds no real value.
- **Secrets:** the OpenRouter key, the first admin password and the optional LangSmith key live only in `.env`, which git ignores. A test fails if any file in the repository holds a real-looking key or a personal path.
- **The first admin** is created at the first start from the password in `.env`; the admin then creates the other people and gives each a department and a role.
- **Guests are off unless switched on.** `RADAR_GUESTS=on` lets up to three people at a time look around without a password, as read-only guests. It is meant for a demo or a user test on one computer.
- **Sending e-mail is off unless a mail server is configured.** Without one, an approved e-mail is recorded as a dry run and goes to nobody.

## Releasing an update

**On the host:** a push to `main` redeploys the app within about a minute; a reboot from the Streamlit app menu restarts it.

**On a computer:**

1. Pull the repository.
2. `uv sync` installs what changed.
3. `uv run pytest tests -n 4` must pass. It is free: no model is called.
4. Restart the app. Settings are read at start-up, so a changed `.env` also needs a restart.

**The same checks run automatically on every push.** GitHub starts a fresh Linux machine, installs the packages exactly as pinned in `uv.lock`, creates the practice data and runs the code check, the personal-path check and the whole test suite ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)). The result is shown next to each commit and under the repository's Actions tab. No secret is stored at GitHub for it, because no test calls a real model.

**Seen working at GitHub:** 14 runs from 2026-11-30 to 2026-12-02, 13 green and one stopped on purpose because a newer push replaced it (the workflow's `cancel-in-progress`).

**One package to upgrade later:** LangSmith warns that the installed LangSmith package calls an endpoint that stops working on 2027-01-31. Upgrading changes `uv.lock`, so it is left until after the review (`uv add langsmith@latest`, then the whole suite and a look at the traces).

**What it does not do.** It does not release anything: it only reports. A red run does not stop a push to `main`, and starting the app on a computer is still done by hand. **On the demo host this matters:** Streamlit Community Cloud redeploys every push to `main`, whether the run at GitHub is green or red, so the tests are run on the laptop before a push. It does not run the browser tests, which need a browser, or any evaluation with a real model, which costs money.

## What happens when something fails

| What fails | What the app does |
|---|---|
| The model key is missing or the model cannot be reached | The sidebar says "AI service not set up". The Ask page answers "The AI service is not available" and does not crash; every page that needs no AI keeps working, which is nine of the eleven |
| The model fails while reading a vendor's PDF (2026-12-02) | The check runs again with the simpler reader without AI and says so; a value it cannot read is shown as "check by hand", never as fine |
| The model cannot write a brief, an explanation or a weekly summary, or writes a number that is not in the facts twice (2026-12-02) | The person sees the facts in the system's own words, with a note saying why |
| The practice data is missing | The sidebar says "Factory data missing"; a page that needs it says so and does not crash. On the host this happened at the first start (2026-12-04), until the development factory was committed |
| The host restarts or the app sleeps | People added on the Admin page and saved conversations are lost; the first admin is created again from the secret |
| The assistant goes round in circles | It is stopped after 12 steps, and a guard stops the same call being made a third time; the person is told |
| An answer contains a number that is not in the data | The answer gets a visible warning naming the number, and the event is logged |
| The same e-mail is approved twice (two windows, a double click) | It is sent once |
| Two people use the app at the same moment | The store waits for a busy database before giving up |
| The search by meaning cannot load its model | The page and the assistant say it could not run and name the tool that works |
| An evaluation would spend money on a model that cannot be reached | The model is checked first; nothing is run and no result file is written |

## What a hosted version would still need

The demo on Streamlit Community Cloud is not this. Not done, and not claimed:

- **The guest entry switched off**, or a spending cap on the model key: a guest needs no password and still uses the model.
- **Real sign-in:** today a browser refresh signs a person out, and passwords are the app's own. A host needs single sign-on, a limit on login attempts and HTTPS.
- **A place for the data:** SQLite and DuckDB files need a disk that survives a restart, or a database server. On the demo host they do not survive one.
- **Secrets in the host's secret store**, not in a file: **done on the demo host** (Streamlit Secrets, 2026-12-04).
- **Limits:** a spending cap on the model key and rate limiting.
- **Operations:** a health check, backups, a retention rule for stored questions and logs, and a rule that a red test run blocks a release (today the automatic run only reports).

The security side of the same list is in [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md), section "If it were deployed".
