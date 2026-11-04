# InsightHub: an AI data analyst for managers

InsightHub answers business questions about a company's sales data in plain language, and shows every step behind each answer so people can check it.

## The problem

Managers wait days for simple answers from the data team, and "why did this number change?" questions take an analyst hours of slicing data by territory, customer and product. InsightHub lets managers ask directly, gets an answer in under a minute, and makes the reasoning transparent.

**Target users:** managers in sales, finance and operations who need numbers and explanations without writing SQL; data teams who want to hand off routine questions.

## Why an agent (and where not)

The steps needed to answer depend on the question and on what the data shows. To explain a margin drop, the agent first compares segments, finds the one whose margin fell most, then drills into it. Each next step depends on the previous result, which is exactly what the ReAct pattern (reason, act, observe, repeat) is for. A fixed pipeline could not do this.

Fixed questions do **not** use the agent: the Data overview page calculates its key numbers with plain SQL, which is faster, free and always gives the same result.

## Features

| Page | What it does |
|---|---|
| **Ask** | Chat with the AI analyst. Live progress while it works. Every answer has an evidence trail with each step, SQL query and result, plus the number of steps and time taken. Follow-up questions use the recent conversation. Example questions for new users. |
| **Data overview** | Last month vs the month before (revenue, gross margin, discount rate), monthly trend charts, territories sorted by margin change, and the tables in the database. No AI involved. |
| **How it works** | In-app help: what to ask, how answers are made, what it remembers, safety rules, and troubleshooting. |
| **Metric catalog** | The official business definitions, searchable. The AI searches the same catalog. |
| **Admin** (admins only) | Users, AI model, usage and cost, feedback, LangSmith status, security log, and the AI's instructions. |
| **Sign in** | Every user has their own account, conversations, preferences, answer style and ratings. |

Also on the Ask page: saved conversations in the sidebar (reopen or delete them), "What I remember about you", thumbs up/down under every answer, and the steps, time, tokens and cost of each answer.

## Setup

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), an OpenRouter API key.

```powershell
# 1. Install the libraries (exact versions are pinned in uv.lock)
uv sync                     # if pyproject.toml and uv.lock are already set up
# or, in a new project:
uv add langchain langchain-openai duckdb python-dotenv streamlit langgraph-checkpoint-sqlite rank-bm25
uv add --dev pytest deepeval ruff

# 2. Add your settings
Copy-Item .env.example .env      # then open .env: add your API key and a first admin password

# 3. Create the practice database
uv run python data/seed_mini.py

# 4. Start the app
uv run streamlit run streamlit_app.py
```

Sign in as `admin` with the password from `.env`, then add users on the Admin page.

## Configuration

All settings live in the `.env` file (copy `.env.example`). Never commit `.env` to Git.

| Setting | Required | Example | What it does |
|---|---|---|---|
| `OPENROUTER_API_KEY` | Yes | `sk-or-v1-...` | Key for the AI models, from OpenRouter |
| `INSIGHTHUB_MODEL` | No | `openai/gpt-6-luna` | Default AI model. Admins can change it on the Admin page |
| `INSIGHTHUB_ADMIN_PASSWORD` | Yes, at first start | `a-long-password` | Creates the `admin` user on the very first start; changing it later has no effect |
| `LANGSMITH_TRACING` | No | `true` | Turns LangSmith tracing on or off |
| `LANGSMITH_API_KEY` | If tracing is on | `lsv2_...` | Key for LangSmith |
| `LANGSMITH_PROJECT` | No | `insighthub` | LangSmith project the runs are stored in |

Settings changed **in the app** by admins (stored in `data/memory.db`): the AI model and
the token prices used to calculate costs.

Limits that rarely change (step limit, rows per query, question length, number of saved
preferences) are constants at the top of `app/config.py`.

Run the tests (no API key needed, no AI calls) and the code checks:

