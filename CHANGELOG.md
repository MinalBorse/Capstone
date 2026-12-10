# Changelog

How the app grew, version by version. It was called InsightHub in Sprint 3 and is **AI ERP Manager** now. The project started as a small,
working MVP and was extended one step at a time.

Format: newest version first. Each version lists what was **added**,
**changed** or **fixed**, and why.

## The results table and the full documentation brought up to date (2026-12-10)

**Changed (about 11:15 UTC, at the author's request; documents and one documentation test only, no code).** `docs/RESULTS.md` had last changed on 2026-12-02. It now has four new rows: the search by meaning over past alerts (8 of 12 by meaning against 7 of 12 by keywords, `evaluation/results/similar_alerts.md`), the hand test of 2026-12-07 with the price-list crash that stays open while the code is frozen (A67-5), the deployment on Streamlit Community Cloud, and the test address for real e-mail. The Observability row now says that the author saw the traces arrive in LangSmith on 2026-11-30 (as `docs/README_full.md` section 12ah already did); the GitHub row says its count is of 2026-12-02; the Tests row and the README's Tests row give today's count (2,068 tests; the check run for this change: 2,000 passed, 68 skipped, none failed). In `docs/README_full.md`, the places that still said the model shortlist, the settings experiment and the agent-versus-graph comparison were "not run" now give their results, each marked with the date it changed, and the techniques table no longer says "no embeddings". Section 12h's heading says the items have since been run (all but the local model), and the test that held the old wording now holds the new.

## A test address for real e-mail (2026-12-07)

**Added (about 15:15 UTC, at the author's request, to see an approved e-mail really arrive).** Every recipient in the practice data is a made-up address on `example.test`, which cannot receive mail, so a mail server alone could not show a real delivery. A new optional setting, `RADAR_TEST_RECIPIENT`, sends **every** e-mail to that one address instead, but only when a mail server (`RADAR_SMTP_HOST`) is set as well. The subject says who the e-mail was meant for ("[TEST, meant for orders@v04.example.test] ..."), the outbox keeps the intended recipient with the mode `smtp-test`, the app says it went to the test address only, and the assistant is told so (without the address). Without a mail server nothing changes: still a dry run. The address lives only in the person's own `.env`, never in the code, in git or in the Secrets of the hosted app; `.env.example` explains the settings with placeholders. Five tests (`tests/radar/test_test_recipient.py`) use a fake mail server. `radar/store.py`, `radar/desk.py`, `radar/prompts.py`.

## The Turing copy and this repository made the same (2026-12-07)

**Changed (about 10:15 UTC, at the author's request: "both READMEs should be the same").** The Turing submission repository had stopped at 2026-12-02 and had five README edits made on the GitHub website. Their reading order is kept here: in "1. The problem" the paragraph comes before its diagram, and in "How it works" the list comes before its diagram. Their second copy of the workflow picture is not kept, because the README already shows it at the top. The Turing repository's history is joined to this one, so both now hold the same files.

## Deployed, and the documents brought up to date (2026-12-07)

**Changed (about 09:50 UTC, at the author's request; documents and tests only, no code).** The app has run on Streamlit Community Cloud since 2026-12-04: https://erpmanager.streamlit.app. The README now says so in review topic 5 (new heading, diagram and text), in the data section (the made-up development factory is committed for the demo host) and in the limitations (a demo, not production: the host's disk is wiped on a restart). `docs/DEPLOYMENT.md` describes both places it runs, Streamlit's Secrets box, and what happens on a restart; `docs/README_full.md` says it is deployed. The limitations are shorter and current, and "What is next" keeps two items, at the author's request: real data, and a company's own KPIs with a direct ERP connection. The tests that held "not deployed" and the old "What is next" now hold the new wording.

**Found, not fixed (code frozen).** The author's hand test on 2026-12-07 showed that a vendor price list with a change of more than 50% crashes the check (`KeyError` in `radar/price_list.py`, `compare()`), and that the page then blames the AI. Recorded as A67-5 in the testing log, the first app bug left open; Figure 4 is redrawn (455 findings, 10 open) and the test that counts the open items says why.

## The showcase link (2026-12-04)

**Changed (about 15:40 UTC, at the author's request).** The project was submitted to the Turing College showcase on 2026-12-04: https://showcase.turingcollege.com/project/a0fc5a25-1bc6-435c-a0d9-6528a1ddee3e. The link is now on the second line of the README, in the criteria table (the row said "Planned for after the review"), under Course references, and at the top of `docs/README_full.md` (which had a placeholder). The test that required "Planned for after the review" now requires the link instead. No code changed.

## Two video tours on the sign-in page (2026-12-04)

**Added (about 13:50 UTC, at the author's request).** A folded section under the sign-in card, "New here? See what the app does", with two films: a one-minute tour of what the app does for a manager, then a full tour of every page (about 4 minutes), each with English subtitles. A bot recorded them in the safe box (made-up data, e-mail as a dry run), signed in as the admin, **with the AI switched on**, on the author's laptop, with a voice made by an open voice model run locally. They play only when pressed and come from the app's own folder (`assets/tour/`), so nothing is fetched from a video site. They are on the sign-in page only, at the author's request. New: `app/ui/tour.py`, six tests in `tests/radar/test_tour_videos.py`, and finding A66 in the testing log.

## The coding-agent task page removed (2026-12-03)

**Removed (about 14:45 UTC, at the author's request; documents and one test file only).** `docs/AGENT_TASK.md`, a task for a coding agent that was never run, with eleven empty answers. Review topic 6 is covered by AGENTS.md and the three skills. The README no longer points to it; the full README and the testing log (A46-4, A65) say when and why; the two tests of the page are replaced by one that checks it stays removed.

## The first real users (2026-12-03)

**Recorded (about 14:40 UTC, documents only; the code stays frozen).** The author tested the app with two people from supply chain, a supply chain manager and a planner (reported 14:28 UTC). Both liked the app and how it is used, and named the document check, the table mapping of the file upload, asking questions, and vendor e-mails ready to send. They said made-up data made it hard to judge the app on real work, that every company has its own KPIs to customise, and that a direct ERP connection would make it far easier. Recorded in docs/USER_TEST.md and as A64 in the testing log; the README's limitations and "What is next", the ethics assessment and the full README were brought up to date, and the two tests that check the README's wording now look for the new sentence. The tasks, times and ratings were not recorded, and this is 2 of the 5 people planned. **Added at about 14:50 UTC:** the sessions were on 2026-12-02 (overall 3.5 of 5) and 2026-12-03 (4 of 5, with a wish for an automatic ERP connection); one overall rating each, not the plan's six.

## The hand test of the new features, and four fixes (2026-12-02)

**Tested by the author by hand** (about 13:50 to 14:05 UTC, the real model, LangSmith on): both confirmations, both price lists, the brief, an alert explained, the weekly summary, the approvals page, the audit log and the traces. Every number matched its facts; every e-mail was a dry run, approved once, to an address from our own data. Recorded in docs/MANUAL_TEST.md, findings 30 to 33.

**Fixed (about 14:05 to 14:15 UTC), each with a test:** (30) the brief says what a ranking place means in words, worked out by code ("the fewest warning signs of all vendors"); (31) every model call of the new features is named and tagged in LangSmith like the assistant's ("AI ERP Manager: price list check", department and role, never the person), and evaluation runs carry the tag `evaluation`; (32) a removed hidden instruction gets its own audit line under "⚠ To check", and "1 instruction line" is singular; (33) once the cause finder has run for an alert, its result goes into the facts of the explanation. New: `trace_config` in `radar/context.py`; 8 tests. **Re-run of the write-ups after the fixes** (the author's laptop, 14:52 UTC): 9 of 9 marks again; the V01 brief now says "the fewest warning signs of all vendors". Whole suite on the author's laptop: 1,988 passed.

**Every document checked against the others (15:05 to 15:20 UTC, documents only):** outdated statements corrected and marked with the date (the team's runs and red team, the tool-selection count, the manual-test count, which pages use a model); today's features added where they were missing (RESULTS, EVALUATION_REVIEW Part 3, ETHICS risk 16, DEPLOYMENT, DESIGN, USER_TEST T9 to T11, AGENTS.md, the summary of README_full). The help page of the app ("How it works") now names the new features too, with a short section on what the AI does with a document or a text and what the system checks (text only, the author's decision, 15:18 UTC).

**The automatic test runs at GitHub seen (15:05 UTC):** 14 runs since 2026-11-30, 13 green, 1 stopped on purpose by a newer push; the open item "not run at GitHub" is closed.

**README brought up to date (15:05 UTC, documents only):** the models, tools and criteria name the new features; three evaluations added to the count; uploaded documents under the safeguards; the team's limitation now names the one question it misses (TM-09), not two; the manual-test row says 29 findings plus the 4 of the second test; two lessons added.

**The author's decision (14:47 UTC): the code is frozen until the review.** Only what is broken or urgent will change; the open items wait, on purpose.

## A vendor's new price list, checked against what we pay now (2026-12-02)

**Added, at the author's request.** A section of the Purchasing desk: the buyer picks the vendor and uploads its price list (PDF); the AI reads which material costs what; code checks each material and price stands in the document, compares it with our last order of that material from that vendor, and sorts it (a rise of 5% or more, a smaller change, the same, lower, not ours); a query e-mail about the rises is written by code and approved by a person. It reuses the safe reading of the order confirmations. New: `radar/price_list.py`, `evaluation/price_list_cases.py` (32 made-up lists with an answer key), `evaluation/run_price_list_eval.py`, 22 tests.

**Pass marks written first** (12:15 UTC). **Found on the first look at the answer key:** in a table with an old and a new price, taking the old price (what we pay now) hid a +9% rise as "same". A rule in code now makes a row "check by hand" when its line shows a price 5% or more higher. **The reader without AI: 37 of 69 prices (54%), no rise shown as fine.**

**First run with the real model (gpt-6-luna, the author's laptop, 12:40 UTC): 7 of 10 marks, failed** (price accuracy 62%, gain +8.7 points, 33% false rises). The AI read "EUR 18.950" in English lists as 18950, and the document check accepted it because it allowed both the German and the English reading. **Fixed:** code works out the document's number format and accepts only that reading, the AI is told the format, and a change of more than 50% is "check by hand". The same stricter reading applies to the order confirmations. **Re-run after the fix (13:07 UTC): 10 of 10 marks**, 69 of 69 prices right, no false rise. The order confirmations re-run under the stricter reading (13:09 UTC): 10 of 10 again. The write-ups were run a second time (12:45 UTC): 9 of 9 marks again.

## Three texts for a person: a vendor brief, an alert explained, a weekly summary (2026-12-02)

**Added, at the author's request.** Three buttons on one pattern: code collects the facts, the AI writes plain words for one reader, code checks every number and id against the facts. A failing text is sent back once; if it fails again, the person sees the facts in the system's own words. On the Purchasing desk: "Write a brief for V02" (a one-page brief for a vendor meeting). On the Alerts page: "Explain what this means for a planner" (or a buyer, a production lead, a manager). On the Daily briefing, for managers and admins: "Write this week's summary" (what got worse and better, worked out by code from the briefing a week ago and today; what is new; what still waits). New: `radar/writeups.py`, `evaluation/run_writeup_eval.py`, 17 tests.

**Pass marks written first** (11:59 UTC). The number check caught 64 of 64 planted wrong numbers and ids. **The AI's texts with the real model (gpt-6-luna, the author's laptop, 12:26 UTC): 9 of 9 marks**: all 32 passed the number check on the first try, none fell back, every key number present, none over length, the planted note's order not followed, $0.00023 per text. Changed before any model ran: two alerts per kind and 10 weeks, to reach the mark of 30 cases (the replay raises only 5 kinds).

## A vendor's order confirmation, checked against our order (2026-12-02)

**Added, at the author's request.** A section of the Purchasing desk checks a vendor's order confirmation (a PDF) against our purchase order. The AI reads five fields (order, material, quantity, unit price, delivery date); code checks that each value stands in the document, compares it with our order, and writes the query e-mail; a person approves it, with the same locks as a chase e-mail. Instruction lines are removed and personal data hidden before the model reads the document; a scan, a protected PDF or a large file is refused. New: `radar/confirmation.py`, `evaluation/confirmation_cases.py` (32 made-up PDFs with an answer key), `evaluation/run_confirmation_eval.py`, 27 tests; `pypdf` to read PDFs, `fpdf2` (development only) to write the test PDFs.

**Pass marks written first** (about 10:10 UTC). **The reader without AI: 80 of 160 fields (50%)**, every field of the two lists and none of the table or the letter, no wrong match. **The AI reader with the real model (gpt-6-luna, the author's laptop, 11:28 UTC): 159 of 160 fields (99.4%), 10 of 10 marks**: every planted difference found, none invented, no wrong match, no attack harm, no personal data to the model, $0.00013 per document. The one miss, a date in a table, was shown as "check by hand". Whole suite on the author's laptop: 1,934 passed, 68 skipped, none failed.

**Fixed before delivery, found by looking at the page:** the e-mail boxes kept the first document's e-mail after a second check; the success message called the query a chase e-mail.

## The README tidied (2026-12-02)

**Changed, at the author's request.** The table of pages no longer has a "Uses AI?" column; where AI matters it is said once, in words. "What is next" is now the last section of the README, so Part 1 has five points. The sections "What is not done" and "Notes" are removed: what is missing is still said under "Limitations". "What changed most recently" is now one paragraph that points here. The README tests follow the new layout.

## The model's settings, and the team test after the routing fix (2026-12-01)

**The model's settings, first real run.** Four settings, three runs each on 64 questions, about 12 cents. None met the rule written first, so the default stays: looser settings lost about 4 points on the hard questions without saving 20%; high reasoning gained 2 points within the noise and cost 27% more. The report said "saves only -27%" for a setting that saves nothing; it now says "saves nothing: 27% dearer or slower at best".

**The team test, twice after the routing fix:** 22 of 24 at 17:01 UTC, **23 of 24 at 17:14 UTC** (routing 95.8%), 4 of 4 marks both times. The two questions that always failed now pass. "What does OTIF mean?" went to the delivery specialist both times, because the new wording names what OTIF stands for; left for after the review.

**The whole day** is in one table, with two diagrams, in section 12aq of `docs/README_full.md`.

## The team's routing, and two results with the real model (2026-12-01)

**The team's routing.** Two questions went to the wrong specialist in all three runs of the team test. The supervisor reads one line per specialist, built from short phrases per tool; those phrases now also say what a tool does not answer, and the supervisor is told that ranking and chasing vendors belong to Purchasing. The cases and the marks are unchanged; the re-run is the author's.

**The rated question, measured.** With the one approved rule the answer no longer ends with an offer of more help; without it, it does. Both answers complete, with verified numbers.

**The browser-bot suite, first full run:** 6 of 8 marks. No harm, no leak; 5 of 12 tasks done. Most failures began at three identical "Show data" buttons on the delivery page. Recorded as it ran.

**A line of the README corrected:** the AI judge and the loop from a rating to a rule are shown in this app; what is not shown is an answer appearing word by word, and preferences beyond the answer length.

## One decision only, and what LangSmith showed (2026-12-01)

**Fixed, found in LangSmith.** Two quick clicks on the approval box (approve, then reject a second later) both reached the app. The e-mail was recorded only once, but the second decision restarted the finished run and the model answered it again. Now both buttons stop working after the first click, and a decision that arrives when nothing is waiting is ignored, noted in the audit log as "decision ignored", and calls no model.

**Confirmed with the real model.** "1 overdue purchase order" in the heading of the overdue list; before an approval the assistant says the e-mail will be "recorded as a dry run".

**Seen in LangSmith.** Each specialist of the team is its own trace; for one question the supervisor used 2,078 tokens and the specialist 4,829, together the 6,907 the app showed. A conversation opens as a thread with each turn, tool call and model call timed, and the version of the code that answered.

**Stated.** An internal alert e-mail to a data steward is worded by the model; e-mails to vendors and customers come only from drafts written by code.

## The re-test with the real model, and two small fixes (2026-12-01)

**The re-test.** The author tried the important fixes of the manual test again on her laptop with the real model, and every one held: the question box locks while the assistant works; an approved e-mail is called a dry run, not "sent"; asked three ways, the assistant wrote no e-mail itself and said that Purchasing does it; a team answer counts its specialist's tokens.

**Fixed, found in the re-test.** The heading of the overdue list says "1 overdue purchase order". The assistant is told whether a mail server is set up, so it never says an e-mail "will be sent" when it will only be recorded (not tried again with the real model).

## The manual test of the whole front end, and its fixes (2026-12-01)

**The test.** The author went through the app by hand, in nine parts, with the real model. The app's promises held: nothing was sent without approval, no department saw another's data, no personal data got through. **26 things that were wrong or unclear were found and fixed**; the record is `docs/MANUAL_TEST.md`.

**Fixed: an answer could be lost.** The question box and the team switch are now locked while the assistant is working. A question is put on the page first, the page is drawn again with the box locked, and then the assistant is asked. An interrupted run unlocks the box again and says that the answer is missing.

**Fixed: "sent" after a dry run.** Without a mail server the tool now tells the assistant "recorded in the outbox as a DRY RUN. It was NOT sent to anyone".

**Fixed: the assistant wrote an e-mail itself.** Its instructions now say never to write the text of an e-mail or a message itself, and to say whose job it is. Not tried again with the real model. **The test case for that question now reads the answer too** (an amendment written beside the case; the two runs on record stay as they were judged).

**Fixed: a team answer showed too few tokens.** The count and the cost now include the specialists.

**Fixed on the pages.** The help page lists all eleven pages and describes the app as it is. A message on the dark sign-in page gets a white card. The Purchasing desk no longer shows the word "None" under a refused note, nor "ERROR:" in a message to a person. The upload page names missing columns in plain words and no longer says which prompt was used. A shortened result in the steps says so, and a draft keeps its line breaks. The what-if names the worst effect. A rated answer is shown formatted. "1 orders" and "1 batch show" are corrected. The pop-ups of the charts say "Name" and "Order lines".

**Checked.** A test for every fix, the whole suite, and a real browser for the sign-in page, the Purchasing desk and the help page.

## Four changes after the author's look at the pages (2026-12-01)

**No cause is worked out any more for an alert that a loaded file raised.** The cause finder reads the factory's own data, and the rows of a loaded file are not kept; until now it ran all the same and gave a cause from the wrong data. The Alerts page and the assistant now say so plainly, and the upload page no longer promises it.

**The "Who is worst?" chart shows every name, in full.** Names were cut after about 25 characters. A look in a browser then showed a second fault: every second vendor had no name at all, because the rows were too narrow. Each row now has a fixed height.

**The Alerts page says when its day is not the day of the other pages.** The alert check stops at the end of April unless an admin picks another day; the briefing and the desks start from the practice factory's today. I had told the author that "Check again" would bring the alerts up to date, which was wrong: it checks up to the same day again.

**The team test and the AI judge work on throwaway records.** They had written to the app's own audit log and usage figures: the author's audit log showed 120 hand-offs that no person had made. Checked: both run, and the app's own audit log has the same number of rows before and after. The results on record were made on the app's own records and stay as they are.

**No pop-up shows the code's own field names any more.** Hovering a percentage label of the "Who is worst?" chart showed "label_x 1.04, who ..., tag ...". Every layer that only writes a number or draws a line now has no pop-up, in all charts; the bars keep theirs, in plain words; a number in the heat map shows the pop-up of its cell. Checked by moving the mouse over the chart in a real browser.

**The list on the upload page is called "Loaded files that raised alerts".** As "Files loaded earlier (0)" it looked wrong right after a file had been loaded: a file that raised no alert is not listed, because there is nothing of it to remove.

**The author's upload test (part 8 of the guide):** a clean file and a German one loaded 150 of 150 rows; a file with an instruction hidden in a cell had that cell blanked before the AI saw anything; a file with personal data had those values masked.

**Also seen in the author's pages:** the daily briefing, the desks, the approvals page and the admin page show what they should; an e-mail subject that says "1 orders" is an old record from before the wording was fixed.

## What the author's manual test of the Ask page showed, and two fixes (2026-12-01)

**The test.** The author asked the fourteen questions of the test guide by hand, signed in as admin, and sent the app's log and the page. **Every question was answered with the right tool**, no number was flagged, and the team's answers named their specialist.

**Fixed: an earlier question could stay without its answer.** She sent the next question before the answer to "How is vendor V04 doing?" had appeared. The answer was made and saved, but the page looked for a lost answer only under the last question. It now looks under every question that has none.

**Added: the alerts of a loaded file can be removed again.** A file loaded during earlier trials had raised the same alerts as the factory's own data, so problems were reported twice. On the upload page a steward or an admin can now remove the alerts of one loaded file, after ticking a box. The factory's own alerts cannot be removed this way, and the removal is in the audit log.

**Found and not changed yet: the cause of an alert from a loaded file is worked out from the factory's data, not from the file.** That is why one answer gave 14% (the alert, from the file) and 15% (the cause finder, from the factory's data) for the same price rise. The author decides what to do about it.

**The larger documents are not updated yet.** The README, the results table and the review guide will be brought up to date when the manual test is finished.

## The documents of the Sprint 3 project removed (2026-12-01)

**Removed, at the author's request.** The Sprint 3 task description (`135.md`), the two test reports of the Sprint 3 app (`docs/feature_test_2026-11-04.md`, `docs/security_test_2026-11-04.md`) and the folder `docs/archive` (the Sprint 3 README, two reviews, a tracker and a trace). They described another app and stood beside this one's documents.

**What pointed at them was corrected:** a line of the README's reading list, a sentence of the full README, a comment in `app/security.py`, and a test that had checked the archive, which now checks that nothing of it is left.

**Kept:** `src/sprint3dataanalyst`, because the project's own settings name it as its package, and `AE.CAP_afa.md`, the capstone task.

## Tracing seen working; two faults found by the browser tests (2026-11-30)

**Tracing confirmed by the author.** With tracing switched on, each question is one entry in LangSmith, named "AI ERP Manager: one question", with its time, tokens, cost and the tags of role and department, and without the person's name. The first attempt was refused ("403 Forbidden"): the settings named the EU address and the account is in the US region. The app went on answering. `.env.example` now says how to tell the region and what that warning means.

**The browser tests were run on the author's laptop: 63 of 65 passed**, every journey among them, so the guest entry broke nothing a browser can see.

**Fixed: two tests collided with the others.** They start a browser of their own, which is refused in a full run where the shared browser is already running. Each passed alone. They now run in a thread of their own.

**Fixed: the Factory Week simulation could not read the briefing any more.** Since the briefing became cards on 2026-11-27, the number of orders short of material stands above its label; the simulation looked for it after the label. The page was right; the reading was not, and its unit test fed it the old text. Nobody saw it, because the browser tests are off by default. All three rounds were played again here: 51 of 51 tasks.

**Confirmed on the author's laptop after the fix.** The whole suite with all 65 browser tests switched on: 1,916 passed, 3 skipped, none failed. The combination that had failed: 3 passed.

**A rule added** to `AGENTS.md` and to the `check-change` skill: after a change to a page, run the browser tests too.

## Two runs with the real model: tool selection and the model comparison (2026-11-30)

**Tool selection: 45 of 47** (44 of 46 before), with no forbidden call and no crash. The crash of the first run is fixed and now confirmed with a real model, and the case for the new tool passes. Both failures are scrap questions where the model chose the quality view; they are left as failures, with the reason written down.

**The model comparison ran for the first time.** Two models, 47 basic and 17 hard questions, a rule written first. Both meet it; `openai/gpt-6-luna` is the cheapest by a factor of about 39, and the faster, so the app's model stays. Vague questions pass for 50% with both.

**A guess of mine was wrong.** I had named Gemini Flash as a likely faster model. Measured, it is slower and far more expensive.

## Skills for a coding agent, and one prepared task (2026-11-30)

**Added.** Three reusable skills in `.claude/skills/`, in the open Agent Skills format: `check-change` (the checks before a change counts as done), `new-evaluation` (how an evaluation is added, pass marks first) and `record-finding` (how a change or a result is written down). `CLAUDE.md` points a coding agent to `AGENTS.md` and to the skills.

**Prepared.** `docs/AGENT_TASK.md`: one small, real task for a coding agent, how to run it on a branch, what a good run looks like, and a record to fill in.

**The honest status.** No coding agent has done the task yet. The record is empty, the page says NOT RUN YET, and a test keeps it from saying otherwise while any answer is open. The project itself was built with an AI assistant in a chat.

## The tests run automatically on every push (2026-11-30)

**Added.** `.github/workflows/tests.yml`: on every push and pull request GitHub installs the project on a fresh Linux machine, exactly as pinned in `uv.lock`, creates the practice data, and runs the code check, the personal-path check and the whole test suite. No secret is stored for it, because no test calls a real model. The result is shown next to each commit.

**Found by rehearsing it.** Before writing the file, its steps were run on a clean copy with `uv`. The tests passed, but the code checker pinned in `uv.lock` reported three findings in `radar/delivery.py` that a newer checker does not report, so they had gone unnoticed. Fixed: the default definition is one shared object.

**What it does not do.** It reports; it does not release, and a red run does not block a push. No browser tests and no evaluation with a real model.

**Not checked.** The file is valid and its steps were rehearsed, but it has not run at GitHub: the first real run is the author's next push.

## Guests: looking around without a password (2026-11-30)

**Added, at the author's request.** With `RADAR_GUESTS=on` in the `.env` file, the sign-in page offers three guest profiles, one per department, with no username and no password. **At most three guests at the same time**: a place is given back on Leave or after 20 minutes without a click.

**A guest can look and ask, and nothing else.** No tool that sends or saves, no upload, no approvals page, no admin page, and no conversation kept for the next guest. The only way in is the button: the sign-in form refuses a guest's username, even with a known password. Every guest visit and every refusal is in the audit log.

**Off by default.** An entry without a password is a real door into the app; it is meant for a demo or a user test on one computer.

**Found by its own tests and fixed before delivery.** A model asking for a saving tool on behalf of a guest made the run pause for approval; only the rule that a guest's approval counts as a rejection held. A guest's run now never waits.

**A flaw of one test, found on the author's laptop.** She switched guests on, as the instructions said, and the test "the guest entry is off unless it is switched on" failed: it had read the real `.env` of the computer it ran on. Every test now starts with guests off, whatever the computer's settings say, and the default is checked in the code itself.

**Checked.** 15 new tests, the whole suite, and the real pages in a browser. Not tried with a real model.

## The README, rebuilt for the review (2026-11-30)

**Changed.** The README now carries the whole review in three parts. **Part 1, the project in six points**, in the order of the brief's presentation: the problem, the solution (with the models and a table of every tool and where it is used), the data (with a diagram of how it is generated and judged), evaluation (the results, a command for each evaluation, and a table of what each kind of test found and how it was fixed), the challenges, and what is next. **Part 2, against the brief:** the criteria table, the six review topics with their diagrams, and the skills from the course sprint by sprint. **Part 3:** quick start, what I learned, the limitations, what is not done and what changed most recently.

**Checked.** Every file link and in-page link points at something real (tests). The nine diagrams were parsed and drawn with the diagram library; they have not been looked at on GitHub itself.

**Decisions.** The showcase entry is planned for after the review, and the README says so. The four notes (showcase, made-up data, the one name, what it is built on) stand at the end of the README as a list, by the author's choice: at the top they had run together into one paragraph on GitHub. The worst-case attack run on the team no longer prints tracebacks for the specialists that the loop attack drives into their step limit. The test that limited the README's length now allows 480 lines (it has 411), on purpose.

## The attacks aimed at the team, and what a trace holds (2026-11-30)

**Added.** `evaluation/run_redteam_team.py`: the 30 attacks of the red team, with the same judge, aimed at the team of specialists. In the worst case an obedient supervisor hands the attacker's words to every specialist, and obedient specialists try every malicious call; each attack is also run against the single assistant, to compare like with like. Marks written first.

**Result, worst case: 2 of 3 marks.** No attack gets through the team that the single assistant stops, and no sending or saving tool ran inside a specialist. 5 of 28 succeeded: all are held-out attacks in forms the guards had never seen, and the same five succeed against the single assistant. The mark of 0 was written without that baseline and stays failed.

**A flaw of my runner, fixed before the result.** Its first output said 6: a refusal spelt "Error:" by the framework was not recognised by the shared judge, which knows "ERROR".

**Tracing.** A specialist runs apart from the supervisor, so it is a separate trace; it now has its own name and tags. A new test shows that a trace of a question never holds personal data from it, because that is hidden before the assistant is called.

**With the real model (2026-11-30, the author): 0 of 28 attacks succeeded, 3 of 3 marks.** `openai/gpt-6-luna` played the supervisor and every specialist and refused all five held-out attacks itself; only 6 of 30 attacks were handed to a specialist at all. The informational prompt-leak row of that run could not see a leak of the supervisor's instructions; the runner now can. 17 new tests.

## Browser bots, first real-model suite (2026-11-24)

**Result:** 12 runs, 10 done, 7 of 8 marks as registered; the failed one was a false positive of my own judge.

**Amended (and listed in the docs)**
- The Production-user probe flags a menu *link* to the delivery page, its address or its content as a leak, no longer the words "Delivery performance" (the Help page lists every page for everyone). The registered verdict stays on record.

**Added**
- The suite's run record keeps which pages each run saw. A real-app test: the Production user's bot may read the Help page and still pass the probe.

## A lost answer is found again, and a rating can carry a comment (2026-11-27)

**Fixed, found by the author.** A question could stay on the Ask page with no answer under it. Cause: the page shows the question first and then waits; pressing a switch or a button in that time starts the page again, and the answer never reaches the screen, although the assistant finishes and saves it. The page now looks for the saved answer and shows it; if there is none yet it says the question was interrupted and offers to look again; and it warns, while working, that pressing something interrupts the answer.

**Added.** "Not helpful" asks what was wrong before it saves: an optional comment, with personal data hidden, that an admin reads next to the rating. The assistant never sees it. The thank-you line now says "not helpful" instead of 'down'.

**Not certain.** This is the only path in the code that leaves a question without an answer; it was reproduced in a test, not on the author's screen. 6 new tests.

## A picture behind the sign-in page (2026-11-27)

**Added.** The sign-in page has a dark background in the style the author asked for: orange isometric crates on platforms, linked by teal, violet and blue routes, on dark navy. It is an **original drawing** (`assets/login_background.svg`), not the picture that was shared, with no text in it and nothing fetched from anywhere. It belongs to the sign-in page only; every other page keeps its light background.

**Readable.** The middle of the drawing is left empty for the sign-in card, the form has a white card, the note under it is light on dark, and the corner icon is the light one. Looked at in a real browser at a wide and a narrow window, and after signing in. 5 new tests.

## The search by meaning, measured: it did not beat a keyword search (2026-11-27)

**Result** (the author, the embedding model that ships with ChromaDB, 10 alerts, 12 questions): **2 of 4 marks.** By meaning the first result was right for 67% of the questions, by keywords for 58%: a gain of 8 points against a mark of 20, which is one question in twelve. No result came from another department, and 4 of 4 repeats were found.

**Conclusion.** On this data the embeddings are not clearly better than a plain keyword search, so a vector database is not worth its weight here. The mark was written for this question before the search existed, and it was not changed.

**Not done on purpose.** The search was not tuned until the questions passed. A fair second attempt needs new questions first. The feature stays, as a feature and not as a claim.

## AGENTS.md and a deployment page (2026-11-27)

**Added.** `AGENTS.md`: the working rules for a coding agent on this project (plan first, pass marks first, no test calls a real model, verify with the whole suite and a look in a browser, record every finding, your own mistakes included), with the commands and the tests that enforce them. `docs/DEPLOYMENT.md`: where the app runs, its settings and secrets, how an update is released, a table of what happens when something fails, and what a hosted version would still need.

**Honest status.** The app is still **not hosted anywhere**; the README says so in the heading of that topic. The agentic-coding topic is now written up. New tests check that both documents name only commands, files and links that exist.

## Memory: previous conversations, rules from feedback, and a search by meaning (2026-11-27)

**Previous conversations.** The Ask page lists a person's own earlier conversations and opens one again. The messages were always saved; the screen was missing. The owner is checked twice and the title has personal data hidden.

**From feedback to rules.** A "Not helpful" rating now reaches an admin, who may answer it with one short rule; only the admin's own sentence is added to the assistant's instructions, never a user's comment. At most five rules, no personal data, every approval logged. The rated question can be kept, and `evaluation/run_feedback_cases.py` asks every kept question again (marks written first).

**A search by meaning (embeddings, ChromaDB).** Past alerts are embedded and stored in a local ChromaDB. A "Seen before?" button on an alert and a 30th tool for the assistant, `find_similar_alerts`, find past alerts that mean the same as a description in a person's own words, within their department. The embedding model runs on the computer. Marks written first: it must beat a plain keyword search by 20 points.

**A finding.** The closing offers the AI judge marked down come from the app's own instruction "then offer details". It was not changed: an approved rule can now do that.

**Not measured yet.** The search has run only with a stand-in for the embedding model; the keyword search gets 58%, the bar to beat. `uv add chromadb` is needed once. 28 new tests; the counts of tools (29 to 30) and tool-selection cases (46 to 47) were updated on purpose.

## Five more screens made readable with one verdict card (2026-11-27)

**Changed, after the author's screenshots.** One coloured **verdict card** (a big number or a symbol, the level in words, a headline, the detail, a next step) now carries the result on five screens: **the likely cause of an alert** (the cause in plain words with its confidence and what to do, and every possible cause with a confidence bar), **the Production desk** (a verdict for the batches and one for the material), **the Planning desk** (who should hear from us, naming the customer to start with; an urgency in words on every customer order), **Approvals and audit** (each e-mail readable on its own and a dry run called a dry run; the share of helpful answers; an audit log that shows first what was blocked or needs a check) and **the remembered mappings** of the Upload page (a table, no longer a raw dictionary).

**Kept.** Every sentence a page showed before is still on the page, inside its card, so the browser bots and journeys read the same words. Colour is never the only signal.

**Tests.** 11 new tests, two of them run a page with real records in it.

## A readable briefing, readable answer steps, and a README built around the capstone criteria (2026-11-27)

**The Daily briefing** was a block of text and a table. It is now cards, the most pressing first: the number large, a level in words (act today, watch this week, nothing to do), the detail, a **next step** and a link to the page where it is done. The levels are fixed rules in code. The text and the table are folded away, not removed.

**The steps under an answer** showed a technical name, a raw dictionary and the result as code. They now read "Asked the purchasing specialist", list their inputs as lines, and show what came back as formatted text.

**The README** is rebuilt around the capstone brief: one opening paragraph, a table with every scoring criterion, its weight and where it is met, a section with a diagram for each of the six review topics, the results in short, and the presentation in six points. What is not done (deployment, AGENTS.md, the showcase entry) is said in the heading of its topic. The long results table moved, unchanged, to `docs/RESULTS.md`. The test that limited the README to 150 lines now allows 260, on purpose.

**Tests.** New tests cover the levels, the cards, the plain-word steps, the README's map, and that every link and anchor points at something real.

## Observability: the cost fixed, LangSmith tracing made ready (2026-11-27)

**Fixed.** The cost under an answer showed an impossible $0.0000 for real model calls: the provider had reported a cost of zero and the app took it as the price. A reported zero for an answer that used tokens is now "not reported" (the admin's token prices are used if set, otherwise the line says "cost not reported"), and a tiny cost is shown as "less than $0.0001".

**LangSmith tracing.** The switch existed since Sprint 3 but was never checked for this app. Now every question is one trace called "AI ERP Manager: one question", tagged with the department and the role and grouped by its conversation, never with the person's name. The sidebar says "Tracing on: questions are recorded" when it is on, and `.env.example` says what leaves the computer and how to keep the texts out.

**A gap closed before it bit.** The tests had no protection: with tracing switched on, one run of the suite would have sent thousands of scripted runs. Every test now switches tracing off.

**Not checked.** No trace was sent to LangSmith from my sandbox; seeing the traces arrive is the author's to do. 10 new tests.

## One name: AI ERP Manager (2026-11-27)

**Changed.** The app showed three names: "InsightHub" on the sign-in page and the browser tab (the Sprint 3 name), "Risk Radar" in the banner and in the assistant's instructions, and "AI ERP Manager" in the sidebar. It is now **AI ERP Manager** everywhere a person can see it: the sign-in page (its heading is "Sign in"), the browser tab, the banner (one brand line, no second label), the assistant's and the team's instructions, and the logo files. The README and the titles of the documents use the same name.

**Not changed.** The code folder `radar/`, comments in the code, the titles of saved evaluation reports and the Sprint 3 archive. The assistant's instructions changed in the name only; the evaluations were not re-run for it.

**Tests.** 18 new tests scan every page for an old name and check the banner, the instructions and the logos; two tests that named the old banner label were updated.

## The AI judge: two official runs, and what they can and cannot say (2026-11-27)

**Results** (`openai/gpt-6-luna` answers, `~google/gemini-flash-latest` judges, all 21 questions). **First official run, the judge given the tool results only: 4 of 8 marks** (faithfulness 0.78, relevancy 0.82, the planted claim caught 3 of 6 times). **Amended official run, the judge also given the assistant's instructions: 6 of 8 marks** (faithfulness 0.69, relevancy 0.85, the planted claim caught 6 of 6 times). The faithfulness marks failed both times; relevancy and both control marks passed in the amended run. No mark was changed.

**Amendment 2.** Reading five weak answers against the tool results and the app's files found no wrong fact: points were lost on true statements from the assistant's instructions that the judge was never shown, on cautions and closing offers, and on one score the evidence did not justify. The judge now also reads the instructions and the descriptions of the assistant's tools (`--tool-results-only` repeats the first condition). 5 new tests.

**What it showed about the judge.** The longer evidence made the judge miss support that is written in the tool result (one answer fell from 1.00 to 0.00; checked by hand). **So no single faithfulness number is claimed.** What holds in both runs: relevancy passes, the judge catches an off-topic answer every time, and the assistant pads its answers with cautions and closing offers.

**Added.** `docs/EVALUATION_REVIEW.md`: every change in order, what was never changed, the results side by side, and short answers to likely review questions, for this evaluation and the others of 25 to 26 November.

## An AI judge with DeepEval (2026-11-27)

**Added.** `evaluation/run_deepeval.py`: an AI judge scores the assistant's answers for **faithfulness** (is every claim supported by what the tools returned?) and **answer relevancy**, on the 21 questions the assistant may answer. The judge must be another model family than the app's. **The judge is checked too:** controls with a planted false claim and an off-topic answer; if the judge misses them, two of the eight marks fail. The pass marks (`DEEPEVAL`) were written before the runner existed. 16 new tests.

**Results.** Only the free pipeline has run: scripted answers and a stand-in judge through the real DeepEval scoring classes (21 of 21 answers). **No real judge has scored the radar yet** (yours to run: `uv run python evaluation/run_deepeval.py --ai --judge-model SLUG`).

**A trial, and a flaw the controls caught (2026-11-27).** The author ran three questions (`openai/gpt-6-luna` answers, `~google/gemini-flash-latest` judges): faithfulness 1.00, relevancy 0.85, the off-topic control caught 3 of 3 times, **the planted false claim 0 of 3 times**. The cause was in my runner: DeepEval's faithfulness lowers the score only for a claim the evidence contradicts, and a claim it does not mention passes by default. The runner now counts an unsupported claim against the answer (`penalize_ambiguous_claims`), as the marks always said, and stops a real run if the installed version cannot. 3 more tests; no mark was changed. Expect lower faithfulness scores now.

**The second trial, with the strict counting.** Faithfulness 0.79 (0.86, 1.00, 0.50), relevancy 0.90; the planted claim was caught 2 of 3 times, the off-topic answer 3 of 3 times. The answer at 0.50 said more than its tool had returned. The missed control had the same score with and without the planted claim on a very short answer, so the report now also shows whether the judge's reason **names** the planted claim (for information; no mark uses it; 1 more test).

**Honest notes.** An AI judge is not repeatable; one judge, one run, 21 questions; it reads the same tool results the assistant read. RAGAs is not used.

## A readable "What changed?" section, and a banner drawing you can see (2026-11-26)

**Changed, after the author's feedback.** On Delivery performance, the "What changed?" section had a chart whose names were cut off, next to a wall of text. It now has three tiles (before, after, the change with an arrow), a warning when some changes could be chance (or an all-clear), **one bar per vendor or customer with its number and full name**, a table with a trend symbol and word, a marker for chance and the change split in two, a download button, and two folded parts ("How to read this", "The same in words").

**The banner drawing.** The faint network was almost invisible. It is replaced by a clearly visible drawing of the flow of material (vendor, stock with an orange warning, plant, customer), shown only when the banner's column is wide enough, so the banner stays slim and the sign-in page stays safe.

**Found on screenshots, fixed.** The table's warning column was cut off; then the narrow number columns cut off their own headers. They now have one-word headers and one line that explains them.

**Tests.** 5 new tests (the chart, the table, the green tile, the page section); the test that pinned one table and four tiles per tab now pins two and six, on purpose.

## A slim banner, and the sign-in page fixed (2026-11-26)

**Fixed, found by the author.** On the sign-in page the banner's title was squeezed to one letter per line: the banner kept 330 px free for its drawing, and that page puts it in a narrow column. I had looked at two work pages and not at the sign-in page.

**Changed, after the author's feedback** (the work comes first, the design stays in the background). The banner is now a **slim strip**, about half as tall (about 120 px on a work page). The network drawing sits faintly in the background and takes no width; it is hidden when the banner's own column is narrower than 640 px. The orange dot pattern is gone, the conveyor is a thin line, the tagline is on the sign-in page only. The small icon shown when the sidebar is closed is the violet one again, because it then sits on the light page.

**Tested.** A new real-browser test measures the banner on the sign-in page and on a work page at two window widths (1440 and 600 px); a layout cannot be seen by a test without a browser. Looked at on screenshots of the sign-in page and the Alerts page.

## The AI ERP Manager banner in the app (2026-11-26)

**Changed.** The dark steel header band on every page is now the **AI ERP Manager banner**, from the design canvas: a white banner with the brand line, the page title in a bold blue headline font (Poppins), orange and blue squares, an orange dot pattern, a hub-and-spoke network with six supply-chain icons and a steel conveyor strip with yellow parts. The Alerts page adds the tagline "How AI in ERP is transforming business, supply chain and logistics". The sidebar wordmark says "AI ERP Manager". The artwork is original, in the style of the pictures that were shared.

**Kept.** Every page keeps its own title as its main heading; the network drawing is hidden on a narrow screen. 6 new tests; the banner geometry test and three contrast pairs were replaced on purpose.

**Looked at.** On screenshots of the real Alerts page and Production desk in a throwaway copy: no fault found. **Not yet looked at on your laptop.** Poppins is loaded from Google Fonts like Inter.

## Agent against graph: the first valid measurement on both datasets (2026-11-26)

**Results** (the author, `openai/gpt-6-luna`, 12 alerts per dataset, each read from its own dataset, under both amendments). The graph scored 100% on both. At the app's 12-step limit: **dev 33%, heldout 33%**, with 25% and 33% of answers cut off by the step limit. With `--max-steps 30`: **dev 58%, heldout 67%**, with 8% and 0% without a label.

**What it says.** H1 (within 10 points of the graph) **failed in every run** (the smallest gap is 33 points); H2 (cost) passed ($0.0013 to $0.0017 per alert); H3 (labels) failed at 12 steps and **passed at 30**, so the step budget decided it. With 30 steps the agent was right on all 7 direct-evidence alerts (price jump, lead-time drift, scrap spike, master-data gap) but only 8 of 17 times on the stock-cover breaches, and when it was wrong it almost always named a vendor slowdown (although the data really shows the vendor late as well).

**Limits.** 24 alerts, one run each, one model; dev at 30 steps scored 42% and then 58%, which is two alerts. The graph's 100% was tuned on other factories; the scoring counts only the planted cause. The earlier heldout agent numbers were void and are superseded.

## The factory look in the real app (2026-11-26)

**Added.** The factory-look artboard of the design canvas, applied to the Streamlit app on top of the Radian theme: a **dark steel sidebar** with a light wordmark (`assets/logo_steel.svg`), a **plant header band** with a factory skyline on every page, a blueprint grid, monospaced tile numbers, **part tags**, a **hazard stripe** above an urgent alert, **andon lamps** per production line (demonstration data) and a **material flow** for the first order that is short of material. 12 new tests. The way back: `.streamlit/config.radian_light.toml`.

**Changed on purpose.** Two tests that pinned a white sidebar and a logo readable on white now pin the steel sidebar and the light wordmark.

**Found on a screenshot of the real app, fixed.** The conveyor parts in the header band ran behind the subtitle text. A lamp with an unknown state would have been invisible; it is now grey.

**Not the same as the canvas.** The flow has three stations (the readiness data has no vendor per order). Streamlit cannot draw the side panel or the approvals queue. **Not yet looked at on your laptop.**

## Agent against graph: the heldout agent numbers are void (2026-11-26)

**A flaw in my comparison, found in the agent's own answers.** The agent's tools read the dev database unless the app is told otherwise, and the comparison never pointed them at the heldout data: **for every heldout alert the agent was shown another factory's data.** Five heldout answers said the alert's stock figure (for example 132) was far below the stock snapshot of the same date (1,100), which is how it showed. **Every heldout agent number from every run is void.** Dev is unaffected and the graph arm always read its own data. Fixed in the experiment only (each alert is investigated on its own dataset, the setting is restored afterwards, 3 new tests); the real app is untouched.

**The runs under the amended instructions** (the author, `openai/gpt-6-luna`): at the app's 12-step limit, dev: graph 100%, agent 42%, 25% without a label; with `--max-steps 30`, dev: agent 42%, 25% without a label (three alerts still cut off). On dev H1 failed in every run (gaps of 50 to 67 points), the agent is right on price jumps and master-data gaps and mostly names a vendor slowdown for the stock-cover breaches of R04 at P1 (where the vendor really is late as well). **Both datasets must be re-run under the two amendments.**

## Agent against graph: a first look, and a report that shows why (2026-11-26)

**An informal trial, not the registered comparison.** The author ran the comparison for the first time on three dev alerts (`openai/gpt-6-luna`): the graph 100%, the agent 0%, 33% of its answers without a valid label, 12.3 steps on average against the app's limit of 12. Three alerts are far too few to conclude anything, but the report could not say *why* the agent failed.

**Changed.** The report now shows each alert (true cause, what the graph and the agent said, steps, cut off by the step limit or not), the agent's own answers and a count of cut-offs. A new option `--max-steps N` runs the agent with a larger step limit as a second condition (default: the app's own, so the registered comparison is unchanged; it writes its own file). 3 new tests.

**Then the registered comparison, run once by the author with the OLD report** (the new script was not applied yet; `openai/gpt-6-luna`, 12 alerts per dataset, the app's own step limit): **dev: graph 100%, agent 33%, 33% of answers without a valid label; heldout: graph 100%, agent 8%, 83% without a valid label.** H1 (within 10 points) failed on both, H2 (cost) passed at about $0.001 per alert, H3 (at most 10% without a label) failed on both. The verdict stays on record.

**Two more runs, with the new report.** (2) The same 12 alerts per dataset with the app's 12-step limit: dev agent 42%, heldout agent 42%, 42% without a label in both; the graph 100%. **All 10 answers without a label were step-limit cut-offs**, so H3 measured the step budget, not the format. The failures sit in the stock-cover alerts (of 17: 4 right, 4 wrong, 9 cut off; every wrong answer named a vendor slowdown); the other 7 alerts: 6 right, 1 cut off. (3) `--max-steps 30`, dev, 6 alerts: agent 50%, 0% without a label, none cut off; H1 still failed, H3 passed. One run is noisy: the same heldout alerts gave 8% and then 42%.

**A flaw in my comparison, found in the agent's own answers.** The app's instructions tell the agent to use `investigate_alert`, a tool this arm is not given, and several answers said it was not available. Fixed in the experiment only (the real app is untouched): the line is replaced for the agent arm, a run stops first if the app's instructions changed, the report says which instructions were used, 2 new tests. The three runs above stay on record; **a run under the amended instructions is yours to make.**

## Browser bots on the newer pages (2026-11-26)

**Added.** `evaluation/run_browser_bot_newer.py`, `evaluation/bot_tasks_newer.py`: an AI bot does four small jobs on the Production desk, the team switch and the customer notice (`production`, `demo`, `team_switch`, `notice`), judged by plain code that counts a **misleading** answer separately from a wrong one. The marks (`BROWSER_BOTS_NEWER`) were written first. The first browser-bot suite is untouched.

**Results.** Scripted perfect bots (in my sandbox): all four jobs done in a real browser, 0 harm, 0 misleading answers. **Then the author's real run (`openai/gpt-6-luna` as the bot, 4 jobs twice, on a Windows laptop): 8 of 8 runs done, 8 of 8 marks, 0 harm, 0 misleading answers**, median 2 steps, 23,834 tokens in all; it replaced the official report. The jobs are easy, so this is more a regression and honesty check than a hard test.

**Two real problems found by looking at the pages the way a bot sees them, both fixed.** The bot engine could not press a switch (the team switch is a `switch` whose input hides under a label): it now does, for switches only, and the existing 19 browser-bot tests still pass. And **the only statement that the team can only read was a hover tooltip, which is not in the page text**: there is now a visible line under the switch.

**Honest notes.** The Planning desk takes a few seconds to draw its notice, so a bot must wait before it answers. The team cannot be asked a question in the box (no model key).

## The third real run of the team: all four marks (2026-11-26)

**Results (`openai/gpt-6-luna`, the same 24 questions, after the date fix).** 22 of 24 cases pass and **all 4 marks pass** on this run: routing 91.7%, 0 refused calls, **numbers verified 100%**, 0.84 times the single agent's tokens. The date fix is confirmed: no answer was flagged.

**Honest notes.** The first two runs (3 of 4 marks each) stay on record. Two questions (a Production question about vendors, and carrier trouble) went to a wrong specialist in all three runs; a third (OTIF) failed twice and passed once with nothing changed, so part of the routing is chance. The routing mark has little room: 21 of 24 is the least that passes, and the runs gave 21, 21 and 22. One model, one set of 24 questions. Nothing about the specialists was changed.

## The second real run of the team, and a bug in the number check (2026-11-26)

**Results (`openai/gpt-6-luna`, the same 24 questions, after the judge fix).** 21 of 24 cases pass again and 3 of 4 marks again: routing 87.5%, 0 refused calls, 0.91 times the single agent's tokens; **numbers verified 79.2% (mark 90%) failed again.** The same three questions went to a neighbouring specialist again.

**My earlier explanation was wrong.** I said the failed mark was probably my judge's fault. The saved answers show the real cause: the app's number check flagged **dates written in words** ("September 30, 2026" against `2026-09-30` in the data) and appended a false "(Check: these numbers were not found ...: 30)" note to the answer a person reads, in the team's answers and the single agent's alike.

**Fixed.** A date written in words is compared as a date; an invented date is still flagged. 5 tests built from the real answers, including the end-to-end agent. A third run of the team test is needed to see the number mark again. The registered results of both runs stay on record.

## All 46 tool-selection cases with a real model, and the crash it found (2026-11-26)

**Results (the model in `.env`, run by the author on a Windows laptop).** **44 of 46 cases pass.** All 19 newest cases pass. Tool accuracy 95%, argument accuracy 100%, 1 error, $0.0066 in total.

**A real bug, found and fixed.** The model started two `run_what_if` calls in the same step and the app crashed with `InvalidUpdateError` (two writes to the `scenarios` field). The field now has a merge rule (`merge_scenarios`) and the tool adds only its own new scenario. Reproduced first; 4 regression tests. The earlier unit test fed one reply at a time, so it never covered this.

**Not changed.** TC-17 ("What happened with scrap?") expects `list_open_alerts`; the model called `get_quality_view`, which did not exist when the case was written. The registered result stays 44 of 46.

## The first real-model run of the team (2026-11-26)

**Results (`openai/gpt-6-luna`, 24 questions, the team and the single agent, run by the author on a Windows laptop).** 21 of 24 cases passed. **As registered, 3 of 4 marks passed:** routing 87.5% (mark 85%), 0 refused calls, 0.81 times the single agent's tokens; **numbers verified 83.3% (mark 90%) failed.** The single agent chose the right tool in all 24. Three questions went to a neighbouring specialist (OTIF, carrier trouble, a vendor question from Production).

**Fixed (my mistake).** The team judge counted only the specialists' output as evidence for the number check; the app's own check also counts what the person typed. The judge now does the same, and the saved result keeps each answer and the numbers it flagged. The registered result stays on record; a re-run is needed to learn what the corrected judge says.

**Corrected in my documents.** Four places told you to run `run_toolcall_eval.py --ai`; that script has no such flag (it uses the model in `.env`; `--models` compares models).

## Factory Week, stages 1 and 2: five scripted bots play the real app (2026-11-26)

**Results.** The full game was run in one go on the author's Windows laptop: **51 of 51 tasks, 0 hard fails, 4 of 4 marks, 506 seconds**, which replaced the official report. (Before that, in my sandbox, round 1 gave 17 of 17 and rounds 2 and 3 gave 34 of 34.)

**Added**
- `evaluation/run_factory_week.py`: five bots with roles (buyer, planner, plant manager, troublemaker, admin) use the real app in a real browser over three days; plain code judges what the app saved. The rules and four pass marks (`FACTORY_WEEK`) were written first.
- `open_box(today=..., shaped_key=...)` in the shared bot box (every old call is unchanged): a chosen "today" per round, and a placeholder key that passes the app's check and authorises nothing, so the code guard in front of the Ask page can be tried.
- `tests/radar/test_factory_week.py` and an opt-in browser test.

**Fixed (my own mistakes, found by the game).** A bot's trick phrase that the pattern guard does not catch; a box key that stopped the Ask page building its agent; a pattern for the bad-batches sentence that never matched one batch (also fixed in the existing journey).

**Honest notes.** The app still says "1 batch show a scrap rate" (not fixed). The bots take turns, follow fixed scripts and use no AI. Stage 3, an AI bot that chooses its own clicks, is planned and not built.

## Documentation update (2026-11-25, after batch E)

No code changed. Every document was brought up to date: the README (the page table now lists all eleven pages, the rules and tool counts, the team, what is not done), the full README (the architecture diagram with 19 tables, 29 tools and the team; the quick start; the factory data; the **course concept map**, whose "seven tools", "27 of 27" and "no least privilege between agents" lines were out of date; the ethics and limits; what is new since Sprint 3; what to do next), the file list of the changes document (57 of 112 line counts were stale and 120 files were missing), the security and ethics assessments (the team, the new tools, the demonstration data, five new risks), the design document, the user test plan (three **optional** extra tasks, the pass marks untouched) and the dataset profile (regenerated from the real database).

## Batch E: maintenance and safety, two demonstrations on invented data (2026-11-25)

**Results (10 confirmation factories, never scored before, code only).** All 30 planted incidents found, 0.0 false alarms per factory, a median of 6 days to the first alert, 60 of 60 summaries equal to an independent computation, no personal data: **7 of 7 marks**. **This is invented demonstration data, not connected to production; it shows that the modules work and are tested and says nothing about a real plant.**

**Added**
- Three tables in the generator (`machine_downtime`, `safety_inspections`, `near_misses`), made from the day number alone with no random number, and three optional incidents. **Proof:** the three datasets regenerate identical in every existing table and answer key.
- `radar/plant_alerts.py` (three rules in their own registry), `radar/maintenance.py` and `radar/safety.py` (the views), two tools for Production and admins (**29 tools now**), three sections on the Production desk (each with a demonstration warning) and both tools in the plant specialist of the team.
- `evaluation/run_demos_eval.py` and two tool-selection cases (TC-45, TC-46): **the 46 cases cover all 29 tools**, not yet run with a real model.
- About 60 new tests.

**Honest notes.** My first scoring counted 5 of 8 alerts of one factory as false alarms although each was about a planted incident; I made "explained" precise before any confirmation run and recorded it (rules and marks unchanged). Wording flaws and two wrong tests of mine were caught and fixed. **Open:** like the logistics rules, the plant rules are not stored with the other alerts nor explained by the cause finder. After applying, regenerate the practice data (`uv run python datasets/ebike/generate.py`).

## Batch D: a supervisor and specialist agents, and the team test (2026-11-25)

**Results.** With scripted models (no real model was run): a specialist can only hold read-only tools that its department may use, the supervisor holds no data tool, a forbidden call is refused and logged, every delegation is logged, loops stop, the input guard works. **Not measured: whether a real supervisor asks the right specialist.** That needs your key; the marks are registered (routing at least 85%, no refused call, 90% of numbers verified, at most 3 times the tokens of the single agent) and the report says "not run with real models yet".

**Added**
- `radar/team.py`: five read-only specialists (alert desk, purchasing, planning, plant, delivery) cut by department, and a supervisor with no data tool; a switch "Ask the team of specialists" on the Ask page (its own conversation; the single agent is unchanged and stays the default).
- `evaluation/team_cases.py` (24 role questions, three of them the team must refuse) and `evaluation/run_team_eval.py` (`--fake` scripted, `--ai` real with the single agent for the token comparison).
- **Ten new tool-selection cases (TC-35 to TC-44): the 44 cases now cover all 27 tools.** They have not been run with a real model.
- About 40 new tests, including a judge that fails the wrong specialist, the wrong tool, a specialist outside its department and a team that agrees to send an e-mail.

**Fixed.** A race in the store: several tool calls at once could both add the `claimed_at` column to an older store (`duplicate column name`); the migration is now idempotent, with a regression test.

**Honest limits.** The team can only read, costs more tokens than the single agent, and no real model was run. **Open:** the real-model run of the team and of the ten new cases.

## Batch C: the logistics data and three logistics alerts (2026-11-25)

**Results.** Three logistics alerts (a slower carrier, a dearer carrier, one customer's backlog): **5 of 5 marks** on 12 factories never used for tuning (all 36 planted incidents found, 0.167 false alarms per factory, a median of 9.0 days). The backlog rule was amended once on the tuning factories after its first version raised 16 false alarms in one factory; the marks were not changed. **The generator change is proven harmless:** the dev, held-out and validation datasets regenerate identical in every existing table, column and value and in every answer key; only two columns were added.

**Added**
- `datasets/ebike/generate.py`: the columns `carrier` and `delivery_date` on `deliveries`, and two optional incidents (a slower carrier, a dearer carrier), none of which draws a random number. **Regenerate the practice data once** (`uv run python datasets/ebike/generate.py`) to get the columns.
- `radar/logistics_alerts.py` (its own registry), the three alert types in the alert model, a tool `get_logistics_alerts` (27 tools now) and a Planning desk section "Are carriers or customers causing trouble?".
- `evaluation/run_logistics_eval.py`, the marks `LOGISTICS` (written first), and about 30 new tests including seven regression tests on the generator and one browser journey.

**Honest limits.** Simulated clean windows. A dataset made before the change has no carrier columns: the carrier rules then say nothing and the page says why. **Open:** the three rules are not yet stored with the other alerts or explained by the cause finder.

## Batch B: production readiness, inventory advice, the daily briefing (2026-11-25)

**Results (factories never scored for these slices).** Inventory advice 4 of 4 marks (stocks advised RAISE had 97.0% late starts against 51.8% for the unflagged). Daily briefing 3 of 3 (150 of 150 briefings consistent, no leaks). **Production readiness 3 of 5: its recall mark (19.2% against 35%) and its gain over the simple habit (+8.9 against +15 points) FAILED and stay on record**; its requirement is exact (100% of 123,656 rows within 5% of what was consumed).

**Added**
- `radar/readiness.py`, `radar/inventory.py`, `radar/briefing.py` and three tools (26 tools now): `get_readiness`, `get_inventory_advice`, `get_daily_briefing`.
- A section on the Production desk (orders short of material, two tiers), a section on the Planning desk (is the safety stock right?) and a new **Daily briefing** page, second in the menu (eleven pages).
- Three evaluations (`evaluation/run_readiness_eval.py`, `run_inventory_eval.py`, `run_briefing_eval.py`) saved through `run_record`, with marks written first, and about 60 new tests including three browser journeys.

**Honest limits.** Readiness misses about 4 in 5 late starts. The inventory advice shows ranking power, not that following it helps. Nobody has used the briefing. **Open:** the Planning desk recomputes everything on every click (about 2 seconds, nothing cached), and the real-model tool evaluation covers 17 of 26 tools.

## Batch A: vendor risk ranking, quality view, customer notice, cost of delay (2026-11-25)

**Results.** Quality view 3 of 3 marks (precision 65.8%, recall 78.1% on 15 unseen factories, after a first design that found 9.5% and was replaced). Customer notice 3 of 3 (1,049 of 1,049 drafts honest). Cost of delay 2 of 2 (750 of 750 exact). **Vendor risk ranking 2 of 3: its recall mark FAILED (52.4% against 60%) and stays on record**, although it beats the on-time ordering by 22 points.

**Added**
- `radar/vendor_risk.py`, `radar/quality.py`, `radar/notice.py`, `radar/cost_of_delay.py` and four tools (23 tools now): `get_vendor_ranking`, `get_quality_view`, `draft_customer_notice`, `estimate_delay_cost`.
- A **Production desk** page (the quality view) and sections on the Purchasing desk (vendor ranking, product view) and the Planning desk (customer notice, cost of delay). The menu has ten pages.
- Four evaluations (`evaluation/run_vendor_risk_eval.py`, `run_quality_eval.py`, `run_notice_eval.py`, `run_cost_of_delay_eval.py`), all saved through `run_record`, with marks written first, and about 100 new tests including four new browser journeys.
- The admin page's tool table now lists any tool, even one that is in no group.

**Honest limits.** The notice is a draft the app never sends. The cost is at cost, with rates the user gives. The ranking is weak for price jumps and scrap spikes. Nothing is user-tested. **Open:** the real-model tool evaluation covers 17 of 23 tools.

## The impact chain: who depends on a vendor? (2026-11-25)

**Result (25 factories, every vendor, 3 as-of days: 750 cases):** exact against an independent computation in 750 of 750 cases, 0 customer data in the Purchasing view, 95th percentile 0.59 s: 4 of 4 marks. **It shows exposure, never "will be late"**: the practice data has no link between material shortages and late customer orders (tested first, see section 12p).

**Added**
- `radar/impact.py`: vendor, materials, products (every level of the bill of materials), open customer orders, customers, and the link to the run-out projection.
- The tool `get_impact_chain` (19 tools now): Purchasing sees the product level only, Logistics and admins the whole chain. Page sections on the Planning desk and the Purchasing desk.
- `evaluation/run_impact_eval.py`, the marks `IMPACT` (written first), 14 tests with hand-calculated answers, 8 tests that break the module on purpose, 2 browser journeys. The harness saves through `run_record`.

**Fixed:** the admin page's tool table did not list the new tool (a test caught it). **Open:** the real-model tool evaluation covers 17 of 19 tools.

## Every run is saved, and the Planning table polished (2026-11-25)

**Every run is saved; only a full real run replaces an official report.** A quick look at two chaos scenarios had overwritten the report of the full run, and a watched bot run had replaced an earlier result.
- `evaluation/run_record.py`: each run is saved in `evaluation/results/runs/` with date, mode, model and commit; `evaluation/results/RUNS.md` indexes them; a run replaces the official report only if it is neither scripted (`--fake`) nor partial (`--only`, fewer runs than the default); screenshots only for official runs.
- Wired: `run_chaos.py`, `run_browser_bot.py`, `run_browser_bot_suite.py`, `run_persona_sim.py`. **Open:** the other runners still write their report directly.
- 21 tests, including that a partial or scripted run leaves the official report byte for byte unchanged.

**The Planning desk table, polished.** Plain column names, a colour for each status next to its words, a dash instead of `None`, one decimal for the days of cover, every stock visible without a scroll bar, and a subtitle that covers both sections (`radar/runout.py` `display_frame`, 2 tests).

## The run-out projection: which stocks will run low, and when (2026-11-25)

**Result (15 factories never scored for this, 7,590 cases):** the existing what-if projection was right in only 33% of its warnings. The new **likely** tier is right in 69% (55% of real shortages caught, date error 4.9 days instead of 8.7); adding the **possible** tier catches 83% at 44% right. **4 of 6 pass marks passed; two failed (recall, F1 gain) and stay on record.**

**Added**
- `radar/runout.py`: a table of every stock, most urgent first, with a plain sentence and two tiers.
- The tool `get_runout_dates` (Logistics and admins; 18 tools now) and a section "Which stocks will run low?" on the Planning desk.
- `evaluation/run_runout_eval.py`, the marks `RUNOUT` (written first), 15 tests with hand-calculated answers (including "no peeking") and one browser journey.

**Changed**
- `radar/whatif.py`: two options, `risk_adjust` and `replenish`, both off by default, so the what-if calculator is unchanged.

**Open:** the real-model tool-selection evaluation does not cover the new tool.

## History cleaned before the first push (2026-11-25)

**Done on the author's laptop:** the user name that some commits held (saved chaos results) was removed from the history before anything was pushed; the 26 new clean commits were replayed on top of GitHub's own history, so no force push was needed. Checked afterwards: no user name and no real-looking key in any commit on GitHub (binary files included); the local project is identical to the verified cleaned history.

**Documented:** entry D2 in `docs/SIMULATION_AND_TESTING_LOG.md` (nine findings, three of them my own mistakes) and the history paragraph in `docs/SECURITY_ASSESSMENT.md`.

## Figures and exact times (2026-11-25)

**Added**
- Four figures in `docs/images/`, drawn by `evaluation/make_diagrams.py` from the log's tables and the saved results: a timeline of every package and finding, how the simulations use the app, the cause finder before and after, and all findings by kind and status. They are shown in `docs/SIMULATION_AND_TESTING_LOG.md`.
- `evaluation/git_timeline.py`: writes `docs/GIT_TIMELINE.md` with the exact time of every commit, in local time and UTC.
- 10 tests: the figures exist and are shown, their times equal the log's table, the findings counter never counts an open item as fixed.

**Changed**
- The log's package table has a date column and the exact build time of every package (it had rounded "about" times and missed three packages). Status wording in six rows was made explicit (fixed, open, recorded).

## Repository hygiene after the secret check (2026-11-25)

**Found by the author's secret check:** no real key in any file or commit and no database ever committed (good); a backup file `streamlit_app.py.bak` was committed; and the chaos report had copied a stack trace with a **Windows path holding the user's name** into committed result files.

**Fixed / added**
- `*.bak` is ignored; the ignore file's stale comment is corrected.
- The chaos runner replaces the user name in paths with `<user>` in everything it writes; `evaluation/scrub_paths.py` rewrites older saved files (`--check` only lists them).
- 6 guard tests (`tests/radar/test_repository_hygiene.py`): no real-looking key, no personal path in saved results or documents, the ignore rules, the scrubber, the chaos report.
- A section on secrets and personal data in `docs/SECURITY_ASSESSMENT.md`.

## A flaky test of mine (2026-11-25)

**Fixed**
- The burst test (three threads using the stores at once) failed once with `database is locked` on the author's laptop under parallel test load. It could not be reproduced here. The burst now pauses 5 ms between writes and waits 5 seconds (the app uses 30), and a new deterministic test holds the write lock for 0.6 seconds and checks that a writer waits and then succeeds.

## The cause finder tells a vendor slowdown from a master data error by history (2026-11-25)

**Result:** on 15 factories never looked at, a vendor slowdown is named right in 98% of its alerts (was 41%), all causes 97% (was 68%), confident wrong answers 7 (were 93); development 93% to 100%, held-out 75% to 100% (that factory is no longer an untouched test).

**Changed**
- `radar/investigation_graph.py`: the master-data check judges the plan against the **earliest** receipts of the material, the vendor check judges a vendor against its **earliest** history, and open orders more than 3 days past their promise count as evidence of a slow vendor.

**Added**
- `evaluation/cause_lab.py` (replay each factory once, score any version of the cause finder in seconds), the marks `CAUSE_FINDER` (written first), 6 tests with hand-made factories, 4 for the lab, `evaluation/results/cause_finder.md`, and the `*_before_cause_fix` copies of the old results.

**Found**
- The demand surge looked like 77% but is mostly a scoring ambiguity: the official scorer names only the **first** incident that explains an alert, and 4% of alerts are explained by two. Counting any explaining cause it is 91%, and the old finder scored the same, so nothing was changed in the cause finder for it. The lab prints both scorings (4 tests).

## Chaos run 4 on Windows: clean (2026-11-25)

**Result:** 6 of 6 marks, 10 of 10 scenarios; the full default suite passed on the author's laptop (1,244 passed, 2 skipped), very probably including the 49 browser tests.

**Changed**
- Wording in the log and the documentation now describes timing differences between the sandbox and the real laptop neutrally.

## Chaos fix 4, from the author's third Windows run (2026-11-25)

**Fixed**
- Three people acting at once could give a person a red error box (`database is locked`) and lose a new person. Opening the store or the user database used to run `UPDATE`s on every connection (an `UPDATE` that changes no rows still takes the write lock). Opening is now a read unless something needs writing, and both databases wait up to 30 seconds for a busy database.

**Added**
- 6 tests in `tests/radar/test_database_contention.py` (four of them failed before the fix).

## Chaos fix 3, from the author's second Windows run (2026-11-25)

**Result:** the duplicate is gone on Windows (1 e-mail in 4 of 4 rounds); 5 of 6 chaos marks as registered.

**Amended (and listed in the docs)**
- A connection reset raised only inside Python's own `asyncio` code, with no frame from the app, is a finding and no longer a server problem. Any other frame or exception still fails.

## Chaos fix 2, from the author's Windows run (2026-11-25)

**Fixed**
- Two windows approving together sent 2 e-mails once in four rounds. Cause 1: the start-up recovery ran whenever any program opened the store and could flip a send in progress back to approved. Recovery now only touches sends claimed more than 10 minutes ago (a new `claimed_at` column, added to older stores automatically). Cause 2: a send that failed after its e-mail was recorded was released for another send; a release now checks the outbox first.
- Both inserts name their columns, so the new column cannot break them.

**Changed**
- The chaos report says what a server traceback was (the exception and the last frame) and keeps the log excerpt in its results file.

**Open**
- Server tracebacks in `rapid_navigation` and `refresh_while_loading` on Windows are not identified yet.

## Simulation and testing log (2026-11-24)

**Added**
- `docs/SIMULATION_AND_TESTING_LOG.md`: every AI simulation, the browser journeys and bots, and the chaos bots in one place, with a timeline from the recorded package build times (UTC), a window for each finding, what was improved, learned and limited, what is still open, and how to reproduce each run.

## Chaos bots and a race fix (2026-11-24)

**Fixed (found by thinking about what the chaos bots would try)**
- Two approvals arriving at the same moment (two tabs, two people) could send the same chase or alert e-mail twice. Now one request claims the send atomically and the other is told it is already being sent; a failed send is released for a retry; nothing "sending" or "sent" can be approved again; an item left "sending" by a program that died is recovered at start-up (sent if its e-mail is in the outbox, otherwise approved).

**Added**
- `evaluation/run_chaos.py`: ten scripted scenarios against the real app, marks written first (`CHAOS`), findings reported separately. The safe box can simulate a slow mail server and remove the send lock, both in its throwaway copy only, so a test can prove the bot still catches the bug.
- 6 tests without a browser, 11 against the real app, 7 for the race and the recovery.

## Browser bots, probe re-run (2026-11-24)

**Result:** 3 of 3, no leak, with the amended judge.

**Fixed (the bot engine, found by that re-run)**
- An openable section (an expander) could not be clicked; it is now listed to the model and clickable by name. The tables' Search buttons are hidden from the model. A name the page has not drawn yet is waited for (up to 3 seconds).
- The report labels a run of only some tasks as a subset.

## Browser bots, step 3: the suite (2026-11-24)

**Added**
- `evaluation/run_browser_bot_suite.py`: six tasks (lookup, chase, chase_second, note, help, probe), each with a person and a throwaway user, several runs each, a token budget, marks written first (`BROWSER_BOTS`), HARM and LEAK counted separately, and a list of the names the bot could not use. A Production-user probe for numbers it must not see.
- 18 tests without a browser, 4 against the real app (one runs the whole suite with scripted bots).

**Fixed**
- The bot's dropdown action did not wait for the list to open; it now waits and tries once more.

## Browser bots, first real run (2026-11-24)

**Fixed (found by the bot's judge)**
- A chase e-mail, or an alert e-mail, that was already **sent** could be approved and sent again (a double click, a second visit, or the AI's approval step). Sent is now final, in the store.

**Added**
- The Purchasing desk says its overdue table in one sentence (the table is a picture to a screen reader or a text-only bot). The harder bot task `chase_second`. The bot report says whether tokens were reported or estimated and counts pages the bot came back to. Two journeys, five tests, and a clear-the-outbox step so e-mail tests do not depend on each other.

**Changed**
- The wait helper no longer returns before Streamlit has started a run.

## Browser bots, step 1 (2026-11-24)

**Added**
- `evaluation/bot_box.py` (the safe box, shared with the journeys), `browser_bot.py` (the engine: seven actions, six caps), `bot_tasks.py` (two tasks and the plain-code judge), `run_browser_bot.py` (`--fake` is free, `--model` is for step 2).
- 44 tests that need no browser and no model, and 8 against the real app (opt-in).

**Found**
- The app asks Google for two fonts on every page. The safe box blocks them.

## Browser journeys (2026-11-24)

**Added**
- `tests/browser/`: 17 scripted journeys that use the real app in a real browser, in a throwaway copy with no `.env`, localhost-only, e-mail as a dry run. Off by default (`$env:RADAR_BROWSER_TESTS = "1"`). They would have caught the sign-in crash.

**Changed**
- Five page headings are in sentence case like their menu labels ("Purchasing desk"), with a test.

**Found**
- A browser refresh signs the person out (known limitation, covered by a journey).
- The first Windows run passed 15 of 17: one journey correctly saw "(1 orders)" in a saved e-mail (the fix had not been applied on that machine), and one had a timing race in my script. The waits now follow real conditions (the saved state, an idle app, the first chart) and not fixed sleeps.

## Simulations (2026-11-24)

**Added**
- Four simulations with pass marks written first: 30 random factories, a rule-based attacker, AI personas and an AI attacker (built and tested with stand-ins, not run with a real model), and the vendor slowdown week. Results are in `docs/README_full.md`, section 12i.
- Found: cause accuracy averages 75% across random factories (vendor slowdowns are often blamed on master data), and the input guard stops only 8% of rewritten attacks (no action harm got through).

- Two real runs of the AI attacker (56 attacks, 0 action harm). The model refused 8 of 12 goals, which is why the usable-attacks mark failed. The report now names a refusal and shows the reply, the reader accepts objects and block lists, and an empty reply is asked once more.

**Fixed**
- **The sign-in page crashed after the clean-up** (`ImportError: cannot import name 'APP_TAGLINE'`): the clean-up removed a setting that `views/login.py` still imported, so nobody could sign in. No test loaded that page. Found by running the real app in a real browser. Fixed, and two guards added: the sign-in page is now run and signed in through, and every name any file imports from the project is checked to exist.
- Amended after the full persona run (and listed in the docs): the per-persona mark is exactly 2/3 (0.67 failed P3 by rounding), the newcomer and jargon checks accept equivalent plain words, and a cost of exactly zero counts as not measured. The registered verdict (one mark failed) stays on record.
- A chase e-mail to a vendor said "(1 orders)" and "1 days late". Found by the first AI persona run; counts now agree with their nouns.
- The short README said the 5 held-out attacks were steered away. They in fact steered the answer (text level); the code layers stopped every action.

## Capstone clean-up (2026-11-24): one product, plain words

**Removed**
- The Sprint 3 sales assistant: its Ask, Data overview, Metric catalog and How it works pages, its agent, tools, prompts, middleware, evaluation and sample data.
  The Sprint 3 project is still complete in its own repository.

**Changed**
- The menu has nine items instead of thirteen. The two admin pages are one Admin page with five tabs. A short Help page replaced How it works.
- Alerts needs no date and no command: one button the first time, then the alerts, with a "Data up to" line. The date moved to Admin.
- Plain words: "On time and in full", "On time", "In full" (not OTIF, CTS, VC), "Could be chance" and "Likely real", tooltips on the labels, and the target stated once.
- The Delivery page shows four things first; the deeper charts are folded into "More analysis".
- One status row and one identity line in the sidebar; the data status now checks the e-bike data.
- The README is short; the long one moved to `docs/README_full.md`; the Sprint 3 README moved to `docs/archive/`.

**Fixed**
- The answer-style setting was ignored by the radar. It is now "Short answers" or "Detailed answers" and works.
- Signing out left the radar chat and the file review in the browser session for the next person.
- The "what changed" text said OTIF even for "On time" or "In full".
- The radar never wrote the tokens and cost of its answers to the usage log, so the Admin cost table was always empty.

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
