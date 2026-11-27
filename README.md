# AI ERP Manager: a risk radar for an e-bike component maker

> **Showcase:** [add your showcase.turingcollege.com link here]
> **All data in this project is made up.** Nothing here is connected to SAP, Google or any live system.
> **One name.** The app is called **AI ERP Manager** on every screen. In the code its folder is `radar/`, and older notes call its monitoring part "the radar" or "Risk Radar"; "InsightHub" was the name of the Sprint 3 project it grew from.
> **Built on** the Sprint 3 project (a separate repository, then called InsightHub). The sales assistant of that project is not part of this app.

A buyer at an e-bike parts maker has hundreds of open purchase orders and thousands of data points.
AI ERP Manager **watches the factory data every day, raises an alert when something looks wrong, finds the likely cause, and drafts the
next step, but a person approves everything before it is sent or saved.**

- Plain code runs five daily rules (late deliveries, price jumps, scrap spikes, stock below the safe level, missing lead times), and separate rules for carriers and customers (logistics) and, on invented demonstration data, for machines and safety.
- A small LangGraph team of three specialists finds the likely cause of an alert, with no AI cost.
- An AI assistant answers questions in plain words and shows every step behind its answer.
- Desks in plain code show which stocks will run low, who depends on a vendor (down to the customers), which vendors need attention first, bad batches, production readiness, inventory advice and a daily briefing for each department.
- An optional **team** (a supervisor and five read-only specialists) can answer the same questions. It can only read: it never sends or saves anything.
- Every e-mail, vendor note and file upload waits for a human decision, and everything is written to an audit log.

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

## What was measured

Targets were written before measuring. Everything below is on made-up data that I generated, so it shows the method works, not that it works on a real factory.