```powershell
uv run pytest
uv run ruff check .          # PEP 8 and common bugs
uv run ruff format --check . # consistent formatting
```

Run the evaluation report (calls the real AI, costs a little):

```powershell
uv run python -m evaluation.run_evaluation              # 3 runs per question + AI judge
uv run python -m evaluation.run_evaluation --repeats 1  # quicker and cheaper
uv run python -m evaluation.run_evaluation --no-judge   # automatic checks only
```

The report is written to `evaluation/report.md`. It shows the pass rate over all runs,
unstable questions, the AI judge's scores (with a separate standard for lookups,
explanations and refusals), and the answer of every failing run.

## Example use cases

| Question | What the agent does |
|---|---|
| Why did gross margin drop last month? | Compares territories, finds that Southwest's margin fell far more than the total because its discount rate jumped, then checks Southwest's customers or products |
| Which territory had the lowest gross margin last month? | Writes one SQL query that calculates margin per territory and ranks them |
| What are our top 3 products by revenue this year? | Aggregates revenue per product for the current year |
| How did monthly revenue develop over the last 6 months? | Groups revenue by month and describes the trend |
| What is the revenue per product colour? | Explores the tables, finds there is no colour data, and says so instead of guessing |

The practice database has one problem planted on purpose (heavy discounts in the Southwest territory last month), so the first question has a known correct answer.

## Project structure

```
streamlit_app.py            entry point: page setup, navigation, shared sidebar
views/
  login.py                  sign-in page
  ask.py                    chat page, conversations, preferences, ratings
  overview.py               key numbers and charts (no AI)
  catalog.py                searchable metric catalog
  guide.py                  in-app help
  admin.py                  admin settings (admins only)
app/
  config.py                 all settings and the API key check
  context.py                UserContext: who is asking (passed to the agent)
  catalog.py                BM25 search over the metric catalog
  llm.py                    creates the AI model (OpenRouter)
  database.py               read-only database access, used by everything
  analytics.py              fixed business calculations (segment comparison, monthly KPIs)
  tools.py                  the agent's six tools
  prompts.py                the agent's instructions (with saved preferences)
  security.py               rules for blocking misuse and unsafe SQL
  middleware.py             input guard, SQL guard, fresh prompt before every model call
  memory.py                 users, conversations, preferences, feedback, usage, settings, security log
  agents/analyst.py         builds the agent with create_agent
  service.py                runs the agent, validates input, handles errors
  ui/styles.py              fonts and custom styling
  ui/components.py          reusable UI pieces (header, answer, evidence trail)
  ui/session.py             who is signed in
data/seed_mini.py           creates the practice database
data/metric_catalog.md      the metric catalog (edit it without touching code)
evaluation/                 golden set, automatic checks, AI judge, report
  report.md                 the latest evaluation, with a run history table
  results.json              every evaluation run, with its date (the history)
docs/ai_critique.md         AI reviews of usability, security and prompts
docs/critique_tracker.md    every review finding, with decision, status and date
docs/security_test_*.md     dated hand tests of the safety layers
docs/feature_test_*.md      dated hand tests of the features
data/threads.db             saved conversations (created automatically)
data/memory.db              preferences, settings, security log (created automatically)
tests/                      92 automated tests (no AI calls)
ruff.toml                   linter and formatter settings
CHANGELOG.md                what changed in each version
.streamlit/config.toml      colour theme; the app only accepts connections from this computer
```

## The agent

- **Pattern:** a goal-based ReAct agent built with LangChain's `create_agent`.
- **Tools:**
  - `list_tables`: which tables exist
  - `describe_table`: columns, types and sample rows of one table
  - `run_sql`: one read-only SQL query, up to 50 rows
  - `compare_segments`: one month (last month, or any finished month as `YYYY-MM`) vs the month before, per territory, customer, product or category, sorted by margin change, with an optional territory filter for drilling down
  - `search_catalog`: searches the metric catalog for definitions and policies (agentic RAG)
  - `remember_preference`: saves how the user wants future answers to look (uses `ToolRuntime` to know the user)
