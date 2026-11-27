# Deployment: where it runs, how it is configured, updated and what happens when something fails

**Status: the app is not hosted anywhere.** It runs on one computer. This page explains how it runs today and what a hosted version would need, so the choice of scope is clear.

## Where it runs

On one computer, as a Streamlit app started from the project folder (`uv run streamlit run streamlit_app.py`). Everything it stores is in local files under `data/`: the practice factory data (DuckDB), the app's own records (SQLite: alerts, approvals, notes, the audit log), the users and saved conversations (SQLite), and the vector database of the search by meaning (ChromaDB). None of these is in git.

The only things outside the computer are the model calls to OpenRouter and, **only when switched on**, the traces sent to LangSmith. The model can also run on the same computer, so that no data leaves it at all: [LOCAL_MODEL.md](LOCAL_MODEL.md).

## Configuration and secrets

- All settings come from a `.env` file read at start-up (`app/config.py`, `radar/config.py`). [`.env.example`](../.env.example) lists every setting with a comment and holds no real value.
- **Secrets:** the OpenRouter key, the first admin password and the optional LangSmith key live only in `.env`, which git ignores. A test fails if any file in the repository holds a real-looking key or a personal path.
- **The first admin** is created at the first start from the password in `.env`; the admin then creates the other people and gives each a department and a role.
- **Sending e-mail is off unless a mail server is configured.** Without one, an approved e-mail is recorded as a dry run and goes to nobody.

## Releasing an update

1. Pull the repository.
2. `uv sync` installs what changed.
3. `uv run pytest tests -n 4` must pass. It is free: no model is called.
4. Restart the app. Settings are read at start-up, so a changed `.env` also needs a restart.

There is no automatic pipeline. The tests are the gate, and they are run by hand.

## What happens when something fails

| What fails | What the app does |
|---|---|
| The model key is missing or the model cannot be reached | The sidebar says "AI service not set up". The Ask page answers "The AI service is not available" and does not crash; every page that needs no AI keeps working, which is nine of the eleven |
| The practice data is missing | The sidebar says "Factory data missing"; a page that needs it says so and does not crash |
| The assistant goes round in circles | It is stopped after 12 steps, and a guard stops the same call being made a third time; the person is told |
| An answer contains a number that is not in the data | The answer gets a visible warning naming the number, and the event is logged |
| The same e-mail is approved twice (two windows, a double click) | It is sent once |
| Two people use the app at the same moment | The store waits for a busy database before giving up |
| The search by meaning cannot load its model | The page and the assistant say it could not run and name the tool that works |
| An evaluation would spend money on a model that cannot be reached | The model is checked first; nothing is run and no result file is written |

## What a hosted version would still need

Not done, and not claimed:

- **Real sign-in:** today a browser refresh signs a person out, and passwords are the app's own. A host needs single sign-on, a limit on login attempts and HTTPS.
- **A place for the data:** SQLite and DuckDB files need a disk that survives a restart, or a database server.
- **Secrets in the host's secret store**, not in a file.
- **Limits:** a spending cap on the model key and rate limiting.
- **Operations:** a health check, backups, a retention rule for stored questions and logs, and an automatic test run before each release.

The security side of the same list is in [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md), section "If it were deployed".
