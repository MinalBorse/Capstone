# AI ERP Manager: a risk radar for an e-bike component maker

> **Showcase:** [add your showcase.turingcollege.com link here]
> **All data in this project is made up.** Nothing here is connected to SAP, Google or any live system.
> **One name.** The app is called **AI ERP Manager** on every screen. In the code its folder is `radar/`, and older notes call its monitoring part "the radar" or "Risk Radar"; "InsightHub" was the name of the Sprint 3 project it grew from.
> **Built on** the Sprint 3 project (a separate repository, then called InsightHub). The sales assistant of that project is not part of this app.

## In one paragraph

In a factory, supply problems are usually noticed too late: a vendor slows down or a stock level is set wrong, and the warning signs sit in the data for weeks, spread across purchasing, logistics and production. AI ERP Manager **watches the factory data every day, raises an alert when something looks wrong, finds the likely cause, and drafts the next step, but a person approves everything before it is sent or saved.** The detection and the cause finding are plain code, so they are repeatable and testable; an AI assistant answers questions in plain words and shows every step behind its answer. It is a capstone for the Turing College AI Engineering course, closest to **Case 2 (an AI agent for task automation)** with parts of **Case 5 (an agent harness)**.

**Contents:** [How it works](#how-it-works) · [What you can do](#what-you-can-do) · [Quick start](#quick-start-windows-powershell-in-the-project-folder) · [Capstone criteria](#the-capstone-criteria-where-each-one-is-met) · [The six review topics](#the-six-review-topics) · [Results](#the-results-in-short) · [Presentation](#the-presentation-in-six-points) · [Not done](#what-is-not-done) · [Read more](#read-more)

## How it works

```mermaid
flowchart LR
    D[("Factory data<br/>made up, DuckDB")] --> R["Daily rules<br/>plain code"]
    R --> A["Alerts"]
    A --> C["Cause finder<br/>LangGraph, no AI"]
    C --> P["Pages and desks<br/>Streamlit"]
    D --> T["Tools<br/>the same functions the pages use"]
    T --> G["AI assistant<br/>LangChain agent"]
    G --> P
    P --> H{"A person decides"}
    H -->|approve| S["E-mail or note, logged"]
    H -->|reject| N["Nothing is sent, logged"]
```

- **Plain code finds the problems.** Five daily rules (late deliveries, price jumps, scrap spikes, stock below the safe level, missing lead times), plus rules for carriers and customers and, on invented demonstration data, for machines and safety: [`radar/detectors.py`](radar/detectors.py).
- **A fixed pipeline finds the likely cause** of an alert with no AI cost: [`radar/investigation_graph.py`](radar/investigation_graph.py).
- **An AI assistant answers questions** and shows its steps: [`radar/agent.py`](radar/agent.py), [`radar/tools.py`](radar/tools.py). An optional **team** (a supervisor and five read-only specialists) can answer the same questions: [`radar/team.py`](radar/team.py).
- **Every e-mail, vendor note and file upload waits for a person**, and everything is written to an audit log: [`radar/middleware.py`](radar/middleware.py), [`radar/store.py`](radar/store.py).

## What you can do

| Page | Use it to | Uses AI? |
|---|---|---|
| Alerts | See what needs attention and open one alert to see why | No |
| Ask the radar | Ask a question in plain words, see the steps, rate the answer; or switch on the team of read-only specialists | Yes |
| Delivery performance | How often orders arrive on time and in full, and why it changed | No |
| Purchasing desk | Overdue purchase orders, which vendors need attention first, who depends on a vendor, and a drafted chase e-mail | No |
| Planning desk | Which stocks will run low, safety-stock advice, a vendor's delay and its cost at cost, customer notices (drafts), carriers and customer backlog | No |
| Production desk | Bad batches, orders short of material and, on **invented demonstration data**, machine downtime and safety | No |
| Daily briefing | Where each department should look first today | No |
| Upload a file | Add a purchase-order export: the AI proposes the column mapping, you approve | Yes |
| Approvals and audit | Approve or reject what the AI wants to do, and see who did what | No |
| Admin | People and roles, AI model and cost, data and privacy, safety log, radar checks | No |
| How it works | What each page is for and what the words mean | No |

Only two of the eleven pages use a language model. The rest is plain code, and the AI's tools call the same functions the pages use,
so a number is the same everywhere. Which pages a person sees depends on their department and role.

## Quick start (Windows PowerShell, in the project folder)

```powershell
uv sync                                         # install the libraries
uv run python datasets/ebike/generate.py        # create the practice factory data (a few seconds)
uv run pytest                                   # all tests, no AI cost (a scripted fake AI is used)
uv run streamlit run streamlit_app.py           # open the app, sign in, and you land on the Alerts page
```

Put your `OPENROUTER_API_KEY` in `.env` for the AI pages. The first admin gives each person a department and a role on the Admin page.
The full list of commands (the backtest and every evaluation) is in [docs/README_full.md](docs/README_full.md#5-quick-start-windows-powershell-in-the-project-folder).

## The capstone criteria: where each one is met

| What the reviewer checks | Weight | How this project meets it | Where to look |
|---|---|---|---|
| Completeness and functionality | 20% | Eleven working pages for three departments: alerts with their cause, desks, a daily briefing with next steps, an assistant, a team, approvals and an audit log | [What you can do](#what-you-can-do), [`views/`](views), [`radar/`](radar) |
| User interface and interaction | 13% | One design on every page, a slim banner, verdict cards with a level and a next step on the briefing and the desks, the cause of an alert in plain words with a confidence bar, urgency in words on customer orders, answer steps in plain words; checked in a real browser by scripted journeys and bots | [docs/DESIGN.md](docs/DESIGN.md), [`app/ui/styles.py`](app/ui/styles.py), [`tests/browser/`](tests/browser) |
| Clear explanation of purpose, implementation and impact | 7% | [In one paragraph](#in-one-paragraph), then this page; the full account is separate | [docs/README_full.md](docs/README_full.md) |
| Frameworks and tools | 13% | **LangChain** (the agent, its tools, the checks around it), **LangGraph** (the cause finder, saved conversation state, the pause for approval), **OpenRouter** (the models), **ChromaDB** (embeddings: a search by meaning over past alerts), **Streamlit**, **DuckDB**, **DeepEval**, **LangSmith**, **Playwright** | [`radar/agent.py`](radar/agent.py), [`radar/investigation_graph.py`](radar/investigation_graph.py), [`radar/team.py`](radar/team.py), [`radar/case_memory.py`](radar/case_memory.py), [`app/llm.py`](app/llm.py) |
| Best practices | 13% | Detection is plain code; the AI's tools call the same functions the pages use, so a number is the same everywhere; every setting in one place; pass marks written before a run; a person approves every action | [`radar/config.py`](radar/config.py), [`radar/tools.py`](radar/tools.py), [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py) |
| Evals | 13% | Six evaluations with saved results; a failed mark stays on record; the results changed the app and, twice, my own test setup | [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md), [docs/RESULTS.md](docs/RESULTS.md), [`evaluation/results/`](evaluation/results) |
| Security, privacy and quality | 13% | Department and role decide which tools and tables a person reaches; personal data is hidden before the model sees it; attacks were run against it; written security and ethics assessments | [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md), [docs/ETHICS_ASSESSMENT.md](docs/ETHICS_ASSESSMENT.md), [`radar/departments.py`](radar/departments.py), [`radar/privacy.py`](radar/privacy.py) |
| Showcase submission (optional) | 7% | **Not uploaded yet.** The link goes on the third line of this page, before the review is booked | [showcase.turingcollege.com](https://showcase.turingcollege.com/) |

## The six review topics

### 1. AI evaluations (required) · done

```mermaid
flowchart LR
    M1["Write the pass marks"] --> M2["Run with a real model"] --> M3["Read the failures"] --> M4{"Whose fault?"}
    M4 -->|the app| F1["Fix the app, add a test"]
    M4 -->|my test setup| F2["Amend the runner, in writing"]
    F1 --> M5["Record it: a failed mark stays"]
    F2 --> M5
```

**Representative tasks:** the questions come from what each department really asks, with the right tool and the right person written down for each. **Success criteria:** pass marks are written in [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py) and [`evaluation/experiment_targets.py`](evaluation/experiment_targets.py) *before* the first run. **No silent loss of quality:** 1,805 tests run on every change with a scripted model, free. **Used to improve:** the evaluations found a crash, a wrong "unknown number" warning on dates, and a statement only visible on hover; they also found five flaws in my own test setups. The whole story is in [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md).

### 2. Agentic workflows · done

```mermaid
flowchart TD
    Q["A question"] --> PR["Personal data hidden"]
    PR --> M["Model call"]
    M -->|needs data| TL["A tool its department may use"]
    TL --> M
    M -->|wants to send an e-mail| W["The run pauses, its state is saved"]
    W --> HU{"A person decides"}
    HU -->|approve| S["Sent once, logged"]
    HU -->|reject| X["Dropped, logged"]
    M -->|has the answer| NC["Every number checked against the data"]
    NC --> AN["The answer, with its steps"]
```

**Tools:** each department has its own set ([`radar/departments.py`](radar/departments.py)). **Saved state:** a conversation is kept by its thread, so a paused run continues after the person decides ([`app/memory.py`](app/memory.py), [`radar/service.py`](radar/service.py)). **Limits:** at most 12 steps and a guard against repeating the same call ([`radar/config.py`](radar/config.py), [`radar/middleware.py`](radar/middleware.py)). **Human oversight:** the approvals page ([`views/radar_approvals.py`](views/radar_approvals.py)).

```mermaid
flowchart TD
    U["You ask"] --> ONE["Single assistant<br/>reads, drafts, asks for approval"]
    U --> SUP["Supervisor<br/>holds no data tool"]
    SUP --> A1["Alert desk"]
    SUP --> A2["Purchasing"]
    SUP --> A3["Planning"]
    SUP --> A4["Plant"]
    SUP --> A5["Delivery"]
```

Seven agents: one assistant that works alone, and a team of a supervisor with five specialists that can only read ([`radar/team.py`](radar/team.py)).

**Memory.** *Short term:* the conversation itself, saved by a LangGraph checkpointer, which is also what lets a run pause for approval; a person can open their own earlier conversations again ([`views/radar_ask.py`](views/radar_ask.py)). *Long term:* vendor notes a person approved; **rules an admin approved after a "Not helpful" rating**, added to the assistant's instructions (never a user's comment), with the rated question kept as a test ([`radar/store.py`](radar/store.py), [`evaluation/run_feedback_cases.py`](evaluation/run_feedback_cases.py)); and **past alerts that can be searched by meaning** with embeddings in ChromaDB, limited to the person's department inside the database query ([`radar/case_memory.py`](radar/case_memory.py)).

### 3. AI safeguards · done

```mermaid
flowchart LR
    I["Input<br/>personal data hidden,<br/>misuse blocked"] --> AC["Access<br/>department and role decide<br/>the tools and tables"]
    AC --> ACT["Action<br/>a person approves every<br/>e-mail, note and upload"]
    ACT --> O["Output<br/>every number checked<br/>against the data"]
    O --> L["Record<br/>audit log"]
```

**Input:** e-mail addresses, phone numbers and valid IBANs are hidden before the model sees a question ([`radar/privacy.py`](radar/privacy.py)). **Access and tool permissions:** [`radar/departments.py`](radar/departments.py). **Output:** a number that is not in the retrieved data gets a warning ([`radar/middleware.py`](radar/middleware.py)). **Prompt injection:** 25 attacks plus 5 held back, also against a deliberately obedient model ([`evaluation/run_redteam.py`](evaluation/run_redteam.py), [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md)). **The same 30 attacks were also aimed at the team** in its worst case, an obedient supervisor and obedient specialists ([`evaluation/run_redteam_team.py`](evaluation/run_redteam_team.py)): nothing gets through the team that the single assistant stops, and no sending or saving tool ran inside a specialist. Five held-out attacks, written in forms the guards had never seen, get through both when the model obeys. **With the real model playing every role, 0 of 28 attacks succeeded:** it refused those five itself.

### 4. LLM observability · built, traces not yet seen by the author

```mermaid
flowchart LR
    Q["One question"] --> T1["Answer trace on the page<br/>steps, seconds, tokens, cost"]
    Q --> T2["Audit log<br/>approvals, blocks, hand-offs"]
    Q --> T3["LangSmith trace<br/>off unless switched on"]
```

Under every answer the page shows the steps in plain words, the seconds, the tokens and the cost ([`views/radar_ask.py`](views/radar_ask.py), [`app/costs.py`](app/costs.py)). With three lines in `.env` every question becomes one named trace in LangSmith, tagged by department and role and never by the person's name ([`.env.example`](.env.example), [`radar/service.py`](radar/service.py)); the sidebar says when questions are recorded. Personal data in a question is hidden before the assistant is called, so a trace never holds it (tested). A specialist of the team runs apart from the supervisor, so it is its own named trace. Details: [docs/README_full.md, section 12ah](docs/README_full.md).

### 5. Deployment · not deployed

```mermaid
flowchart LR
    E[".env<br/>key and settings,<br/>never in git"] --> APP["Streamlit app<br/>on one computer"]
    APP --> DB[("Local files<br/>DuckDB, SQLite")]
    APP -->|model calls| OR["OpenRouter"]
    APP -.->|optional| LM["A model on this computer"]
    APP -.->|optional| LS["LangSmith"]
```

The full account is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). **Where it runs:** on one computer, started with the commands in [Quick start](#quick-start-windows-powershell-in-the-project-folder). **It is not hosted anywhere.** **Configuration and secrets:** a `.env` file that git ignores, with [`.env.example`](.env.example) as the template ([`app/config.py`](app/config.py)). **Updates:** pull the repository, `uv sync`, run the tests, restart. **Failures:** the sidebar says when the data or the AI service is missing, a model is checked before an evaluation spends money, and an e-mail cannot be sent twice. What a real deployment would still need is in [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) (section "If it were deployed"); the model can also run on the same computer so no data leaves it ([docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md)).

### 6. Agentic coding techniques · written up in AGENTS.md

This project was built with an AI coding assistant in a chat, not by an agent with access to the repository. The rules that guided it are the ones a reviewer can check in the history: **plan first** (pass marks before code); **explore before changing** (read the file, never trust memory); **changes applied all or nothing**, with every anchor checked; **verify generated code** (lint, the whole test suite, and a look at the real page in a browser before delivery); **review** (the author applied every package, ran the tests on her own machine and looked at the app before committing). These rules are written down for a coding agent, with the commands and the tests that enforce them, in [AGENTS.md](AGENTS.md).

## The results in short

Pass marks were written before each run. Everything is on made-up data that I generated, so it shows the method works, not that it works on a real factory. Every row, with its limits, is in [docs/RESULTS.md](docs/RESULTS.md).

| What was measured | Result | Note |
|---|---|---|
| Tool selection, 46 cases, real model | 44 of 46 | Found a real crash; fixed |
| Team of specialists, 24 questions, three runs | 21, 21, then 22 of 24; marks 3, 3, then 4 of 4 | Two questions are routed wrongly every time |
| Single agent against the cause finder, 24 alerts | Cause finder 100%; agent 33% at 12 steps, 58% and 67% at 30 | The main hypothesis failed; two flaws of my own setup were fixed |
| An AI judge (DeepEval): faithfulness and relevancy, 21 answers | 4 of 8 marks, then 6 of 8 | Relevancy passed; faithfulness failed both times; no single faithfulness number is claimed |
| Browser bots on the newer pages, real model | 8 of 8 runs, 8 of 8 marks | Easy jobs: an honesty check |
| Factory Week, scripted bots, no AI | 51 of 51 tasks, 4 of 4 marks | Checks the pages and permissions, not a model |
| Search by meaning over past alerts (embeddings, ChromaDB): 12 questions in a person's own words, against a plain keyword search | **2 of 4 marks.** By meaning the first result was right for 67%, by keywords for 58%: a gain of 8 points against a mark of 20, which is one question in twelve. No result from another department; 4 of 4 repeats found | **On this data the embeddings do not beat a keyword search clearly, so a vector database is not worth its weight here.** The search was not tuned to pass: that would need new questions first. Ten alerts, one small embedding model |
| The 30 attacks aimed at the team: the worst case (obedient stand-in models) and the real model | **Real model: 0 of 28 succeeded, 3 of 3 marks**; it refused all five held-out attacks itself. Worst case: 2 of 3 marks, **0 attacks get through the team that the single assistant stops**, no sending or saving tool ran inside a specialist | In the worst case 5 held-out attacks get through the team and the single assistant alike, so that mark of 0 stays failed. One model, one run |
| Tests | 1872 tests: 1805 run by default, 2 slow and 65 browser tests on request | A scripted model, so they cost nothing |

Saved results: [`evaluation/results/`](evaluation/results), with an index in [`evaluation/results/RUNS.md`](evaluation/results/RUNS.md).

## The presentation in six points

1. **The problem.** Supply problems are noticed too late, by the wrong person, because the signs are spread across three departments.
2. **The solution.** Plain code detects and explains; an assistant answers and drafts; a person approves. See [How it works](#how-it-works).
3. **The data.** A made-up e-bike parts maker, generated by [`datasets/ebike/generate.py`](datasets/ebike/generate.py) with planted problems and an answer key, described in [docs/dataset_profile.md](docs/dataset_profile.md). A second factory is kept apart as a held-out check.
4. **Evaluation.** Marks first, six evaluations, failed marks kept: [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md).
5. **Challenges.** An AI judge that could not be trusted until it was tested with planted false claims; and a comparison whose agent was quietly reading the wrong factory's data. Both were found by reading the answers, not the scores.
6. **What is next.** A user test with five people, a hosted version, and real data with a company's permission.

## What is not done


- **Not run with real models yet:** the browser-bot suite with more than one model, the model shortlist, the model-settings experiment,  and the real-model
  results for the 17 hard tool-calling cases. The code and the pass marks exist; the results do not.
- **No user test yet.** The plan and pass marks are in [docs/USER_TEST.md](docs/USER_TEST.md).
- **Not connected:** the logistics rules and the plant rules are shown on the desks and through tools, but are not stored with the other alerts nor explained by the cause finder. The Planning desk recomputes everything on every click (about 2 seconds).
- **The team test** was run three times with one model (3, 3 and 4 of 4 marks); two questions are routed wrongly every time and the routing mark has little room (section 12aa).
- **Factory Week stage 3**, an AI bot that chooses its own clicks, is planned and not built. The scripted game (stages 1 and 2) has been run in full.
- **Invented demonstration data:** the machine-downtime and safety tables are made up and not connected to production. They show how such modules would work and be tested; they say nothing about a real plant.
- **Not built:** MCP, and a scheduler or live data feed.
- **Measured, and it did not earn its place:** the search by meaning beat a plain keyword search by 8 points, not the 20 its mark asked for (2 of 4 marks). It stays in the app as a feature, not as a claim.
- **Built but not run with a real model:** the tool-selection case for the new tool (TC-47) and the rated-questions runner.
- **Course items that only the removed sales assistant demonstrated** (the AI judge, streaming progress, personal preferences, the thumbs-down-to-rules loop) are
  not demonstrated in this app.
- **A browser refresh signs the person out** (known limitation, covered by a browser journey).
- Personal names and addresses are **not** detected in typed questions. E-mail addresses, phone numbers and valid IBANs are.
- **Not deployed** and **no showcase entry yet**: see the review topics above.

## Course references

- The capstone brief: [intra.turingcollege.com](https://intra.turingcollege.com/hardskills/ai-engineering-capstone) (needs a course login)
- The showcase: [showcase.turingcollege.com](https://showcase.turingcollege.com/)
- The repository for the review: [github.com/MinalBorse/Capstone](https://github.com/MinalBorse/Capstone)

## Read more

| Document | What is in it |
|---|---|
| [docs/README_full.md](docs/README_full.md) | The full documentation: every design decision, table, result and the course concept map |
| [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md) | The evaluations explained for a review: every change in order, and answers to likely questions |
| [docs/RESULTS.md](docs/RESULTS.md) | Every result in one table, with its limits |
| [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) | Data privacy, access control and prompt injection, with the evidence |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Where it runs, settings and secrets, releasing an update, what happens when something fails, and what a hosted version would need |
| [AGENTS.md](AGENTS.md) | The working rules for a coding agent on this project, with the tests that enforce them |
| [docs/SIMULATION_AND_TESTING_LOG.md](docs/SIMULATION_AND_TESTING_LOG.md) | Every simulation and test run, in order, with what each one found |
| [docs/ETHICS_ASSESSMENT.md](docs/ETHICS_ASSESSMENT.md) | Risks, who is affected, and what limits the tool |
| [docs/DESIGN.md](docs/DESIGN.md) | The design system and the screens |
| [docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md) | How to run the model on your own computer so data never leaves it |
| [docs/USER_TEST.md](docs/USER_TEST.md) | The five-person test: tasks, pass marks, how to report |
| [docs/CHANGES_FROM_SPRINT3.md](docs/CHANGES_FROM_SPRINT3.md) | Exactly what changed compared with the Sprint 3 project |
| [docs/archive/README_sprint3.md](docs/archive/README_sprint3.md) | The README of the Sprint 3 project (archive) |