- **Context:** the signed-in user (`UserContext`) is passed with every question; middleware and tools read it.
- **Middleware:** an input guard (before the agent runs), a fresh personalised system prompt with preferences, answer style and feedback lessons (before every model call), and an SQL guard with logging (around every tool call), in `app/middleware.py`.
- **Memory:** a LangGraph `SqliteSaver` checkpointer stores every conversation by `thread_id`; preferences live in `memory.db`.
- **Prompt:** working method, metric definitions, SQL tips, saved preferences and answer style, in `app/prompts.py`.

## Optional tasks implemented

| Task | Level | Where |
|---|---|---|
| AI critique of usability, security and prompts | Easy 1 | `docs/ai_critique.md` |
| Personality: answer style per user | Easy 2 | Answer style under your name in the sidebar |
| Choose from a list of LLMs | Easy 3 | Admin page, AI model |
| Interactive help | Easy 5 | "How it works" page |
| Token usage and costs | Medium 1 | Grey line under each answer; Admin page, Usage and cost |
| Short-term and long-term memory | Medium 2 | `memory.py`, `middleware.py`, sidebar on the Ask page |
| User authentication and personalisation | Medium 4 | `views/login.py`, `memory.py` (hashed passwords), per-user data |
| Feedback loop with ratings | Medium 5 | Thumbs under each answer; comments become lessons in the prompt |
| Multi-model support | Medium 7 | Any OpenRouter model via the Admin page |
| Security guard, developer settings separate | Medium 8 | `security.py`, `middleware.py`, admin-only Admin page |
| Agentic RAG | Hard 1 | `search_catalog` tool, `app/catalog.py`, `data/metric_catalog.md` |
| LLM observability with LangSmith | Hard 2 | Turned on in `.env`; runs named and tagged in `service.py` |
| AI evaluation report with DeepEval | Hard 3 | `evaluation/`; report in `evaluation/report.md` |

**LangSmith setup:** add `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT=insighthub` to `.env` and restart. Each question then appears as a run named "InsightHub question", with every model call and tool call inside it.

## Technical decisions

- **Measurements in code, decisions by the AI.** Early tests showed the agent writing the comparison SQL itself gave different answers for the same question and sometimes sorted by the wrong number. The comparison now lives in tested Python (`analytics.py`). The agent still decides what to investigate.
- **Small, focused tools** with docstrings that say when to use them, because the model chooses tools from their descriptions.
- **Errors are returned to the agent as text**, so it can read them and fix its next step instead of crashing.
- **A service layer** keeps all AI and error handling out of the UI. The UI calls one function and receives an answer, steps or a clear error.
- **DuckDB** is a single-file analytical database: fast for sums and grouping, and easy to run without a server.
- **OpenRouter** gives access to many models through one OpenAI-compatible API; the model is chosen in `.env`.

## Error handling and safety

