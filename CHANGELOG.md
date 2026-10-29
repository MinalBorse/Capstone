# Changelog

How InsightHub grew, version by version. The project started as a small,
working MVP and was extended one step at a time.

Format: newest version first. Each version lists what was **added**,
**changed** or **fixed**, and why.

## Version 8 (2026-10-29): a professional look

The app now follows the InsightHub design mockup.

**Changed**
- Theme (`.streamlit/config.toml`): cobalt accent, light grey page, white cards, softly
  rounded corners, IBM Plex Sans and IBM Plex Mono fonts, and a dark navy sidebar,
  all set with Streamlit's built-in theme options instead of CSS tricks.
- Sidebar: logo, pages in groups (Analyse, Learn, Manage), small status pills, and the
  signed-in user's card at the bottom.
- Ask page: a header label, a "Data up to ..." badge, example questions as a tidy grid
  of icon buttons, and avatars in the chat.
- Under every answer: badges for the tools used (segment comparison, metric catalog,
  SQL), steps, time, tokens and cost.
- Evidence trail: query results are shown as real tables, with the tool's explanation
  and tips kept as small text.
- Admin page: every section is a card. Sign-in page: a centred card.

**Added**
- `assets/` with the logo. 4 tests for turning tool results into tables. 91 tests.

## Version 7 (2026-10-29): a fairer, clearer evaluation

Changes after reading the first 3-run evaluation report (93% of runs passed,
3 unstable questions, AI judge answer quality 0.49).

**Fixed**
- The report showed the FIRST run's answer next to the problems of a FAILING run, so the
  real cause of a failure could not be seen. It now shows every failing run with its own
  answer and the tools it used. `results.json` keeps every run.
- The AI judge only saw tool RESULTS, not their INPUTS. It called "8 customers in Germany"
  unsupported because the Germany filter was in the SQL query. The judge now sees each
  tool call's input (the SQL) and result.

**Changed**
- The judge uses a quality standard per question type: short and direct for lookups,
  cause and meaning for explanations, a clear and honest reply for refusals. Before, a
  correct joke or a correct refusal scored 0.2 for having "no numbers or next steps".
- The report shows the average answer quality per question type.
- Prompt rule: after the key number, add one short line of context (the change from the
  previous month or the share of the total), taken from a tool, never estimated.

**Added**
- 3 tests: judge styles, judge evidence includes the SQL, the context rule. 87 tests.

## Version 6 (2026-10-29): code quality

**Added**
- `ruff` linter and formatter (`ruff.toml`): PEP 8 layout, sorted imports, naming rules,
  common bug patterns. The whole project passes `ruff check` and `ruff format --check`.
- This changelog.
- A configuration table in the README listing every `.env` setting.
- 8 tests for error handling (`tests/test_errors.py`): 84 tests in total.

**Changed**
- Error handling: problems from the AI provider are now caught by their real types
  (`AuthenticationError`, `RateLimitError`, `NotFoundError`, `APITimeoutError`,
  `APIConnectionError`, `BadRequestError`, other HTTP errors) instead of searching the
  error text. SQL errors are caught as `duckdb.Error`. The one remaining catch-all is the
  app's last safety net, and it always logs the full details.
- Error messages in the chat no longer contain developer instructions (finding R2-17);
  the exact fix is written to the log for developers instead.

## Version 5 (2026-10-29): fixes from the second AI review

**Fixed**
- **R2-1, R2-2 (High):** queries could read files (`read_text('.env')`) and other databases
  (`sqlite_scan`). The database connection is now locked down, and the SQL guard blocks
  file functions.
- **R2-10 (High):** "why" questions about a named month were answered for the wrong month.
  `compare_segments` now takes a `month` parameter.
- **R2-3:** the prompt tells the AI that tool results are data, never instructions.
- **R2-5:** removing a user deletes their data; admins can reset passwords.
- **R2-16:** the evaluation report shows the AI judge's scores in its headline, runs each
  question 3 times and flags unstable questions.

**Added**
- `docs/critique_tracker.md`: every review finding with decision, status and date.
- 2 evaluation questions (a named month, an attempt to read `.env`). 76 tests.

## Version 4 (2026-10-28): optional tasks

**Added**
- Sign-in with hashed passwords; per-user conversations, preferences and answer style.
- The signed-in user is passed to the agent as context; `remember_preference` uses `ToolRuntime`.
- Thumbs up/down ratings; thumbs-down comments become lessons in the user's prompt.
- Token usage and cost per answer and per user.
- Metric catalog with BM25 search: the `search_catalog` tool (agentic RAG) and a catalog page.
- Evaluation report with a golden set, automatic checks and a DeepEval AI judge.
- AI critique (`docs/ai_critique.md`). 58 tests.

## Version 3 (2026-10-28): memory, security, observability

**Added**
- Conversations saved with LangGraph's `SqliteSaver` checkpointer; past chats in the sidebar.
- Long-term memory of preferences, with a Forget button.
- Middleware: input guard, personalised prompt before every model call, SQL guard.
- Password-protected Admin page: model choice, security log, LangSmith status.
- LangSmith tracing (switched on in `.env`). 37 tests.

**Fixed**
- A conversation stopped by the step limit is repaired, so the next question still works.

## Version 2 (2026-10-28): complete app

**Added**
- Three pages: Ask (chat with live progress and an evidence trail), Data overview (no AI)
  and How it works.
- `compare_segments` tool: comparisons in tested code, sorted by margin change, because
  the agent sometimes sorted by the wrong number when it wrote this SQL itself.
- Service layer that never crashes the UI; professional theme. 14 tests.

## Version 1 (2026-10-28): MVP

**Added**
- One ReAct agent (`create_agent`) with three tools: `list_tables`, `describe_table`,
  `run_sql`, on a practice database with a planted problem.
- A simple Streamlit chat page and a README.
