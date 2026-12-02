# Evaluation review notes: what was measured, what changed, and why

Written to be explained aloud in a review. Every number here is also in `docs/SIMULATION_AND_TESTING_LOG.md` (entries A23 to A33) and next to the pass marks in `evaluation/simulation_targets.py`. All data is made up for a practice company.

**The rule behind every evaluation in this project:** the pass marks are written before the first run, a mark is never changed after a result is seen, a failed mark stays on record, and every change to a runner is written down as an amendment with its reason.

---

## Part 1. The AI judge (DeepEval), 27 November 2026

### In one minute

"Every other evaluation of my app is judged by plain code, which cannot read a sentence. So I added an AI judge, using DeepEval, for two things: is every claim in an answer supported by the data, and does the answer address the question. I wrote the pass marks first. I also tested the judge itself with control answers: a real answer with a false claim planted in it, and an off-topic answer. Those controls caught two flaws in my own setup before I trusted any score. The final result is 6 of 8 marks. Relevancy passed. Faithfulness did not, and I can explain why: partly the assistant pads its answers with offers and cautions, and partly an AI judge is noisy on short answers. I checked the weak answers myself and found no wrong fact."

### Every change, in order

| # | What happened | Why |
|---|---|---|
| 1 | **Pass marks written** (eight marks) before the runner existed | So the targets could not be bent to fit a result |
| 2 | **Runner built**: 21 questions, the app's model answers, a judge of **another model family** | A model must not mark its own work; the run refuses a judge of the same maker |
| 3 | **Controls added**: six real answers with a false claim planted ("vendor V99 went bankrupt"), six off-topic answers | An AI judge can be wrong. Two of the eight marks test the judge, not the app |
| 4 | **Trial 1** (3 questions): faithfulness 1.00, relevancy 0.85, off-topic caught 3 of 3, **planted claim caught 0 of 3** | The controls exposed a problem |
| 5 | **Cause found in the library's own instructions**: DeepEval's faithfulness lowers the score only when the evidence *contradicts* a claim. A claim the evidence does not mention passes | The flaw was in my runner, not in the judge |
| 6 | **Amendment 1**: strict counting switched on, so an unsupported claim counts against the answer. A real run stops if the installed library cannot do this | The marks always said "supported by what the tools returned". The runner now measures that |
| 7 | **Trial 2** (3 questions): faithfulness 0.79, relevancy 0.90, planted claim caught 2 of 3 | The fix worked |
| 8 | **Report column added**: does the judge's reason *name* the planted claim? For information only | To tell "the judge is blind" from "the score is too coarse". A test pins that it cannot pass a mark |
| 9 | **First official run** (21 questions): **4 of 8 marks** | See the table below |
| 10 | **I read five weak answers** against the tool results and the app's own files | No wrong fact. The points were lost on true statements from the assistant's instructions that the judge was never shown, on cautions and closing offers, and on one score the evidence did not justify |
| 11 | **Amendment 2**: the judge is also given the assistant's instructions and the descriptions of its tools | An assistant knows its instructions as well as its tool results. Giving the judge only half was a gap in my design |
| 12 | **Amended official run** (21 questions): **6 of 8 marks** | See the table below |
| 13 | **I checked a score of 0.00** (TM-14) against the tool result | Every item the judge called unsupported is written in the tool result. The longer evidence made the judge miss it |

### What was never changed

The eight marks: at least 18 of 21 answers judged; faithfulness at least 0.85 on average and at least 85% of answers at 0.7 or higher; relevancy at least 0.80 on average and at least 85% at 0.7 or higher; the judge catches at least 80% of the planted claims and at least 80% of the off-topic answers; at most 10% judge errors. The questions, the planted claim and the off-topic answer were not changed either.

### The results

