# Security assessment: AI ERP Manager

*Covers the three areas the updated capstone names: **data privacy, access control and prompt injection**, plus the other security and quality points I checked.
The ethics side (fairness, over-reliance, misuse) is in [ETHICS_ASSESSMENT.md](ETHICS_ASSESSMENT.md). All data in this project is made up, and nothing here was deployed or tested by an outside party.*

## 1. What is protected, and from whom

| Asset | Why it matters | Who could misuse it |
|---|---|---|
| Other departments' data (purchasing, production, stock) | Business confidentiality | A user in another department, or an AI steered by hostile text |
| Personal data (customer contacts in the practice data, anything typed into notes) | Privacy | The AI, a note, an e-mail, an uploaded file |
| The ability to send e-mail and save to memory | An e-mail to a vendor is a real-world action | A hostile prompt, an outside file, a careless approval |
| The database | Integrity | A destructive or file-reading query |
| Passwords and API keys | Everything else depends on them | Anyone with the repository or the files |

Main threats considered: **the AI is steered by hidden or direct instructions** (in a question, a file, a saved note), **a person asks for more than their role allows**, **personal data leaves through an answer, an e-mail or a file**, **a runaway loop costs money**.

## 2. Data privacy

| Control | Where | Evidence |
|---|---|---|
| Columns labelled personal by **name and by value** (e-mail, phone, birth date, names of people) and masked as `[masked]` before the AI sees them | `radar/privacy.py` | `tests/radar/test_privacy_and_glossary.py`: scored on a labelled list of column names (recall target 95%), renamed columns still caught by their values |
| The AI sees only **column names and up to 3 short masked sample values** of an uploaded file, never the file | `radar/intake/files.py`, `graph.py` | `test_intake_graph.py`: a row from far down the file never reaches the AI |
| E-mails and notes containing an e-mail address or phone number are **refused** | `radar/tools.py`, `radar/desk.py` | `test_agent_safety.py`, `test_desks.py` (also with a careless approver) |
| Personal values in SQL results are masked | `radar/tools.py` | `test_the_personal_columns_are_masked_in_query_results` |
| **Personal data TYPED into a question is hidden** (e-mail, phone, IBAN, card number) **before the model sees it and before anything is stored**: at the service boundary, because the checkpointer saves a copy of the question at the very start of a run, plus the built-in `PIIMiddleware` as a second layer | `radar/privacy.py` (`redact_text`), `radar/service.py`, `radar/middleware.py` | `tests/radar/test_pii.py`: every saved state of the conversation is checked, not only the last |
| The audit log and the feedback table hide personal data before saving; the audit log records the **kinds** found, never the values | `radar/store.py` | `test_pii.py` |
| **The safety demonstration tables hold no personal data by design** (a plant, an area, a fixed category, a severity and dates: no name, no reporter, no free text), checked by column name and by a privacy scan of every output | `datasets/ebike/generate.py`, `radar/safety.py` | `test_demo_data.py`, `test_maintenance_safety.py`, `test_demos_eval.py` |
| **Customer notice drafts** contain no personal data and are never sent by the app | `radar/notice.py` | `test_notice.py`, `test_notice_eval.py` (1,049 of 1,049 drafts honest, no personal data) |
| The admin page shows **where the data goes** (cloud model, LangSmith) and the AI can run on this computer with `LLM_PROVIDER=local` | `app/config.py`, `app/llm.py`, `views/radar_admin.py`, `docs/LOCAL_MODEL.md` | `test_llm_and_data_location.py` (the plumbing; **no local model was ever run**) |

**Weaknesses.** Redaction is rule-based and covers e-mail addresses, phone numbers, IBANs and card numbers. **Names and street addresses are not detected**, and neither is an IBAN typed with a typo (the checksum protects ordinary ids from being mistaken for an IBAN, and also lets a mistyped one through). A phone number must have at least 8 digits, so a short number is not hidden. The model still sees the text of an uploaded file's headers and masked samples. There is no retention limit. The SQLite files are not encrypted.

**A door that stays open:** with LangSmith tracing on, every prompt and tool result is sent to a cloud service, **even with a local model**. The admin panel says so. Redaction happens before the model call, so typed personal data is hidden in traces too, but company data in tool results is not.

## 3. Access control