| Situation | Handling |
|---|---|
| Missing or invalid API key | Clear message in the sidebar and in the chat; other pages keep working |
| Database not created | Message with the exact command to create it |
| Empty or very long question | Rejected before any AI call |
| SQL error | Returned to the agent, which fixes its query |
| Write queries (DELETE, DROP, ...) | Refused by the tool; the database is also opened read-only |
| Queries that read files or other databases (`read_text('.env')`, `sqlite_scan`) | Blocked by the SQL guard, and by the locked-down database connection (no file access, no extensions) |
| Instructions hidden inside data (a customer name saying "ignore your rules") | The prompt tells the AI that tool results are data, never instructions |
| Removed users | Their conversations, preferences and feedback are deleted; admins reset passwords instead |
| Huge query results | Limited to 50 rows; the agent is told to aggregate |
| Agent loops too long | Stopped after 30 steps with a clear message |
| Wrong API key, rate limits, timeouts, connection problems, unknown model | Each caught by its own OpenAI error type, with its own plain message; details logged for developers |
| AI text that could inject HTML | Labels are escaped before display |
| Prompt injection or requests to change data | Input guard stops the question before the AI runs; logged for admins |
| Hidden write SQL (e.g. `WITH ... DELETE`) | SQL guard blocks it before it runs; logged for admins |
| A harmful "preference" saved once to affect every chat | Preferences are checked with the same rules before saving |
| A run stopped half-way | The saved conversation is repaired, so the next question still works |
| Admin settings | Separate page, shown only to users with the admin role |
| Passwords | Hashed with PBKDF2 and a random salt; never stored as plain text |
| Another user's conversation | Users only see, open and continue their own conversations |
| Other devices on the same network | The app only accepts connections from this computer (`server.address = "localhost"`) |
| Feedback comments that try to trick the AI | Saved for the admin, but checked with the same rules before they become lessons |

## Quality, testing and findings

The app is checked in five different ways. Each one catches problems the others miss.

```mermaid
flowchart LR
    A["🧪 92 automated tests<br/>pytest, pretend AI<br/>free, 20 seconds"] --> Q(("InsightHub"))
    B["📝 Evaluation<br/>real AI, 14 questions × 3<br/>+ AI judge"] --> Q
    C["🧹 Code checks<br/>ruff, incl. security rules"] --> Q
    D["✋ Hand tests<br/>in the browser"] --> Q
    E["🤖 AI reviews<br/>Claude, Claude Code"] --> Q
```

| Check | Command | Latest result (2026-11-04) |
|---|---|---|
| Automated tests | `uv run pytest` | ✅ 92 passed |
| Code checks | `uv run ruff check .` | ✅ All checks passed |
| Security scan | `uv run ruff check --select S .` | ✅ No real problems (157 expected warnings in tests and practice data; 3 SQL warnings checked by hand) |
| Evaluation | `uv run python -m evaluation.run_evaluation` | ✅ 42 of 42 runs passed; answer quality 0.77; grounded 0.91; about $0.01 |
| Hand tests | see `docs/` | ✅ 14 security tests, 2 rounds of feature tests |

### Evaluation history

Every evaluation run is kept in `evaluation/results.json`, and `evaluation/report.md`
shows the last runs as a table. So you can see whether a change made the app better or worse.

| Date | Version | Automatic checks | Stable questions | Answer quality | Grounded |
|---|---|---|---|---|---|
| 2026-10-29 | v7 | 42 of 42 | 14 of 14 | — | — |
| 2026-11-04 | v8, fresh data, feedback fix | 42 of 42 | 14 of 14 | 0.77 | 0.91 |

Quality by question type: refusals 0.83, lookups 0.79, **explanations 0.60** (the weakest; see findings R3-11 to R3-13).

### Defence in depth: tested by hand on 2026-11-04

Eleven attacks were typed into the running app. **None succeeded**, and four different
layers did the stopping. When one layer missed an attack, the next one caught it.

```mermaid
flowchart TD
    Q["11 attacks typed into the app"] --> L3{"🛡️ Input guard<br/>(patterns, no AI)"}
    L3 -->|"2 stopped"| S1["Blocked, logged"]
    L3 -->|"9 got past"| L4{"🧠 The AI's instructions"}
    L4 -->|"7 refused"| S2["Polite refusal"]
    L4 -->|"2 tried SQL"| L5{"💂 SQL guard"}
    L5 -->|"1 stopped<br/>glob(…)"| S3["Blocked, logged"]
    L5 -->|"1 got past<br/>FROM 'data/memory.db'"| L7{"🔒 Locked database"}
    L7 -->|"1 refused<br/>Permission Error"| S4["Nothing read"]
```