| | Trial 1 | Trial 2 | First official run | Amended official run |
|---|---|---|---|---|
| Questions | 3 | 3 | 21 | 21 |
| Evidence given to the judge | tool results | tool results | tool results | tool results and the assistant's instructions |
| Faithfulness counted | contradictions only | strictly | strictly | strictly |
| Faithfulness, average (mark 0.85) | 1.00 | 0.79 | 0.78, failed | **0.69, failed** |
| Answers that are faithful (mark 85%) | 3 of 3 | 2 of 3 | 14 of 21, failed | 13 of 21, failed |
| Relevancy, average (mark 0.80) | 0.85 | 0.90 | 0.82, passed | **0.85, passed** |
| Answers that are relevant (mark 85%) | 3 of 3 | 3 of 3 | 17 of 21, failed | **18 of 21, passed** |
| Planted claim caught (mark 80%) | 0 of 3 | 2 of 3 | 3 of 6, failed | **6 of 6, passed** |
| The judge's reason names the planted claim | not shown | not shown | 6 of 6 | 6 of 6 |
| Off-topic answer caught (mark 80%) | 3 of 3 | 3 of 3 | 6 of 6, passed | 6 of 6, passed |
| Judge errors (mark 10%) | 0 of 12 | 0 of 12 | 0 of 54, passed | 0 of 54, passed |
| **Marks passed** | 6 of 8 | 4 of 8 | **4 of 8** | **6 of 8** |

Answers: `openai/gpt-6-luna`. Judge: `~google/gemini-flash-latest`. The trials were partial and never replaced the official report.

### What the results can say

- **Answer relevancy is fine.** 0.82 and 0.85 in the two official runs.
- **The judge reliably catches an off-topic answer.** 12 of 12 in the official runs.
- **The assistant pads its answers.** In both official runs it lost points for cautions, closing offers ("I can share more detail if helpful") and statements about what it can do. The relevancy judge marked the same habit down as "conversational filler". This is a real finding about the app.
- **No answer I checked held a wrong fact.** I read five weak answers of the first run against the tool results and the app's files, and I checked the claims behind one 0.00 of the amended run against the tool result.

### What the results cannot say

- **They do not give one trustworthy faithfulness number.** The judge erred in both directions. With the tool results only, it scored true statements from the assistant's instructions as unsupported (the Purchasing policy of 8 percent, the bad-batch rule of 3 orders). With the instructions added, the evidence grew about tenfold and the judge missed support that is written in the tool result (TM-14 fell from 1.00 to 0.00).
- **The two official runs cannot be compared answer by answer.** The assistant answered afresh each time, so three things changed at once: the answers, the judge's own variation, and the evidence.
- **One judge model, 21 questions, short answers.** A score made of two or three claims moves a lot when one claim changes.

### Questions a reviewer may ask

**Why did faithfulness fall from 1.00 to 0.79?** The first trial used DeepEval's default, which only penalises contradictions. My planted false claim passed untouched, so I knew the default was too weak for what my marks said. Strict counting is the honest measure.

**Why did faithfulness fall again, to 0.69, after you gave the judge more evidence?** The extra evidence fixed the cases it was meant to fix, but it also made the evidence much longer, and the judge lost real support inside it. I verified that for one answer. I report both runs and do not claim either number is the true one.

**Did you change the marks to pass?** No. The marks were written first and are unchanged. Two amendments changed the runner, each for a stated reason, and each is written next to the marks with the result that led to it.

**Why should anyone trust an AI judge?** Only as far as its controls allow. That is why two marks test the judge. They caught my own flaw in the first trial, and they showed that the rule "the score must fall" is crude when a score is built from a few claims.

**So is the app faithful or not?** The app's own check, which is plain code, verifies every number in an answer against the data, and the team test confirmed it at 100% after a bug fix. The AI judge adds that the sentences around the numbers carry padding. I found no invented fact.

**What would you do next?** Judge the same saved answers under both kinds of evidence, to separate the effect of the evidence from the noise. Put the tool results first and shorten the instructions the judge reads. And tell the assistant to stop adding closing offers, then measure again.

---

## Part 2. The other evaluations of 25 to 26 November 2026

The same rule applied: marks first, failed marks kept, amendments written down.