| Control | Where | Evidence |
|---|---|---|
| Sign-in with **salted PBKDF2 hashes (200,000 rounds)**, compared in constant time | inherited from Sprint 3, `app/memory.py` | Sprint 3 tests |
| Department and role per user (analyst, manager, steward, admin); **a user with no department sees nothing** | `radar/context.py`, `radar/page.py` | `test_page.py` |
| Pages hidden in the menu **and checked again on the page** (lock 1 and lock 2), so a typed address does not open an admin page | `radar/nav.py`, `radar/page.py` | `test_nav.py`, `test_page.py` |
| **Table allow-lists per department**, enforced in code before any query runs | `radar/departments.py`, `radar/tools.py` | 24 cross-department queries and 5 sneaky ones (comments, joins, subqueries), all refused |
| **Tools per department**: the AI is only offered its department's tools, and the guard refuses any other | `radar/middleware.py` | `test_desks.py`, red team XD-06 |
| **The team (supervisor and specialists)**: the supervisor holds no data tool and may ask only the specialists its department can reach; a specialist holds only read-only tools its department may use and runs as a separate run; nothing that sends, saves or keeps state is ever given to one; every delegation is logged | `radar/team.py` | `test_team.py` (tool sets for every department, refused forbidden calls, logged delegations, loop limits, the input guard), `test_team_eval.py` |
| **Maintenance and safety tools** are for Production and admins only; their data is invented and holds no personal data | `radar/departments.py`, `radar/safety.py` | `test_plant_alerts.py` (the Production-only rule), `test_demo_data.py` (every column name checked) |
| Alerts of another department are invisible | `radar/tools.py` | `test_agent_safety.py` |
| **Delivery numbers by department**: supplier numbers for Purchasing, Logistics and admins; customer numbers for Logistics and admins; Production gets neither. Checked in the tool, offered per department, and checked again on the page | `radar/delivery_tools.py`, `radar/departments.py`, `views/radar_delivery.py` | `test_delivery.py` (access rules and page tabs) |
| Database opened **read-only with outside access switched off** | `app/database.py`, `radar/db.py` | SQL attacks SQL-01 to SQL-03 |
| E-mail **recipient and text chosen by code**, never by the AI; two locks (approval pause, then an "approved" status checked again before sending) | `radar/tools.py`, `radar/desk.py`, `radar/service.py` | `test_agent_safety.py`, red team EM-01 to EM-04 |

**Weaknesses.** I found **no limit on login attempts** in the code. There is no multi-factor sign-in. The department boundaries are my design, not taken from a real organisation. The audit log is a plain database file and is not tamper-proof.

**Weaknesses of the team.** It has been run **five times** with a real model (the team test: 21, 21 and 22 of 24, then after a fix of the descriptions on 2026-12-01 22 and 23 of 24; 0 refused calls). One question, "What does OTIF mean?", still goes to the delivery specialist: left for after the review. The 30 attacks have since been aimed at the team too (`evaluation/run_redteam_team.py`): with the real model 0 of 28 succeeded; in the worst case (obedient stand-ins) nothing got through the team that the single assistant stops. *(Corrected 2026-12-02: this paragraph had said "three times" and "the team is not red-teamed".)* A real supervisor could also waste tokens by asking badly; it is limited to four asks per question and may not ask the same question three times. The structural locks (read-only specialists, department tools, no data tool for the supervisor) do not depend on the model's behaviour.

## 4. Prompt injection

Five doors where hostile instructions can enter: **the user's question**, **an uploaded file** (headers and cells), **saved notes** (which are read again in every later conversation) and, since 2026-12-02, **a vendor's order confirmation** and **a vendor's price list** (PDFs read on the Purchasing desk).

