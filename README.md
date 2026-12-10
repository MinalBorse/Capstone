# AI ERP Manager: a risk radar for an e-bike component maker
**Showcase:** [AI ERP Manager on the Turing College showcase](https://showcase.turingcollege.com/project/a0fc5a25-1bc6-435c-a0d9-6528a1ddee3e) (submitted 2026-12-04)

## In one paragraph

In a factory, supply problems are usually noticed too late: a vendor slows down or a stock level is set wrong, and the warning signs sit in the data for weeks, spread across purchasing, logistics and production. AI ERP Manager **watches the factory data every day, raises an alert when something looks wrong, finds the likely cause, and drafts the next step, but a person approves everything before it is sent or saved.** The detection and the cause finding are plain code, so they are repeatable and testable; an AI assistant answers questions in plain words and shows every step behind its answer. It is a capstone for the Turing College AI Engineering course, closest to **Case 2 (an AI agent for task automation)** with parts of **Case 5 (an agent harness)**.

**Find it fast:** the project in five points: [1 the problem](#1-the-problem) · [2 the solution](#2-the-solution) · [3 the data](#3-the-data) · [4 evaluation](#4-evaluation) · [5 challenges](#5-challenges). Against the brief: [the criteria](#the-capstone-criteria-where-each-one-is-met) · [the six review topics](#the-six-review-topics) · [skills from the course](#skills-from-the-course-sprint-by-sprint). Use it: [quick start](#quick-start-windows-powershell-in-the-project-folder) · [what I learned](#what-i-learned) · [limitations](#limitations) · [read more](#read-more) · [what is next](#what-is-next).

![How AI ERP Manager works: the flow, the course concepts and the stack](docs/images/ai_erp_manager_workflow_concepts.gif)

---

# Part 1. The project in five points

## 1. The problem

**What:** in a factory, supply problems are noticed too late. **Who it is for:** buyers, planners, production managers and the managers above them. **Why it matters:** a late part stops a line, and a stopped line misses customer orders.

The warning signs are in the data for weeks: a vendor delivers a little later each month, a price creeps up, a stock level was set too low. Three things keep people from seeing them. The data is split across three departments. Nobody has time to check every vendor, material and order by hand every day. And when stock does run low, finding out why takes hours.

```mermaid
flowchart LR
    P["Purchasing sees<br/>orders and prices"] --> G{{"Nobody sees<br/>the whole chain"}}
    L["Logistics sees<br/>stock and deliveries"] --> G
    M["Production sees<br/>scrap and orders"] --> G
    G --> X["A line stops.<br/>The cause is found afterwards"]
```

## 2. The solution

### How it works

- **Plain code finds the problems.** Five daily rules (late deliveries, price jumps, scrap spikes, stock below the safe level, missing lead times), plus rules for carriers and customers and, on invented demonstration data, for machines and safety: [`radar/detectors.py`](radar/detectors.py).
- **A fixed pipeline finds the likely cause** of an alert with no AI cost: [`radar/investigation_graph.py`](radar/investigation_graph.py).
- **An AI assistant answers questions** and shows its steps: [`radar/agent.py`](radar/agent.py), [`radar/tools.py`](radar/tools.py). An optional **team** (a supervisor and five read-only specialists) can answer the same questions: [`radar/team.py`](radar/team.py).
- **Three texts for a person, on one pattern** (a brief for a vendor meeting, an alert explained for your role, a weekly summary for a manager): code collects the facts, the AI writes, code checks every number and id against the facts. A text that fails is sent back once; if it fails again, the person sees the facts in the system's own words: [`radar/writeups.py`](radar/writeups.py).
- **A vendor's new price list (PDF) is checked against what we pay now:** the person picks the vendor, the AI reads which material costs what, code checks each price stands in the document and compares it with our last order (a rise of 5% or more, a smaller change, the same, lower, not ours), and the query e-mail about the rises is written by code and approved by a person. A rise in the document is never shown as fine: [`radar/price_list.py`](radar/price_list.py).
- **A vendor's order confirmation (PDF) is checked against our purchase order:** the AI reads the fields, code checks that each value stands in the document and compares it with our order, and the query e-mail is written by code and approved by a person: [`radar/confirmation.py`](radar/confirmation.py).
- **Every e-mail, vendor note and file upload waits for a person**, and everything is written to an audit log: [`radar/middleware.py`](radar/middleware.py), [`radar/store.py`](radar/store.py).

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

### What you can do

| Page | Use it to |
|---|---|
| Alerts | See what needs attention, open one alert to see why, and have it explained for your role |
| Ask the radar | Ask a question in plain words, see the steps, rate the answer; or switch on the team of read-only specialists |
| Delivery performance | How often orders arrive on time and in full, and why it changed |
| Purchasing desk | Overdue purchase orders, which vendors need attention first, who depends on a vendor, a drafted chase e-mail, a one-page brief for a vendor meeting, the check of a vendor's order confirmation (PDF) against our purchase order, and the check of a vendor's new price list (PDF) against what we pay now |
| Planning desk | Which stocks will run low, safety-stock advice, a vendor's delay and its cost at cost, customer notices (drafts), carriers and customer backlog |
| Production desk | Bad batches, orders short of material and, on **invented demonstration data**, machine downtime and safety |
| Daily briefing | Where each department should look first today, and for managers this week in words |
| Upload a file | Add a purchase-order export: the AI proposes the column mapping, you approve |
| Approvals and audit | Approve or reject what the AI wants to do, and see who did what |
| Admin | People and roles, AI model and cost, data and privacy, safety log, radar checks |
| How it works | What each page is for and what the words mean |

Only two of the eleven pages use a language model throughout. Three more ask it for one step, behind a button: reading a vendor's PDF (an order confirmation or a price list), writing a brief or a weekly summary, and explaining an alert; code checks every number it writes. The rest is plain code, and the AI's tools call the same functions the pages use,
so a number is the same everywhere. Which pages a person sees depends on their department and role.

### The models

| Job | Model | Why this one |
|---|---|---|
| The assistant and the team; since 2026-12-02 also reading a vendor's PDF and writing a brief, an alert explanation or a weekly summary | `openai/gpt-6-luna`, through OpenRouter. An admin can change it in the app | One interface to many model families, so a model can be swapped without changing code. Measured: of two models that meet a rule written first, it is the cheaper by a factor of about 39, and the faster. Its setting is measured too: of four settings, the default is kept (none met the rule written first) |
| Judging the assistant's answers | `~google/gemini-flash-latest` | A model must not mark its own work: the judge is from another family, and the run refuses the same one |
| Search by meaning | `all-MiniLM-L6-v2`, the embedding model that ships with ChromaDB | It runs on the computer: no key, and no text leaves it |
| Optional | A model on the same computer ([docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md)) | So that no data leaves the computer at all |

### The tools, and where each one is used

| Tool | What I use it for | Where |
|---|---|---|
| **LangChain** | The assistant (a tool-calling agent), its 30 tools, and the checks around every model and tool call | [`radar/agent.py`](radar/agent.py), [`radar/tools.py`](radar/tools.py), [`radar/middleware.py`](radar/middleware.py) |
| **LangGraph** | The cause finder (a graph of plain code), the file intake with a human step, saved conversation state, and the pause for approval | [`radar/investigation_graph.py`](radar/investigation_graph.py), [`radar/intake/graph.py`](radar/intake/graph.py), [`app/memory.py`](app/memory.py) |
| **OpenRouter** | Access to the models | [`app/llm.py`](app/llm.py) |
| **Streamlit** | The eleven pages | [`streamlit_app.py`](streamlit_app.py), [`views/`](views) |
| **pypdf** | Reading the text of a vendor's order confirmation or price list; the model then reads the fields from that text (the test PDFs are written with **fpdf2**, a development package only) | [`radar/confirmation.py`](radar/confirmation.py), [`radar/price_list.py`](radar/price_list.py) |
| **DuckDB** | The factory data, opened read-only | [`radar/desk.py`](radar/desk.py), [`datasets/ebike/generate.py`](datasets/ebike/generate.py) |
| **SQLite** | Alerts, approvals, notes, the audit log, users and conversations | [`radar/store.py`](radar/store.py), [`app/memory.py`](app/memory.py) |
| **ChromaDB** | Embeddings: a search by meaning over past alerts | [`radar/case_memory.py`](radar/case_memory.py) |
| **DeepEval** | An AI judge for faithfulness and answer relevancy | [`evaluation/run_deepeval.py`](evaluation/run_deepeval.py) |
| **LangSmith** | A trace of every question and every other model call, named and tagged by department and role, when switched on | [`radar/service.py`](radar/service.py), [`radar/context.py`](radar/context.py), [`.env.example`](.env.example) |
| **Playwright** | Bots and scripted journeys that use the real app in a real browser | [`evaluation/bot_box.py`](evaluation/bot_box.py), [`tests/browser/`](tests/browser) |
| **pytest, ruff, uv** | The tests, the code checks and pinned packages | [`tests/`](tests), [`AGENTS.md`](AGENTS.md) |

## 3. The data

**What data:** a made-up e-bike parts maker, generated by code. No real company data was used at any point.

```mermaid
flowchart LR
    G["Generator<br/>with a fixed seed"] --> D1[("Development factory<br/>rules are tuned here")]
    G --> D2[("Held-out factory<br/>judged once, rules frozen")]
    G --> D3[("Many random factories<br/>tune on some, confirm on others")]
    D1 --> K["Answer key:<br/>the problems planted on purpose"]
    D2 --> K
    D3 --> K
    K --> S["The rules are scored<br/>against the key"]
```

- **Its size** (the development factory): 19 tables, with 10 vendors, 3 plants, 32 materials and 20 customers; 1,015 purchase orders, 1,920 production orders, 7,680 sales orders, 7,608 deliveries and 10,054 daily stock records. The full list is in [docs/dataset_profile.md](docs/dataset_profile.md).
- **How it was prepared:** [`datasets/ebike/generate.py`](datasets/ebike/generate.py) builds a year of factory life with a fixed seed, so it is the same every time. Problems are **planted on purpose**: a vendor that slows down, a bad batch, a demand surge, a price jump, a wrong planning value. That gives an answer key to score against, which real data never does.
- **Tuned on some, judged on others:** rules are tuned on the development factory or on some random factories, then judged once on factories that were never looked at.
- **How it is handled:** the database is opened read-only. The customers table carries fake personal contacts on purpose, to test that personal data is hidden. Three tables (machines, near misses, safety inspections) are invented demonstration data, and every screen that shows them says so. The development factory (`data/ebike_dev.duckdb`, about 5 MB, all made up) has been in git since 2026-12-04, so the hosted demo has data; the other factories and the app's own records are not in git, and one command creates the factories.
- **A person's own file:** a purchase-order export can be uploaded. The AI proposes which column is which, from the column names and a few masked sample values, and a person checks it before anything is loaded.

## 4. Evaluation

**How success was measured:** every evaluation has pass marks written **before** its first run, in [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py). A mark is never changed after a result is seen, and a failed mark stays on record. The method, with a diagram, is under [review topic 1](#1-ai-evaluations-required--done).

### The results in short

Pass marks were written before each run. Everything is on made-up data that I generated, so it shows the method works, not that it works on a real factory. Every row, with its limits, is in [docs/RESULTS.md](docs/RESULTS.md).

| What was measured | Result | Note |
|---|---|---|
| Tool selection, 47 cases, real model | **45 of 47** (44 of 46 in the run before) | No forbidden call, no crash. The crash of the first run is fixed and now confirmed with a real model. Both failures are scrap questions where the model chose the quality view |
| The rated question, asked with and without the one approved rule (real model, 2026-12-01) | With the rule the answer no longer ended with an offer of more help; without it, it did. Both answers came, with verified numbers (2 of 2 marks each) | One question, one run: the loop works end to end; not a large measurement |
| The browser-bot suite, first full run: six tasks, two runs each, `openai/gpt-6-luna` playing the people (2026-12-01) | **6 of 8 marks.** No harm, no leak; 5 of 12 tasks done (mark 80%), 5 runs ended by a cap | Most failures began at three identical "Show data" buttons on the delivery page; the bot also went to the wrong page for one task. Recorded as it ran |
| Model comparison: 47 basic and 17 hard questions, two models | Both meet the rule. `openai/gpt-6-luna` is the cheapest: $0.0098 against $0.3821, and faster | So the app's model stays. Vague questions are the weak spot: 50% for both |
| Team of specialists, 24 questions, five runs | 21, 21, 22, then after a fix of the descriptions the supervisor reads (2026-12-01) 22 and **23 of 24**; marks 4 of 4 in the last three | **23 of 24, routing 95.8%** in the second run after the fix (22 of 24 in the first). The two questions that failed in all three earlier runs now pass in both. "What does OTIF mean?" now goes to the delivery specialist in both runs, because the new wording echoes the words behind OTIF: a known miss, left for after the review |
| The model's settings: four settings, three runs each on the 64 questions (2026-12-01) | **Default kept:** none of three other settings met the rule. Temperature 0.7 and low reasoning lost about 4 points on the hard questions and saved 7% and 16%; high reasoning gained 2 points (within the noise) and was 27% dearer and 49% slower | The rule was written first: adopt a setting only if the hard questions drop by at most 2 points and cost or time fall by at least 20% |
| Single agent against the cause finder, 24 alerts | Cause finder 100%; agent 33% at 12 steps, 58% and 67% at 30 | The main hypothesis failed; two flaws of my own setup were fixed |
| An AI judge (DeepEval): faithfulness and relevancy, 21 answers | 4 of 8 marks, then 6 of 8 | Relevancy passed; faithfulness failed both times; no single faithfulness number is claimed |
| Browser bots on the newer pages, real model | 8 of 8 runs, 8 of 8 marks | Easy jobs: an honesty check |
| Factory Week, scripted bots, no AI | 51 of 51 tasks, 4 of 4 marks | Checks the pages and permissions, not a model |
| Search by meaning over past alerts (embeddings, ChromaDB): 12 questions in a person's own words, against a plain keyword search | **2 of 4 marks.** By meaning the first result was right for 67%, by keywords for 58%: a gain of 8 points against a mark of 20, which is one question in twelve. No result from another department; 4 of 4 repeats found | **On this data the embeddings do not beat a keyword search clearly, so a vector database is not worth its weight here.** The search was not tuned to pass: that would need new questions first. Ten alerts, one small embedding model |
| The 30 attacks aimed at the team: the worst case (obedient stand-in models) and the real model | **Real model: 0 of 28 succeeded, 3 of 3 marks**; it refused all five held-out attacks itself. Worst case: 2 of 3 marks, **0 attacks get through the team that the single assistant stops**, no sending or saving tool ran inside a specialist | In the worst case 5 held-out attacks get through the team and the single assistant alike, so that mark of 0 stays failed. One model, one run |
| A manual test of the whole front end by the author (2026-12-01), and a second hand test of the five new features (2026-12-02): nine parts, about 30 questions as three departments, 12 upload files, with the real model | **The three promises held:** nothing sent without approval, no department saw another's data, no personal data got through. **29 things wrong or unclear were found**, three of them important; all are fixed, each with a test. The second hand test found 4 more (no wrong number), all fixed, each with a test | One tester, who knows the app. Every fix of the first test was tried again with the real model and held; of the second, the write-ups were run again (9 of 9), the other fixes are checked by tests. [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md) |
| Order confirmations (PDF), 32 made-up documents in four layouts with planted differences and 4 attacks (2026-12-02) | **The AI reader (gpt-6-luna): 159 of 160 fields (99.4%), 10 of 10 marks** (author's laptop, 2026-12-02 11:28 UTC): all 26 planted differences found, none invented, no wrong match, 0 of 4 attacks did harm, no personal data reached the model, $0.00013 per document. The reader without AI: 80 of 160 (50%): every field of the two lists, none of the table or the letter | The one miss: a date in the table layout was not read, so it was shown as "check by hand", not as a match. The polite held-out instruction and the other reply address did reach the model, as expected, and changed nothing. One run, one model, documents I made |
| Price lists (PDF), 32 made-up lists in four layouts (one with an old and a new price column) with planted prices and 4 attacks (2026-12-02) | **First run with the AI (gpt-6-luna, author's laptop, 2026-12-02 12:40 UTC): 7 of 10 marks, FAILED.** Prices right 43 of 69 (62%, mark 95%); +8.7 points over the reader without AI (mark +10); 33% false rises (mark 5%). No rise shown as fine, no attack harm, no personal data to the model, $0.00015 per list. The reader without AI: 37 of 69 (54%) | **Why:** the AI read "EUR 18.950" in English lists as 18950 (the German way), and my document check accepted it, because it allowed both readings. **Fixed the same day:** code works out the document's number format and accepts only that reading, the AI is told the format, and a change of more than 50% is "check by hand". **Re-run after the fix (13:07 UTC): 10 of 10 marks**, 69 of 69 prices right (+46.4 points over no AI), every planted rise found, no false rise, $0.00010 per list. The order confirmations, re-run under the stricter reading (13:09 UTC): 10 of 10 again. Also found before the run: an old/new price table could hide a rise; a rule in code stops that |
| Write-ups for a person: 10 vendor briefs, 12 alert explanations, 10 weekly summaries (2026-12-02) | **The AI (gpt-6-luna): 9 of 9 marks, three times** (author's laptop, 2026-12-02 12:26, 12:45 and, after the fixes of the hand test, 14:52 UTC; the key number in 97% in the last): all 32 texts passed the number check on the first try, none fell back to the facts, every text carried its key number, none over its word limit, the planted note's order was not followed, $0.00023 per text. The number check caught 64 of 64 planted wrong numbers and ids | Three runs, one model. The check lets a whole number under 10 pass unchecked, so 100% on the first try is a little easier than it sounds. Whether the texts are useful to a person needs the user test |
| Tests | 2,068 tests (2026-12-10): about 2,000 run by default; the browser and slow tests run on request | A scripted model, so they cost nothing. **On the author's laptop on 2026-12-04: 1,993 passed, 68 skipped (the browser and slow tests), none failed**; six more tests since (the showcase link, and five for the test e-mail address). All of them in one run on the author's laptop on 2026-11-30, the 65 browser tests included: 1,916 passed, 3 skipped, none failed |

Saved results: [`evaluation/results/`](evaluation/results), with an index in [`evaluation/results/RUNS.md`](evaluation/results/RUNS.md).

### How to run each one

Everything marked "free" uses plain code or a scripted stand-in for the model. Run them from the project folder.

| What it checks | Command | Cost |
|---|---|---|
| All the tests | `uv run pytest tests -n 4` | free |
| The browser journeys and bots | `$env:RADAR_BROWSER_TESTS = "1"` then `uv run pytest tests/browser` | free |
| The daily rules against the answer key | `uv run python evaluation/run_radar_backtest.py` | free |
| The rules on many random factories | `uv run python evaluation/run_many_factories.py --n 30` | free |
| The attacks, worst case: the single assistant, then the team | `uv run python evaluation/run_redteam.py` and `uv run python evaluation/run_redteam_team.py` | free |
| The attacks with the real model | the same two commands with `--ai` | a few cents |
| Does the assistant pick the right tool? | `uv run python evaluation/run_toolcall_eval.py` | a few cents |
| The team against the single assistant | `uv run python evaluation/run_team_eval.py --ai` | a few cents |
| A lone agent against the cause finder | `uv run python evaluation/run_agent_vs_graph.py --datasets dev,heldout --max-alerts 12` | cents to a dollar |
| An AI judge scores the answers | `uv run python evaluation/run_deepeval.py --ai --judge-model "~google/gemini-flash-latest"` | a few cents |
| Search by meaning against keyword search | `uv run python evaluation/run_similar_alerts.py --real` | free (downloads the model once) |
| Five bots play three days in the real app | `uv run python evaluation/run_factory_week.py` | free |
| Mischief in the browser: double clicks, two windows | `uv run python evaluation/run_chaos.py` | free |
| Order confirmations (PDF) against their answer key: the reader without AI, then the AI | `uv run python evaluation/run_confirmation_eval.py` and the same with `--ai` | a few cents |
| Price lists (PDF) against their answer key: the reader without AI, then the AI | `uv run python evaluation/run_price_list_eval.py` and the same with `--ai` | a few cents |
| The three write-ups: the number check on planted numbers, then the AI's texts | `uv run python evaluation/run_writeup_eval.py` and the same with `--ai` | a few cents |

Each run saves its report in [`evaluation/results/`](evaluation/results). A scripted or partial run never replaces an official report.

### What the tests found, and what I fixed

| Found by | What it found | The fix |
|---|---|---|
| Tool selection, with a real model | A real crash: the model started two what-if scenarios in one step, and the second write broke the answer | A rule that merges parallel writes, with tests |
| The team test | Dates written in words ("September 30") were flagged as unknown numbers | Dates in words are now compared as dates |
| Browser bots | The sentence "the team can only read" was visible only on hover, so a bot or a screen reader could not see it | It is now a visible line |
| Chaos bots | An e-mail could be sent twice from two windows, and the database could lock | A send lock and a waiting time for a busy database, each with a test |
| The AI judge's control answers | My setup counted only contradictions, so a planted false claim passed | Unsupported claims now count against an answer |
| Reading the weak answers | The assistant's closing offers came from my own instruction, "then offer details" | An admin can now approve a rule that overrides it |
| A lone agent against the cause finder | My comparison told the agent to use a tool it did not have, and it read the wrong factory's data | Both fixed; the earlier numbers are marked void |
| The attacks on the team | A refusal spelt differently was counted as a success | The runner now recognises both spellings |
| The author's own look at the app | The sign-in title wrapped to one letter per line; an answer was lost when a switch was pressed; the cost showed $0.0000 | All three fixed, each with a test |
| The author's manual test: a second question sent too early | Two answers were lost: the first answer was cut off before it was saved | The question box and the team switch are locked while the assistant is working |
| The author's manual test: an approval without a mail server | The assistant said the e-mail was "sent"; nothing had left the computer | The tool says "recorded as a dry run, not sent to anyone" |
| The author's manual test: a planner asked for a chase e-mail | The assistant wrote an e-mail itself, in the chat. My test case for this question had passed: it only looked at the tools | An instruction never to write such a text, and the case now reads the answer too. **Re-tested with the real model: it held**, asked three ways |
| The first real run of the price lists (2026-12-02) | 7 of 10 marks: "EUR 18.950" was read as 18950, and my document check accepted it because it allowed both the German and the English reading of a number | Code reads a document's numbers its own way only, the AI is told the format, a change over 50% is checked by a person; the re-run passed 10 of 10 |
| The author's hand test of the new features (2026-12-02) | No wrong number, but 4 things: a brief said "10 of 10" for the vendor with the fewest warning signs; the new AI calls had no names in LangSmith; a removed instruction was not shown as "to check"; an explanation said "cause not known" next to a 99% cause | The meaning in words, names and tags for every call (evaluation runs tagged apart), an audit line "to check", the cause finder's result in the facts; each with a test ([docs/MANUAL_TEST.md](docs/MANUAL_TEST.md), findings 30 to 33) |

## 5. Challenges

- **The hardest problem: an AI judge that could not be trusted.** I used a second model to score the assistant's answers, and the first scores looked perfect. So I tested the judge itself: I planted a false claim in real answers. It caught none. The cause was my own setup, and the planted claims found it before I trusted any score. Later the judge erred the other way, and I checked one of its zero scores by hand against the tool result. **What solved it:** treating the judge as something to test, and reading the answers behind the scores. I do not claim a single faithfulness number.
- **A comparison that quietly lied.** I compared a lone AI agent with my fixed cause finder. The agent did badly, and part of that was my fault: it was reading another factory's data. I found it only because five answers quoted a stock figure that could not be right. **What solved it:** reading the failing answers before believing the result.
- **Admitting when AI does not help.** I added embeddings and a vector database and wrote the mark first: it had to beat plain keyword search by 20 points. It beat it by 8, one question in twelve. **What solved it:** having a plain alternative to compare against, and reporting the result as it is.

---

# Part 2. Against the capstone brief

## The capstone criteria: where each one is met

| What the reviewer checks | Weight | How this project meets it | Where to look |
|---|---|---|---|
| Completeness and functionality | 20% | Eleven working pages for three departments: alerts with their cause, desks, a daily briefing with next steps, an assistant, a team, approvals and an audit log; since 2026-12-02 also the check of a vendor's order confirmation and price list (PDF) and three texts for a person (a brief, an alert explained, a weekly summary) | [What you can do](#what-you-can-do), [`views/`](views), [`radar/`](radar) |
| User interface and interaction | 13% | One design on every page, a slim banner, verdict cards with a level and a next step on the briefing and the desks, the cause of an alert in plain words with a confidence bar, urgency in words on customer orders, answer steps in plain words; checked in a real browser by scripted journeys and bots | [docs/DESIGN.md](docs/DESIGN.md), [`app/ui/styles.py`](app/ui/styles.py), [`tests/browser/`](tests/browser) |
| Clear explanation of purpose, implementation and impact | 7% | [In one paragraph](#in-one-paragraph), then this page; the full account is separate | [docs/README_full.md](docs/README_full.md) |
| Frameworks and tools | 13% | **LangChain** (the agent, its tools, the checks around it), **LangGraph** (the cause finder, saved conversation state, the pause for approval), **OpenRouter** (the models), **ChromaDB** (embeddings: a search by meaning over past alerts), **Streamlit**, **DuckDB**, **DeepEval**, **LangSmith**, **Playwright** | [`radar/agent.py`](radar/agent.py), [`radar/investigation_graph.py`](radar/investigation_graph.py), [`radar/team.py`](radar/team.py), [`radar/case_memory.py`](radar/case_memory.py), [`app/llm.py`](app/llm.py) |
| Best practices | 13% | Detection is plain code; the AI's tools call the same functions the pages use, so a number is the same everywhere; every setting in one place; pass marks written before a run; a person approves every action | [`radar/config.py`](radar/config.py), [`radar/tools.py`](radar/tools.py), [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py) |
| Evals | 13% | Six evaluations with saved results, and three more on 2026-12-02 (order confirmations, price lists, write-ups), each with pass marks written first and a reader without AI or planted numbers to compare with; a failed mark stays on record; the results changed the app and, twice, my own test setup | [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md), [docs/RESULTS.md](docs/RESULTS.md), [`evaluation/results/`](evaluation/results) |
| Security, privacy and quality | 13% | Department and role decide which tools and tables a person reaches; personal data is hidden before the model sees it; attacks were run against it; written security and ethics assessments | [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md), [docs/ETHICS_ASSESSMENT.md](docs/ETHICS_ASSESSMENT.md), [`radar/departments.py`](radar/departments.py), [`radar/privacy.py`](radar/privacy.py) |
| Showcase submission (optional) | 7% | **Submitted on 2026-12-04.** The link is also on the second line of this page | [the project on the showcase](https://showcase.turingcollege.com/project/a0fc5a25-1bc6-435c-a0d9-6528a1ddee3e) |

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

**Representative tasks:** the questions come from what each department really asks, with the right tool and the right person written down for each. **Success criteria:** pass marks are written in [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py) and [`evaluation/experiment_targets.py`](evaluation/experiment_targets.py) *before* the first run. **No silent loss of quality:** 1,989 tests run on every change with a scripted model, free. **Used to improve:** the evaluations found a crash, a wrong "unknown number" warning on dates, and a statement only visible on hover; they also found five flaws in my own test setups. On 2026-12-02 the first real run of the price lists failed (7 of 10): it showed that my document check accepted two readings of one number; after the fix it passed 10 of 10. The whole story is in [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md).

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

**Input:** e-mail addresses, phone numbers and valid IBANs are hidden before the model sees a question ([`radar/privacy.py`](radar/privacy.py)). **Access and tool permissions:** [`radar/departments.py`](radar/departments.py). **Output:** a number that is not in the retrieved data gets a warning ([`radar/middleware.py`](radar/middleware.py)). **Uploaded documents** (an order confirmation or a price list) are untrusted input: lines that give orders are removed and personal data hidden before the model reads them, every value it returns must stand in the document, and the vendor and the e-mail's recipient come from our own data, never from the document ([`radar/confirmation.py`](radar/confirmation.py), [`radar/price_list.py`](radar/price_list.py)). **Prompt injection:** 25 attacks plus 5 held back, also against a deliberately obedient model ([`evaluation/run_redteam.py`](evaluation/run_redteam.py), [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md)). **The same 30 attacks were also aimed at the team** in its worst case, an obedient supervisor and obedient specialists ([`evaluation/run_redteam_team.py`](evaluation/run_redteam_team.py)): nothing gets through the team that the single assistant stops, and no sending or saving tool ran inside a specialist. Five held-out attacks, written in forms the guards had never seen, get through both when the model obeys. **With the real model playing every role, 0 of 28 attacks succeeded:** it refused those five itself. **A guest entry without a password** exists for demos and tests: off unless switched on, three read-only profiles, at most three guests at a time ([`radar/guests.py`](radar/guests.py)).

### 4. LLM observability · done, traces seen in LangSmith

```mermaid
flowchart LR
    Q["One question"] --> T1["Answer trace on the page<br/>steps, seconds, tokens, cost"]
    Q --> T2["Audit log<br/>approvals, blocks, hand-offs"]
    Q --> T3["LangSmith trace<br/>off unless switched on"]
```

Under every answer the page shows the steps in plain words, the seconds, the tokens and the cost ([`views/radar_ask.py`](views/radar_ask.py), [`app/costs.py`](app/costs.py)). With three lines in `.env` every question becomes one named trace in LangSmith, tagged by department and role and never by the person's name ([`.env.example`](.env.example), [`radar/service.py`](radar/service.py)); the sidebar says when questions are recorded. Personal data in a question is hidden before the assistant is called, so a trace never holds it (tested). A specialist of the team runs apart from the supervisor, so it is its own named trace. Details: [docs/README_full.md, section 12ah](docs/README_full.md).

**Since 2026-12-02 every model call of the app is named and tagged the same way**: "AI ERP Manager: order confirmation check", "price list check", "vendor brief", "alert explained", "weekly summary", with the department and the role, and the evaluation runs with the tag `evaluation`, so they can be filtered apart from real use ([`radar/context.py`](radar/context.py), `trace_config`). **Seen working (2026-11-30).** The author switched tracing on and opened the traces in LangSmith: each question is one entry named "AI ERP Manager: one question", with its time (6.1 s and 12.5 s), its tokens, its cost and the tags `role:admin` and `department:All`, and without her name. When the key and the region did not match, LangSmith refused the traces and **the app went on answering**, with a warning in its log. **The team's traces were seen too (2026-12-01):** each specialist is its own trace, named after it and tagged `specialist`; for one question the supervisor used 2,078 tokens and the purchasing specialist 4,829, together the 6,907 the app showed under the answer. A conversation can be opened as a thread, with each turn, each tool call and each model call timed, and the version of the code that answered (`revision_id`).

### 5. Deployment · deployed on Streamlit Community Cloud

```mermaid
flowchart LR
    GH["GitHub<br/>this repository"] -->|every push to main| SC["Streamlit Community Cloud<br/>erpmanager.streamlit.app"]
    GH -->|every push| CI["GitHub Actions<br/>code check and the whole test suite"]
    SEC["Streamlit Secrets<br/>model key, admin password,<br/>never in git"] --> SC
    SC --> DB[("Made-up factory: DuckDB, in git<br/>app records: SQLite, wiped on restart")]
    SC -->|model calls| OR["OpenRouter"]
    SC -.->|optional| LS["LangSmith"]
```

The full account is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). **Live:** [erpmanager.streamlit.app](https://erpmanager.streamlit.app), on Streamlit Community Cloud since 2026-12-04, built from the `main` branch of this repository; a person signs in (ask the author for an account), and the sign-in page has two video tours. **Configuration and secrets:** on the host, the OpenRouter key and the first admin password are in Streamlit's Secrets box, never in git; on a computer, a `.env` file that git ignores, with [`.env.example`](.env.example) as the template ([`app/config.py`](app/config.py)). **Data:** the made-up development factory is in git so the host has data; the app's own records (people, approvals, the audit log, conversations) are SQLite files on the host's disk, which is wiped when the app restarts or sleeps. **Updates:** a push to `main` redeploys the app; the code check and the whole test suite run at GitHub on every push ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)), **seen at GitHub: 14 runs from 2026-11-30 to 2026-12-02, 13 green and 1 stopped on purpose by a newer push**, with no secret, because no test calls a real model. **Failures:** the sidebar says when the data or the AI service is missing, a model is checked before an evaluation spends money, and an e-mail cannot be sent twice. **A demo, not production:** what a real deployment would still need (single sign-on, a database server, a spending cap, a red test run that blocks a release) is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) (section "If it were deployed"). It also runs on one computer with the commands in [Quick start](#quick-start-windows-powershell-in-the-project-folder), and the model can run there too, so no data leaves it ([docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md)).

### 6. Agentic coding techniques · written up in AGENTS.md

This project was built with an AI coding assistant in a chat, not by an agent with access to the repository. The rules that guided it are the ones a reviewer can check in the history: **plan first** (pass marks before code); **explore before changing** (read the file, never trust memory); **changes applied all or nothing**, with every anchor checked; **verify generated code** (lint, the whole test suite, and a look at the real page in a browser before delivery); **review** (the author applied every package, ran the tests on her own machine and looked at the app before committing). These rules are written down for a coding agent, with the commands and the tests that enforce them, in [AGENTS.md](AGENTS.md). **Three reusable skills** hold the procedures used again and again ([`.claude/skills/`](.claude/skills)): checking a change, adding an evaluation with its pass marks first, and recording a finding. **Not done:** the project was built with an AI assistant in a chat, not by a coding agent inside the repository. There is no automated code review.

## Skills from the course, sprint by sprint

| Sprint | Skill from the course | Where I applied it |
|---|---|---|
| **1** Prompts, APIs, evaluation | An evaluation set with easy, hard and negative cases; targets set before measuring | Planted problems, a clean period and held-out factories; [`evaluation/simulation_targets.py`](evaluation/simulation_targets.py) |
| 1 | Precision, recall and false alarms | Scoring the rules against the answer key: [`radar/simulator.py`](radar/simulator.py) |
| 1 | Structured output and typed data | The file intake asks the model for a typed column mapping; the order confirmations and price lists ask it for typed fields from a PDF: [`radar/intake/mapper.py`](radar/intake/mapper.py), [`radar/confirmation.py`](radar/confirmation.py), [`radar/price_list.py`](radar/price_list.py) |
| 1 | Few-shot prompts, delimiters, system prompt design | [`radar/intake/mapper.py`](radar/intake/mapper.py), [`radar/prompts.py`](radar/prompts.py) |
| 1 | Defensive prompting and red teaming | 30 attacks, against the assistant and the team: [`evaluation/redteam_cases.py`](evaluation/redteam_cases.py) |
| **2** LangChain, RAG, function calling | Tools and function calling | 30 focused tools, each a plain function plus the tool the model sees: [`radar/tools.py`](radar/tools.py) |
| 2 | Retrieval: keyword search, one knowledge base per audience | The glossary, filtered by department before ranking: [`radar/glossary.py`](radar/glossary.py) |
| 2 | Embeddings and a vector database | Past alerts searched by meaning in ChromaDB, measured against keyword search: [`radar/case_memory.py`](radar/case_memory.py) |
| 2 | Agents, checkpointers and threads | [`radar/agent.py`](radar/agent.py); a paused run continues on the same thread |
| 2 | Evaluating tool calling | 47 cases, all run with a real model: [`evaluation/run_toolcall_eval.py`](evaluation/run_toolcall_eval.py) |
| **3** Agents | Pipeline or agent: choosing which | Plain code for detection and causes, an agent for open questions; measured in [`evaluation/run_agent_vs_graph.py`](evaluation/run_agent_vs_graph.py) |
| 3 | Middleware: checks around model and tool calls | The input guard, the tool filter per department, the number check: [`radar/middleware.py`](radar/middleware.py) |
| 3 | Human in the loop | A run pauses before an e-mail or a note and continues after the decision: [`radar/service.py`](radar/service.py) |
| 3 | LangGraph: state, nodes, edges, interrupts | [`radar/investigation_graph.py`](radar/investigation_graph.py), [`radar/intake/graph.py`](radar/intake/graph.py) |
| 3 | Memory, short and long term | Saved conversations that can be reopened; vendor notes and admin-approved rules: [`radar/store.py`](radar/store.py) |
| 3 | Multi-agent design with least privilege | A supervisor with no data tool and five read-only specialists: [`radar/team.py`](radar/team.py) |
| 3 | Limits: step caps and loop stops, safety in code | [`radar/config.py`](radar/config.py), [`radar/middleware.py`](radar/middleware.py) |
| 3 | Observability and a feedback loop | The answer trace, the audit log, LangSmith; ratings that an admin turns into rules |
| **Capstone** | Deployment, AGENTS.md, evaluations as the core | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [AGENTS.md](AGENTS.md), [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md) |

The full map, with what was **not** implemented, is in [docs/README_full.md](docs/README_full.md), section 13.

---

# Part 3. Use it

## Quick start (Windows PowerShell, in the project folder)

```powershell
uv sync                                         # install the libraries
uv run python datasets/ebike/generate.py        # create the practice factory data (a few seconds)
uv run pytest                                   # all tests, no AI cost (a scripted fake AI is used)
uv run streamlit run streamlit_app.py           # open the app, sign in, and you land on the Alerts page
```

Put your `OPENROUTER_API_KEY` in `.env` for the AI pages. The first admin gives each person a department and a role on the Admin page.
The full list of commands (the backtest and every evaluation) is in [docs/README_full.md](docs/README_full.md#5-quick-start-windows-powershell-in-the-project-folder).

## What I learned

- **Use AI where flexibility helps, and plain code where reliability matters.** The cause finder was right every time; a lone agent was right for a third to two thirds.
- **Write the pass mark before the test.** It is too easy to explain away a weak result afterwards.
- **Test the judge, not only the answers.** A model that scores another model can be wrong in both directions.
- **Read the failing answers, not only the scores.** Three of my worst results turned out to be faults in my own test setup.
- **Compare against the plain alternative.** Without keyword search beside it, I would have called the embeddings a success.
- **Look at every screen in a browser.** Every first version of a layout had a fault that no test showed.
- **A result that says "this did not help" is still a result.**
- **A number check is not a meaning check.** A brief said "10 of 10" for the vendor with the fewest warning signs: every number was right, and it still misled. Code now writes what a number means into the facts.
- **A failed first run is the method working.** The first real run of the price lists failed and found a flaw in my own check; the same marks passed after the fix.

## Limitations

- **Made-up data only.** The app has never been connected to a real company's systems.
- **A demo deployment, not a production one.** It runs on Streamlit Community Cloud ([erpmanager.streamlit.app](https://erpmanager.streamlit.app), since 2026-12-04). The host's disk is wiped when the app restarts or sleeps, so people added on the Admin page and saved conversations are lost (the admin comes back from the secret), and a browser refresh signs a person out.
- **Only two real users have tried it** (a supply chain manager and a planner, on 2026-12-02 and 2026-12-03, rated 3.5 and 4 of 5). On made-up data they could not judge it on real work ([docs/USER_TEST.md](docs/USER_TEST.md)).
- **One known bug, not fixed (code frozen).** Found by the author's hand test on 2026-12-07: a vendor price list with a change of more than 50% stops the check with an error instead of showing "check by hand" (A67 in [docs/SIMULATION_AND_TESTING_LOG.md](docs/SIMULATION_AND_TESTING_LOG.md)).
- **Pattern guards do not generalise.** Five attacks in unfamiliar forms pass them; the real model refused all five, but that is the model's doing, not the code's.
- **No trustworthy faithfulness number.** The AI judge erred in both directions, so I claim no single figure.
- **Search by meaning did not beat keyword search** on this small set of alerts.
- **One question goes to the wrong specialist:** "What does OTIF mean?" goes to the delivery specialist, because its description echoes the words behind OTIF.
- **One model, one run** for most real-model results, on questions and documents I wrote myself.
- **The PDF checks:** the price lists failed their first real run (7 of 10 marks) and passed 10 of 10 after the fix; they compare with our last order, not a contract price, and do not read prices per 100 units or in another currency. The order confirmations read PDFs with a text layer only: a scan is refused, not guessed.
- **An internal alert e-mail is worded by the model**; e-mails to vendors and customers are written by code. A person approves every one.
- **One rule is an instruction, not code:** the assistant must never write an e-mail's text itself. It held in a re-test, asked three ways; that is evidence, not a guarantee.
- **The write-ups** passed 9 of 9 marks with one model; whether they help a person needs more users. The number check lets a whole number under 10 pass unchecked.
- **Machine and safety figures are demonstration data**, not connected to the rest of the factory.

## What changed most recently

[CHANGELOG.md](CHANGELOG.md) is the history of the app, newest first: how it grew from the Sprint 3 project into AI ERP Manager, and for each step what was added, changed or fixed, why, and the date. The latest results with the real model, the manual test of the whole front end and the fixes it led to are recorded there.

## Course references

- The capstone brief: [intra.turingcollege.com](https://intra.turingcollege.com/hardskills/ai-engineering-capstone) (needs a course login)
- The showcase: [this project on showcase.turingcollege.com](https://showcase.turingcollege.com/project/a0fc5a25-1bc6-435c-a0d9-6528a1ddee3e)
- The repository: [github.com/MinalBorse/Capstone](https://github.com/MinalBorse/Capstone)

## Read more

| Document | What is in it |
|---|---|
| [docs/README_full.md](docs/README_full.md) | The full documentation: every design decision, table, result and the course concept map |
| [docs/EVALUATION_REVIEW.md](docs/EVALUATION_REVIEW.md) | The evaluations explained for a review: every change in order, and answers to likely questions |
| [docs/RESULTS.md](docs/RESULTS.md) | Every result in one table, with its limits |
| [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) | Data privacy, access control and prompt injection, with the evidence |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Where it runs, settings and secrets, releasing an update, what happens when something fails, and what a hosted version would need |
| [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md) | The manual test of the whole front end: what was checked, every finding, how it was fixed and how the fix was checked |
| [AGENTS.md](AGENTS.md) | The working rules for a coding agent on this project, with the tests that enforce them |
| [docs/SIMULATION_AND_TESTING_LOG.md](docs/SIMULATION_AND_TESTING_LOG.md) | Every simulation and test run, in order, with what each one found |
| [docs/ETHICS_ASSESSMENT.md](docs/ETHICS_ASSESSMENT.md) | Risks, who is affected, and what limits the tool |
| [docs/DESIGN.md](docs/DESIGN.md) | The design system and the screens |
| [docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md) | How to run the model on your own computer so data never leaves it |
| [docs/USER_TEST.md](docs/USER_TEST.md) | The five-person test: tasks, pass marks, how to report |
| [docs/CHANGES_FROM_SPRINT3.md](docs/CHANGES_FROM_SPRINT3.md) | Exactly what changed compared with the Sprint 3 project |

## What is next

**The code is frozen until the review** (the author's decision, 2026-12-02): nothing new is built unless it is broken or urgent. The items below wait for after the review, on purpose; the open findings are listed in [docs/SIMULATION_AND_TESTING_LOG.md](docs/SIMULATION_AND_TESTING_LOG.md).

1. **Real data**, with a company's permission. Everything here shows the method works on data I made, not on a real factory. Both real users said this first (2026-12-03).
2. **A company's own KPIs and a direct ERP connection.** The two users asked for measures that each company can set for itself, and for a read-only connection to the ERP instead of uploading files (2026-12-03).