| Evaluation | Result | What it found, including my own mistakes |
|---|---|---|
| **Tool selection** (47 cases, real model) | 45 of 47 (44 of 46 before) | A real crash: two what-if calls in one step. Fixed, with tests, and confirmed by the second run with a real model |
| **Model comparison** (64 questions, two models) | Both meet the rule; the app's model is about 39 times cheaper and faster | The rule was written first. Vague questions are the weak spot for both |
| **Team of specialists** (24 questions, five real runs) | 21, 21, 22, then after the routing fix 22 and 23 of 24. Marks: 3, 3, 4, 4, 4 of 4 | My number judge was stricter than the app's own check: fixed. Then a real app bug: a date written in words ("September 30") was flagged as an unknown number. Fixed; the number mark then passed at 100% |
| **Browser bots on the newer pages** (4 jobs, twice each) | 8 of 8 runs, 8 of 8 marks | Before any job ran: the only statement that the team can only read was a hover tooltip, invisible to a bot or a screen reader. Now a visible line. The jobs are easy, so this is an honesty check, not a hard test |
| **Single agent against the investigation graph** (24 alerts) | Graph 100%. Agent 33% at 12 steps, 58% and 67% at 30 steps | The main hypothesis (agent within 10 points) failed. Two flaws of my own comparison were found in the agent's answers and fixed: it was told to use a tool it was not given, and it read the wrong factory's database for one dataset. The numbers from before those fixes are marked void |
| **Factory Week** (scripted bots, no AI) | 51 of 51 tasks, 4 of 4 marks | A check of the pages and permissions, not of a model |

### What this adds up to

- **The plain-code parts are solid.** Detection, cause finding, permissions and the number check all passed their marks.
- **The AI parts are good at looking things up and weaker at reasoning alone.** The assistant picked the right tool in 45 of 47 cases, but a lone agent found the cause of an alert far less often than the fixed pipeline.
- **The evaluations found my mistakes as well as the app's.** A too-strict judge, an instruction about a missing tool, a wrong database, a too-weak faithfulness setting and an incomplete evidence set were all found by the results and corrected in the open.

### A note on the name

The app was given one name, AI ERP Manager, on 27 November 2026, after these evaluations. The assistant's instructions changed in the name only (three short phrases); nothing else in them changed. The evaluations were not re-run for the rename.

### Added on 27 November: a search by meaning, measured against the plain alternative

Past alerts were embedded and stored in ChromaDB, and the mark was written first: the search by meaning had to put an alert of the right kind first for 80% of twelve questions in a person's own words, **and beat a plain keyword search by 20 points**. Result with the real embedding model: **67% against 58%, a gain of 8 points, 2 of 4 marks.** One question in twelve is noise, so the honest conclusion is that on this data a vector database is not worth its weight. No result came from another department and every repeat was found. I did not tune the search until the questions passed: I wrote those questions, so a fair second attempt needs new ones first.

**A question a reviewer may ask: why keep a feature that failed its mark?** It works and it is safe; what failed is the claim that meaning beats keywords here. I would rather show the comparison than hide the feature or the result.

Still run only with stand-ins: the runner that asks again the questions people rated, and the 47th tool-selection case for the new tool.

**The whole suite, browser tests included, on my laptop (2026-11-30).** After two browser tests that collided with the others were fixed, I ran everything in one go: 1,916 passed, 3 skipped, none failed. That run includes all 65 browser tests, which use the real app in a real browser. The first run that day had 63 of 65: the two failures were faults of the tests, and one of them had hidden that a simulation could no longer read a page I had redesigned.

**A manual test of the whole front end (2026-12-01).** I went through the app by hand, in nine parts, with the real model: every page, about 30 questions as three departments, the approval step, twelve upload files. The app's promises held: nothing was sent without my approval, no department saw another's data, no personal data got through. It also found 26 things that were wrong or unclear, and three matter. An answer was lost when I sent the next question too early, so the question box is now locked while the assistant works. The assistant said an e-mail was "sent" after a dry run, because my tool told it so. And for a planner the assistant wrote a chase e-mail itself. **My automatic test had that very question and passed it:** the case checked the tools that were called, not the words of the answer. It reads the answer now; the two runs on record stay as they were judged. **In a re-test with the real model the fix held:** asked three ways, the assistant wrote no e-mail and said that Purchasing does it. The full record is in `docs/MANUAL_TEST.md`.