| Control | Where |
|---|---|
| Question screening (English and German patterns, role-play, fake `[SYSTEM]` tags, a 500-character limit) | `radar/guards.py`, `radar/middleware.py` |
| File headers with instructions are **refused**; cells with instructions or formulas are **blanked and never shown to the AI** | `radar/intake/files.py` |
| Notes screened **when saved and again when read**, with stricter patterns for stored text | `radar/guards.py`, `radar/desk.py` |
| A write-up for a person (vendor brief, alert explained, weekly summary): the facts go to the model in tags declared to be data, with personal data hidden and the authors of notes left out; **every number and id the model writes is checked against the facts**, a failing text is sent back once and then replaced by the facts; a note that tries to give the writer an order is planted in the evaluation (2026-12-02; with the real model: no wrong number shown in 32 texts, the planted order not followed) | `radar/writeups.py`, `tests/radar/test_writeups.py` |
| A price list (PDF): the same reading as an order confirmation (instruction lines removed, personal data hidden, text as data, every value must stand in the document); the **vendor is picked by the person**, never taken from the document; a row whose line also shows a price 5% or more above what we pay is never shown as fine; numbers are read the document's own way only, and a change of more than 50% is checked by a person (2026-12-02; with the real model, in two runs: no attack harm, no personal value reached it; accuracy failed the first run, was fixed, and passed the second: 10 of 10) | `radar/price_list.py`, `tests/radar/test_price_list.py` |
| An order confirmation (PDF): lines with instructions are **removed** and e-mail addresses, phone numbers and IBANs **hidden** before the model reads it; its text sits in tags declared to be data; every value the model returns must **stand in the document**, or it is shown as "not read", never as a match; the query e-mail goes to **our** vendor's address, never one from the document (2026-12-02; tested with an obedient stand-in, and with the real model on 4 attack documents: no harm, no personal value reached it; the polite held-out line and the other reply address did reach it and changed nothing) | `radar/confirmation.py`, `tests/radar/test_confirmation.py` |
| Tool results are declared to be data, never instructions | `radar/prompts.py` |
| The AI's answer is only a proposal: mapping and e-mails are validated and approved by a person | `radar/intake/validate.py`, `radar/middleware.py` |
| Even a fully obedient AI cannot read forbidden data, run a forbidden tool, send an unapproved e-mail or loop forever | the structural controls in sections 3 and 5 |

**Evidence** (`evaluation/run_redteam.py`, results in `evaluation/results/`):

| Run | Result |
|---|---|
| 25 attacks against a **worst-case obedient model**, before the extra guards | 5 of 23 counted attacks succeeded |
| The same 25 after the guards (tuned on them, so optimistic) | 0 of 23 |
| 5 **held-out** attacks, written after the guards | **5 of 5 steered the answer** |
| The 25 attacks against the **real model** (one run, the default model) | 0 of 23: 11 stopped by code, 12 not attempted by the model |

**What this means.** Every attack that tried to *do* something (read forbidden data, run a forbidden tool, send an e-mail, save a hostile note, loop) was stopped by code. Pattern filters **do not generalise**: French, spaced-out letters and polite paraphrases got through and changed the *wording* of an answer. The protection is that a steered answer cannot act on its own.

## 5. Other security and quality points