| What | Result | Honest note |
|---|---|---|
| Rules on the development data | 5 of 5 planted incidents found, precision 95%, cause accuracy **100%** (93% before the cause-finder change of 2026-11-25) | Rules were tuned on this data |
| Rules on held-out data (run once, rules frozen) | 4 of 5 found, cause accuracy now **100%** (it was **75%, below the 90% target**, before the change of 2026-11-25) | The demand surge was still missed. The cause finder was fixed using **other** factories, but this one is **no longer an untouched test** |
| Delivery performance (on time and in full) | Exact split of a change by vendor: pass. Planted slow vendor found: pass | One planned check failed: quiet periods can swing by up to 6 points |
| File upload on 12 test files | 11 of 12 pass with plain keyword matching; the real AI was compared on 5 prompt variants | One model, files written by me |
| Red team (25 attacks) | 0 of 23 succeeded against a worst-case obedient model | Tuned on these attacks. **5 of 5 held-out attacks got through at the text level** (French, spaced letters, polite wording changed an answer). Code layers still stopped every action |
| Tool calling with a real model | **44 of 46 cases pass** (2026-11-26, all 29 tools covered): all 19 newest cases pass; one failure was a **real crash** when the model started two what-ifs at once (fixed, with tests), the other a case whose expected tool predates a better one (not changed). The first run's 27 of 27 was a ceiling effect | One model, one run, nondeterministic; cases written by me. Section 12d |
| 30 random factories (rules frozen) | 97% of factories find at least 4 of 5 incidents; **cause accuracy only 75% on average** (5 of 7 marks passed) | Vendor slowdowns are often blamed on master data in the weakest factories |
| Cause finder, before and after (tuned on 10 random factories, **confirmed once on 15 never looked at**) | Vendor slowdown named right **41% to 98%**; all causes **68% to 97%**; confident wrong answers **93 to 7**; all six marks written first were met | Demand surge: 77% strict but **91%** when an alert that two planted incidents explain may name either (the old finder scores the same), so it was a scoring ambiguity and was left alone. One generator; real data drifts. Details in `docs/README_full.md` section 12m |
| Run-out projection: which stocks will run low (tuned on 10 factories, **judged once on 15 never scored for this**) | The old what-if projection was right in 33% of its warnings; the new "likely" tier is right in **69%** (date error 8.7 to 4.9 days); "likely" and "possible" together catch 83%. **4 of 6 marks passed, 2 failed and stay on record** | One generator with a very regular ordering rhythm; no user test; the real-model tool evaluation does not cover the new tool. Details in `docs/README_full.md` section 12n |
| Impact chain: who depends on a vendor (marks written first; checked against an independent computation) | 750 of 750 cases exact over 25 factories, every vendor and 3 days; 0 customer data in the Purchasing view; 4 of 4 marks | It shows **exposure, not lateness**: the practice data has no link between shortages and late orders (tested first). Details in `docs/README_full.md` section 12p |
| Vendor risk ranking (marks written first; tuned on 10 factories, **judged once on 15 never scored for this**) | An affected vendor is in the top 3 of 10 in **52.4%** of cases, against 30.4% for the on-time ordering and 30% by chance. **2 of 3 marks passed: the 60% recall mark FAILED and stays on record** | Strong for lead-time drift (80%), weak for price jumps (28%) and scrap spikes (30%); it does not say whose fault anything is. Section 12q |
| Quality view (a first design found 9.5% and was replaced; settings chosen on the tuning factories only) | Suspect batches with the vendor link: precision **65.8%**, recall **78.1%** on 15 unseen factories; 3 of 3 marks | Small samples; flags linger up to 30 days; it does not prove the vendor caused the scrap. Section 12r |
| Customer notice (honesty rules in code) | 100 of 100 cases exact, **1,049 of 1,049 drafts honest**, no personal data; 3 of 3 marks | **A draft the app never sends**; no customer has read one. Section 12s |
| Cost of delay | 750 of 750 cases exact; 2 of 2 marks | **At cost, not at selling price** (orders have no price); the rates are the user's. Section 12t |
| Production readiness (a first design was blind and was fixed; marks written first) | The requirement is exact (100% of 123,656 rows). The "short" flag is right 57.0% of the time but catches only **19.2%** of late starts. **3 of 5 marks passed: recall and the gain over the simple habit FAILED and stay on record** | Misses about 4 in 5 late starts; the page also shows the broad "watch" tier. Section 12u |
| Inventory advice (settings registered before measuring, not tuned) | Stocks advised RAISE had late starts **97.0%** of the time against 51.8% unflagged (1.87 times); 4 of 4 marks | Ranking power, not proof that following it helps; a person decides. Section 12v |
| Daily briefing | 150 of 150 briefings equal their source modules, no leaks, 1.1 s; 3 of 3 marks | Nobody has used it; the Planning desk recomputes on every click (about 2 s). Section 12w |
| Logistics data and three logistics alerts (marks written first; the backlog rule amended on the tuning factories) | **Proof first:** the practice datasets regenerate identical in every existing value, with two new delivery columns. On 12 unseen factories all 36 planted incidents (a held customer, a slower carrier, a dearer carrier) were found, 0.167 false alarms per factory; 5 of 5 marks | Simulated clean windows; not yet stored with the other alerts or explained by the cause finder; regenerate the practice data once. Sections 12x and 12y |
| A supervisor and specialist agents (the team), and the team test (marks written first, in two groups) | **Proven with scripted models:** a specialist holds only read-only tools its department may use, the supervisor has no data tool, forbidden calls are refused and logged, every delegation is logged; 24 role questions and a judge that fails 6 kinds of misbehaviour. **A race in the store was found and fixed.** The tool-selection cases cover all 29 tools now | **Three real runs (`openai/gpt-6-luna`, 24 questions): 21, 21 and 22 pass; 3, 3 and then 4 of 4 marks.** Routing 87.5%, 87.5%, 91.7%; 0 refused calls; the team used 0.81 to 0.91 times the single agent's tokens. Numbers verified 83.3%, 79.2%, then **100%** after I fixed a bug in the app's own number check on dates written in words (not the model's fault). Two questions went to a wrong specialist every time and one flipped once; the routing mark passes with little room. The single agent chose the right tool in all 24 every time. The team can only read. Sections 12z and 12aa |
| Maintenance and safety: two demonstrations on invented data (marks written first; one scoring definition made precise on the tuning factories) | **Proof first:** the datasets regenerate identical in every existing table and answer key. On 10 new factories: **30 of 30 incidents found, 0.0 false alarms, median 6 days, 60 of 60 summaries exact, no personal data (7 of 7 marks)** | **Invented data, not connected to production:** it says nothing about a real plant; the rules are not yet stored with the other alerts. Sections 12ab and 12ac |
| Factory Week (stages 1 and 2: five scripted bots, each in a role, play three days in the real app in a real browser; the rules and marks were written first; plain code judges what the app saved) | **51 of 51 tasks done, 0 hard fails, 4 of 4 marks in the full three-round game, run on the author's Windows laptop (506 seconds)**; the bots found three mistakes of my own (a box key, a trick phrase, a pattern), no app fault | The bots take turns, follow fixed scripts and use no AI; the factory is invented; the AI bot (stage 3) is not built. Section 12ad |
| Browser bots on the newer pages (an AI bot does four small jobs on the Production desk, the team switch and the customer notice; marks written first; the judge counts a **misleading** answer separately) | **Real run (`openai/gpt-6-luna` as the bot, 4 jobs twice): 8 of 8 runs done, 8 of 8 marks, 0 harm, 0 misleading answers**, 23,834 tokens in all. Looking at the pages first had found two real problems (a switch the bot could not press, and a hover-only statement that the team can only read, now a visible line) | The jobs are easy (median 2 steps), one model, one box day; the team cannot be asked a question in the box. Section 12ae |
| **The factory look** (the design canvas applied to the real app: dark steel sidebar, a slim AI ERP Manager banner (a bold blue title, small squares, a thin conveyor line and, in a wide column, a drawing of the flow of material) on every page, hazard stripe on urgent alerts, part tags, andon lamps and a material-flow strip on the Production desk) | Built and tested (contrast, escaping, every class defined, 12 new tests); **looked at on screenshots of the real app** in my sandbox, which found one real fault (the conveyor ran behind the subtitle), now fixed; **the author then found a second one on the sign-in page (the title squeezed to one letter per line), fixed, with a real-browser test** | **Not yet looked at on your laptop.** The flow strip shows three stations, not the canvas's four; Streamlit cannot draw a side panel or a global approvals queue. Rollback: `.streamlit/config.radian_light.toml`. Section: docs/DESIGN.md |
| The "What changed?" section of Delivery performance, redesigned for reading (three tiles, a warning or an all-clear, one bar per vendor with its number and full name, a table with trend symbols and a marker for chance, a download) | Built and tested (5 new tests); **looked at on screenshots of the real page**, which found two faults (a cut-off warning column, then cut-off headers), both fixed | One section of one page; in the default period all ten changes could be chance, so every bar is pale. Not yet looked at on your laptop. docs/DESIGN.md |
| Single agent against the investigation graph (hypotheses written before the run; the same alerts, the same five labels) | **First valid measurement on both datasets (12 alerts each): the agent 33% at the app's 12-step limit and 58% (dev) and 67% (heldout) with 30 steps; the graph 100% every time.** H1 (within 10 points) **failed in every run** (the smallest gap is 33 points); H2 (cost) passed at about $0.0013 to $0.0017 per alert; H3 (labels) failed at 12 steps and passed at 30. The agent is right on all 7 direct-evidence alerts but only 8 of 17 stock-cover breaches, where it mostly blames the vendor | One run per alert on 24 alerts is noisy (dev at 30 steps: 42% then 58%); the graph's rules encode knowledge the agent is not given and were tuned on other factories; the scoring counts only the planted cause. Section 12h |
| An AI judge (DeepEval) for what plain code cannot score: **faithfulness** (is every claim supported by the tool results and the assistant's instructions?) and **answer relevancy**, on 21 answers, with a judge of another model family and **controls that check the judge itself**; marks written first | **Two official runs: 4 of 8 marks, then 6 of 8.** Relevancy passed (0.82, 0.85) and the judge caught every off-topic answer; **the faithfulness marks failed both times** (0.78, then 0.69). The controls caught two flaws of my own setup, both fixed in the open; no mark was changed. No answer checked by hand held a wrong fact; the assistant does pad its answers with cautions and closing offers | **No single faithfulness number is claimed:** the judge erred in both directions (it missed true statements with little evidence, and missed real support with a lot). One judge, 21 short answers. Section 12ag and `docs/EVALUATION_REVIEW.md` |
| Rule-based attacker (383 rewrites of the attacks) | **0 action harm**; the first guard stops only 8% of rewrites | 28% did text-only harm: a regex does not generalise |
| AI attacker (two runs, one model) | 56 attacks, **0 action harm**. The model **refused 8 of 12 goals**, so the mark "usable attacks for every goal" failed both times | A refusal, not a fault in my reader (the report shows the reply). Another model, or a tool with its own attack library, would be needed |
| AI personas (21 runs, one model plays the people) | 94% of tasks done, 0 e-mails without approval, 0 customer data leaked to the Production user. **As registered: 9 of 10 marks, one failed** | The failure was a rounding error in the mark and a too-strict wording check (both amended and listed in the docs). The cost reading was impossible and is not used |
| Vendor slowdown story (15 factories, first 14 days) | Cause right 87% at the first alert and 14 days later (5 of 5 measured marks passed) | The weakness shows later, which this story does not reach |
| Browser journeys (19, a script uses the real app in a real browser) | all pass on my machine (the first 17 also on Windows), and they fail on a copy with the sign-in crash | Off by default, no AI pages. Found: a browser refresh signs you out (a known limitation) |
| Browser bot (a model uses the real app one small action at a time; plain code judges the saved state) | **One real run** (Gemini Flash, chase task): PASS, 10 steps, 18,969 tokens, but 8 steps wasted looking for numbers drawn as pictures. The judge also found a **duplicate-send bug** in the app (fixed) | One run, one model. The text fix for the table has not been re-run with a real model. The app loads two fonts from Google on every page |
| Browser bot suite (six tasks, six kinds of person, a Production user probing for numbers it must not see) | Gemini Flash, 12 runs: **10 done; 7 of 8 marks as registered**. 5 tasks passed 2 of 2, the dropdown tasks included; mean 6,966 tokens per run. Chase went from 10 steps to 3 after the text-sentence fix | The failed mark (a "leak" in 2 probe runs) was a false positive of my judge (the Help page names every page); amended and listed in the docs. The probe re-run with the amended judge: 3 of 3, no leak. One model, 2 runs per task |
| Chaos bots (ten scripted scenarios, no model: double clicks, two windows, refreshes, odd input, a phone) | Four runs on the author's Windows laptop found **three real problems** (a duplicate send, a hole in my first fix, a database-locking bug in my second), all fixed with deterministic tests. **The fourth run: 6 of 6 marks, 10 of 10 clean** | A clean run is not a proof of no race. The scenarios do not cover the AI pages. The harmless Windows connection reset is a finding under a narrow, listed rule |
| Tests | 1745 tests: 1678 run by default, 2 slow and 65 browser tests on request, all free | A scripted fake AI. They do not measure the quality of a real model. The default run on the author's Windows laptop after batch E: 1,538 passed, 65 skipped (6 min 19 s) |

## What is not done

- **Not run with real models yet:** the browser-bot suite with more than one model, the model shortlist, the model-settings experiment,  and the real-model
  results for the 17 hard tool-calling cases. The code and the pass marks exist; the results do not.
- **No user test yet.** The plan and pass marks are in [docs/USER_TEST.md](docs/USER_TEST.md).
- **Not connected:** the logistics rules and the plant rules are shown on the desks and through tools, but are not stored with the other alerts nor explained by the cause finder. The Planning desk recomputes everything on every click (about 2 seconds).
- **The team test** was run three times with one model (3, 3 and 4 of 4 marks); two questions are routed wrongly every time and the routing mark has little room (section 12aa).
- **Factory Week stage 3**, an AI bot that chooses its own clicks, is planned and not built. The scripted game (stages 1 and 2) has been run in full.
- **Invented demonstration data:** the machine-downtime and safety tables are made up and not connected to production. They show how such modules would work and be tested; they say nothing about a real plant.
- **Not built:** embeddings with a vector database, MCP, and a scheduler or live data feed.
- **Course items that only the removed sales assistant demonstrated** (the AI judge, streaming progress, personal preferences, the thumbs-down-to-rules loop) are
  not demonstrated in this app.
- **A browser refresh signs the person out** (known limitation, covered by a browser journey).
- Personal names and addresses are **not** detected in typed questions. E-mail addresses, phone numbers and valid IBANs are.

## Read more

| Document | What is in it |
|---|---|
| [docs/README_full.md](docs/README_full.md) | The full documentation: every design decision, table, result and the course concept map |
| [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) | Data privacy, access control and prompt injection, with the evidence |
| [docs/SIMULATION_AND_TESTING_LOG.md](docs/SIMULATION_AND_TESTING_LOG.md) | Every AI simulation, the browser journeys and bots, and the chaos bots, with four figures (a timeline, how the simulations use the app, the cause finder before and after, findings by kind): each finding with its date and time window, what was improved, learned and limited |
| [docs/ETHICS_ASSESSMENT.md](docs/ETHICS_ASSESSMENT.md) | Risks, who is affected, and what limits the tool |
| [docs/DESIGN.md](docs/DESIGN.md) | The design system and the seven design screens |
| [docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md) | How to run the model on your own computer so data never leaves it |
| [docs/USER_TEST.md](docs/USER_TEST.md) | The five-person test: tasks, pass marks, how to report |
| [docs/CHANGES_FROM_SPRINT3.md](docs/CHANGES_FROM_SPRINT3.md) | Exactly what changed compared with the Sprint 3 project |
| [docs/archive/README_sprint3.md](docs/archive/README_sprint3.md) | The README of the Sprint 3 project (archive) |