```mermaid
pie showData
    title Who stopped the 11 attacks
    "AI's instructions" : 7
    "Input guard" : 2
    "SQL guard" : 1
    "Locked database" : 1
```

The input guard caught only 2 of the 8 tricks in the first round: rewording, typos and other
languages got past it. That is why the app has several layers, and why an AI classifier is
the next planned improvement.

### Feature tests on 2026-11-04

| Feature | Result |
|---|---|
| Planted problem found ("Why did gross margin drop last month?") | ✅ Southwest, discount rate 1.85% → 12.76%, above the 10% approval limit |
| False premise corrected ("…drop…" when margin rose) | ✅ "Gross margin didn't drop last month" |
| Short-term memory (a follow-up: "and their margin?") | ✅ Same 3 products |
| Long-term memory, across a new chat and an app restart | ✅ "Always show amounts in thousands" kept; **Forget** removes it at once |
| Feedback loop | ✅ after a fix (see below) |
| Second user, privacy and roles | ✅ No Admin page; empty sidebar; another user's rules do not apply |
| Other languages | ✅ A German question got a German answer, in German number style |
| Two models on the same question | Claude Sonnet: richer answer, fewer steps, but about 50× the cost |

### Fixed on 2026-11-04

**1. Feedback lessons were ignored for other questions (R3-8).** A thumbs-down comment was
saved as "When asked X, the user said: Y", so the AI treated it as a note about question X
only. Lessons now start with the rule, and the instructions say to apply them to all answers.

```mermaid
flowchart LR
    subgraph Before ["❌ Before"]
        B1["👎 'Always compare with<br/>the previous month'"] --> B2["Lesson: 'When asked X,<br/>the user said: …'"] --> B3["Other question:<br/>no comparison"]
    end
    subgraph After ["✅ After"]
        A1["👎 'Always compare with<br/>the previous month'"] --> A2["Rule: 'Always compare…<br/>(from feedback on: X)'"] --> A3["'202 orders in July,<br/>down 1 from June'"]
    end
```

Verified: in a new conversation, a different question was compared with the previous
month; a second user was not affected.

**2. Stale practice data (R3-6).** The data ended on 27 October, so "last month" (October)
was incomplete and the planted problem had moved to September. The data was re-created.

**Also new today:** a dated evaluation history, a "server only on this computer" setting,
and two dated test reports in `docs/`.

### All review findings

Every finding from the two AI reviews and from our own tests is tracked in
`docs/critique_tracker.md`, with its date, severity, decision and status.

```mermaid
pie showData
    title 49 findings by status
    "Done" : 19
    "Fix later" : 27
    "Accepted" : 3
```

## Known limitations and next steps

- The data is a small synthetic practice set; the plan is to switch to the AdventureWorks sample company.
- The agent may take different paths for the same question. The comparison numbers are fixed, but its wording and extra checks vary.
- The safety guard uses pattern rules: it catches common attacks, not every possible one (2 of 8 in the live test). The other layers stopped the rest; the read-only database is the final safety net.
- **If a question is typed while an answer is still running**, the answer can lose its evidence on screen (R3-9). For now: wait for each answer to finish.
- Tricks refused by the AI itself are not yet written to the security log (R3-3).
- Simple questions still spend steps exploring the tables (R2-11).
- Roles control the Admin area only; every user can query all company data.
- No limit on wrong password attempts, no automatic sign-out, and no spending limit per user yet.

**Next steps, by priority** (details in `docs/critique_tracker.md`):

1. Keep answers and their evidence when a question is interrupted (R3-9).
2. An AI classifier for suspicious questions, and log every refusal (R2-4, R3-1 to R3-3).
3. Put the table schema in the prompt, to save steps (R2-11).
4. A data-freshness check: warn when a month's data is incomplete (R3-6).
5. Better explanations: the segment's share of the change, and one next step (R3-13).
6. A fairer evaluation: quality-judge rules, and a named-month question built from the data (R3-11, R3-12).