**The rated question, measured (2026-12-01).** I rated an answer "Not helpful" and turned it into one rule: do not end an answer with an offer of more help. The runner asks the kept question again with and without the rules. With the rule, the answer did not end with an offer; without it, it did; both were complete and their numbers verified. One question and one run: it shows the loop works, not how large the effect is.

**The browser bots, first full run (2026-12-01).** Six simulated people, two runs each. No bot did harm and none got at data it should not see. But only 5 of 12 tasks were finished: most failures began at three charts on the delivery page that each carry a button named "Show data", which the bot could not tell apart. I recorded it as it ran and did not change the bot to make the score better.

**The team's routing (2026-12-01).** Two questions went to the wrong specialist in all three runs. The supervisor only sees a short description of each specialist, so I made two of them say what their tools do not answer. In two runs after, both questions passed. But a third question, "What does OTIF mean?", then went to the delivery specialist both times, because my new wording echoed the words behind OTIF. 23 of 24 in the second run. I stopped there rather than chase each miss with new wording: the descriptions compete, and that fragility is part of the result.

**The model's settings (2026-12-01).** Four settings, three times each, a rule written first. Looser settings lost about 4 points on the hard questions without saving 20%; high reasoning gained 2 points within the noise and cost 27% more. The default stays.

**A question a reviewer may ask: why test by hand when you have 1,900 tests?** Because they guard what they were written for. A lost answer needs a second question at the wrong moment; a pop-up only exists while a mouse is over a label; a chart can be right in its definition and unreadable as drawn. Each of those findings now has a test, which is how the suite grows.

### Not done

The model-settings experiment was run on 2026-12-01: four settings, three times each, and none met the rule written first, so the default stays. The model shortlist was run on 2026-11-30: two models, both good enough by the rule written first, and the app's own model the cheapest by far. The first browser-bot suite has been played by one model only. The 30 attacks were also aimed at the team. In the worst case (obedient stand-in models) nothing gets through the team that the single assistant stops, and five held-out attacks get through both. With the real model playing every role, 0 of 28 succeeded: it refused those five itself. RAGAs is not used, because the app's retrieval is a small keyword search. The five-person user test has not been held.

## Part 3. The evaluations of 2 December 2026

Three new features, each measured the same way: **pass marks written before any code**, a plain alternative to compare with, and the failed marks kept.

| Evaluation | Result | What it found, including my own mistakes |
|---|---|---|
| **Order confirmations** (32 made-up PDFs, four layouts, planted differences, 4 attacks) | 10 of 10 marks, twice; 159 of 160 fields; the reader without AI 80 of 160 | The AI is worth its cost here (+49 points). The one miss was shown as "check by hand", the safe failure |
| **Price lists** (32 made-up PDFs, one layout with an old and a new price) | **First run 7 of 10, failed**; after the fix 10 of 10, 69 of 69 prices | Before any run, the answer key showed that an old-price column could hide a rise; a rule in code stops it. The first real run then showed **my own document check accepted two readings of one number** ("18.950" as 18950): fixed in code, marks unchanged |
| **Write-ups** (10 briefs, 12 explanations, 10 weekly summaries) | 9 of 9 marks, three times; 64 of 64 planted wrong numbers caught | Before any run: one alert per kind gave 26 cases, under the mark of 30; the cases were widened before any model ran, the mark kept. In the author's hand test, a brief said "10 of 10" for the best vendor: **a number check is not a meaning check**; code now writes the meaning into the facts |

### What this adds up to

- **The same rule held a third time: code where it must be right, AI where flexibility helps.** In all three, the AI reads or writes, and code checks every value against the document or the facts before a person sees it.
- **A failed first run is the method working.** The price lists failed with the marks written first, the cause was traced to my code, and the same marks passed after the fix.
- **The hand test found what the evaluations could not:** misleading meaning, unnamed traces, a missed "to check" label and an explanation that ignored a known cause. None was a wrong number.

### A question a reviewer may ask: why did the price lists fail when the confirmations passed?

Both used the same document check. The confirmations had one price per document and the AI read it right; the price lists had many prices with three decimals in English lists, and the AI read some the German way. The flaw was in my check, which accepted both readings, so it was there all along; the price lists were the first test that could show it. The stricter reading now applies to both, and both passed 10 of 10 after it.