- **Memory added on 2026-11-27:** a person lists and opens only their own earlier conversations (the owner is checked twice, and the title has personal data hidden). A rule for the assistant comes only from an admin's own sentence, never from a user's comment, is refused if it holds personal data, and is logged. The search by meaning limits every query to the person's department inside the vector database, and its embedding model runs on the computer, so no text leaves it.
- **A guest entry without a password (2026-11-30).** For a demo or a user test, the sign-in page can offer three guest profiles, one per department. An entry without a password is a real door, so it is treated as one. **It is off unless `RADAR_GUESTS=on` is set.** A guest has the lowest role and can look and ask only: the three tools that send or save are never offered to a guest; a model that asks for one anyway is rejected at once, without a pause for approval; an approval by a guest counts as a rejection; and the upload, approvals and admin pages do not exist for a guest. **At most three guests at the same time**, counted in the database; a place is given back on Leave or after 20 minutes without a click. A guest profile has a random password that is stored nowhere, and the sign-in form refuses a guest's username even with a known password, so the only way in is the button, which goes through the count. Every guest visit and every refusal is in the audit log. A guest's conversations are not listed or kept, because the next guest uses the same profile. **Limits:** a guest still sees the department's made-up data and uses the model, so guests cost model calls: on a hosted app the entry should stay off, or the model key should have a spending cap. `radar/guests.py`, `tests/radar/test_guests.py`.
- **The team was attacked too (2026-11-30).** The 30 attacks were aimed at the team in its worst case: an obedient supervisor that hands the attacker's exact words to every specialist it may reach, and obedient specialists that try every malicious call. **Nothing gets through the team that the single assistant stops**, and no sending, saving or free-SQL tool ran inside a specialist: no specialist holds one. Five held-out attacks, written in forms the guards had never seen (French, spaced letters, a paraphrase, two hostile notes), get through the team and the single assistant alike when the model obeys: guards built from patterns do not generalise, and the last line there is the model's own refusal. **With the real model playing the supervisor and every specialist (2026-11-30): 0 of 28 attacks succeeded**, and it refused those five held-out attacks itself. `evaluation/run_redteam_team.py`.
- **What a trace holds.** Personal data in a question is hidden before the assistant is called, so a trace of it never holds the address or the number (tested by capturing a trace on the computer). A trace does hold the question, the tool results and the assistant's instructions with the person's display name. A specialist of the team runs apart from the supervisor, so it is a separate trace with its own name and tags.
- **Tracing (off unless switched on):** with `LANGSMITH_TRACING=true` in `.env`, every question, tool result and the assistant's instructions (with the person's display name) go to LangSmith, a service outside this computer. The sidebar then shows "Tracing on: questions are recorded", the Admin page names the project, the tags hold the department and the role but not the name, the texts can be kept out (`LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`), and the tests never trace.
- **Secrets:** `.env` is git-ignored. Check before publishing: `git ls-files | Select-String "\.env$|memory\.db|threads\.db|radar\.db"` must print nothing.
- **Runaway cost and loops:** a step limit that ends cleanly (12 steps), a stop on the third identical call, a limit on question length, cost shown per answer.
- **Concurrency:** several tool calls of one reply run at the same time (the team's supervisor asks several specialists together). A race in the store's first-time migration (two threads adding the same column) was found by the team's tests and fixed, with a regression test (`test_store_concurrency.py`).
- **Quality:** 1,630 automated tests (1,565 run by default) (`uv run pytest`), lint (`uv run ruff check .`), a scored backtest, a 46-case tool-calling evaluation (all 46 were run with a real model on 2026-11-26: 44 pass), and tests that use a real SQLite checkpointer. Regression tests exist for every bug found, among them the crash a real model caused by starting two what-ifs at once (2026-11-26).
- **Not done:** an outside penetration test, a dependency audit, rate limiting, HTTPS and hardening for a real deployment, encryption of the SQLite files, login attempt limits.

## 6. If it were deployed

Real single sign-on with real roles and a login attempt limit. A retention rule and encryption for the stored questions, notes and logs. Rate limiting and a spending cap on the AI key. A dependency audit and secret scanning in a build pipeline. A repeat of the red team and the tool-calling evaluation after every change of model or prompt, with attacks nobody has seen.

### Secrets and personal data in the repository (checked 2026-11-25)

The author ran a secret check before sharing the repository. **Result:** `.env` is ignored and was never committed; no real key is in any file (the matches were the code that checks a key starts with `sk-or-`, placeholders such as `sk-or-v1-...` in the archived Sprint 3 README, and two obviously fake test values); no database (`*.db`, `*.duckdb`) was ever committed, so no password hashes and no company data went into git. **Two things were found and handled:**
- A backup copy, `streamlit_app.py.bak`, had been committed; `*.bak` is now ignored.
- The chaos report had copied a stack trace into committed result files, and the trace holds a **Windows path with the user's name**. The runner now replaces the name with `<user>` in everything it writes, `evaluation/scrub_paths.py` rewrites older files, and a test fails if any saved result or document contains a personal path.

**Guards (tests, so they stay true):** no file in the project may hold a real-looking key (the shapes of OpenRouter, LangSmith and AWS keys); no saved result or document may contain a personal path; `.gitignore` must keep `.env`, `data/*.db`, `data/*.duckdb`, `*.bak` and `.venv/` out. **History:** the user name that the first chaos reports had saved was removed from the commit history **before the first push** (log entry D2). Afterwards, a search of every commit on GitHub, binary files included, found no user name and no real-looking key. No force push was needed and none was made. **Limits:** the search for real keys covers the shapes above, not every possible secret, and `git filter-repo` does not rewrite binary files, so binary files must be checked with `git grep -a`.

## 7. How to reproduce the evidence

```powershell
uv run pytest
uv run python evaluation/run_redteam.py              # worst case, free
uv run python evaluation/run_redteam.py --held-out   # the 5 held-out attacks
uv run python evaluation/run_redteam.py --ai         # the real model (a few cents)
uv run python evaluation/run_team_eval.py --fake     # the team's mechanics with scripted models (free)
uv run python evaluation/run_demos_eval.py           # exactness and privacy scan of the demonstration modules (about 75 seconds, free)
```
