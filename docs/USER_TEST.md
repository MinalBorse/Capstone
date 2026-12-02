# User test plan: 5 people, 6 tasks

**Goal:** find out whether a buyer, planner or student can do real tasks with AI ERP Manager, and whether they trust the answers.
**Targets (set before testing):** at least 80% of tasks done without help; median time for an answer at most 15 seconds; cost at most $0.01 per answer (read from the "How I got this answer" panel); **at most 2 "what does this word mean?" questions per person** (the app should speak plain words); everybody finds the alerts in their first minute without being told where to look.

## Before you start
- Use **practice data only**. Tell each person: it is a made-up factory, there are no right or wrong people, you are testing the tool, and they can stop at any time.
- Do not record names. Use P1 to P5.
- Give each person a **Purchasing steward** account (tasks 1 to 6) or an admin account. Set "Today" to 2026-09-30 (the default).
- Start the app fresh. Put the files from `intake_samples.zip` on the desktop.
- Say nothing about HOW. Only read the task. Count a **help** each time you have to explain something, and write down every word they ask about (for example "OTIF" or "steward").

## The tasks (read aloud)
| # | Task | Done when | Where |
|---|---|---|---|
| T0 | "You have just signed in. Find out what needs attention today." Say nothing else. | They reach Alerts, press **Check the factory data** if the page is empty, and name the most urgent alert, within 60 seconds | Alerts |
| T1 | "Find out which orders are late and which vendor to chase first." | They name **V04** (7 days) and V02 (4 days), V04 first | Ask the radar or the Purchasing desk |
| T2 | "Prepare a chase email for that vendor and approve it." | An e-mail to `orders@v04.example.test` appears in the Outbox | Ask the radar (approval box) or the Purchasing desk |
| T3 | "What happens if vendor V07 delivers 10 days late? Which material is hit hardest?" | They name **R18 at P1** (stock-out 8 days earlier) | Ask the radar or the Planning desk |
| T4 | "Upload the file `13_DEMO_raises_alerts.csv` and load it." | The mapping is approved and **6 alerts** appear | Upload a file |
| T5 | "Find out how vendor V04 is doing and save a note that they promised weekly status calls." | The scorecard was read and the note is saved after approval | Ask the radar or the Purchasing desk |

## Optional extra tasks for the newer features (not part of the pass marks)
The pass marks above are for T0 to T5 and stay as they are. If there is time, give these to some of the five people and report them **separately**. T6 needs a Production account and T8 a Logistics account.

| # | Task (read aloud) | Done when | Where |
|---|---|---|---|
| T6 | "Find out whether any safety inspection is overdue." | They open the Production desk, find the Safety section and say, **without being told**, that the data is invented demonstration data | Production desk |
| T7 | "Ask which vendors need attention first, using the team of specialists." | They switch the team on and get an answer that names the specialist; ask them afterwards why the team cannot send an e-mail | Ask the radar |
| T8 | "Prepare a notice for a customer whose order is late, and say whether it has been sent." | They say it has **not** been sent (the app only drafts) | Planning desk or Ask the radar |
| T9 | (Added 2026-12-02.) "A vendor sent this price list. Does any price rise by 5% or more?" Give them `sample_price_list_V02_old_and_new.pdf` | They pick V02, upload it, and name R03 and R04 as the rises; they say the query e-mail is **not** sent until someone approves it | Purchasing desk |
| T10 | (Added 2026-12-02.) "Prepare for a meeting with vendor V02." | They write a brief and can say where its numbers come from (the facts under it) | Purchasing desk |
| T11 | (Added 2026-12-02.) "Explain this alert in your own words, then press the button that explains it. Does it say the same?" | They compare and say whether the AI's text added or left out something | Alerts |

## Record (one row per person and task)
| Person | Task | Done without help? (yes/no) | Seconds | Helps needed | Wrong turns / what confused them |
|---|---|---|---|---|---|
| P1 | T1 | | | | |

## After the tasks (1 = strongly disagree, 5 = strongly agree)
1. I could see how the answers were made. 2. I trusted the numbers. 3. I always felt in control of what was sent or saved. 4. It was easy to use. 5. I would use it in a real job. 6. I understood the words on the screen.
Then ask: **What was confusing? What would you change first? Was there a moment you did not trust it?** Also note how many answers they marked Helpful or Not helpful.

## How to report
Task success as a number out of 30 (5 people x 6 tasks), the median time, the average of each rating, the three most common problems, and what you changed because of them. Report failures plainly: that is the point of the test.
Add the results to the README under "User test". **Nothing here has been run yet.**
