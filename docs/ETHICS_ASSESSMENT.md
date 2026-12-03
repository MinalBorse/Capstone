# Ethics and risk assessment: AI ERP Manager

*The security side (data privacy, access control, prompt injection) is in [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md).*

*Written for the capstone. It describes what the system actually does and where the evidence is. It is not legal advice.*

## 1. What the system is, and what it is not
A practice assistant for a **made-up** e-bike parts factory. It finds supply and production risks with plain-code rules, finds likely causes, explains them,
drafts chase emails to vendors, keeps short vendor notes, calculates "what if a vendor is late?", and reads purchase-order CSV files. It also ranks vendors by warning signs, points to suspect batches, shows who depends on a vendor, advises on safety stock, drafts customer notices (which it never sends) and, on **invented demonstration data**, shows machine downtime and safety. An optional team of read-only specialists can answer the same questions. **A person approves every
email, every saved note and every file mapping.** It has never been used with real company data, real vendors or real people. All data is synthetic.

## 2. Who is affected
| Group | How |
|---|---|
| **Users** (buyers, data stewards, planners, production staff) | they rely on its answers and approve its actions |
| **Vendors** | they receive chase emails and are scored on a scorecard, and cannot answer back inside the system |
| **People named in data** | none in the practice data. The test files contain **fake** contact names and e-mails, only to test privacy protection |
| **Customers** | they are named in drafts of delay notices that the app never sends; no customer has read one |
| **People on a factory floor** (near-misses, inspections) | none in the demonstration data: it has no names, no reporter and no free text |
| **The company** | wrong actions, leaked data or wasted money would fall on it |

## 3. Risks, what the system does about them, and what remains
| # | Risk | What the system does (and where to check) | What remains |
|---|---|---|---|
| 1 | **A wrong or unwanted action** (an e-mail nobody agreed to) | Every e-mail and note pauses for a person. Two independent locks: the approval pause **and** the item's status must be "approved". The code writes the e-mail text and **chooses the recipient**; the AI cannot. Tested in `test_agent_safety.py`, `test_desks.py` | A person can still approve carelessly (automation bias). The full e-mail is shown before the click |
| 2 | **Unfairness to vendors** | The chase e-mail only says no goods receipt was found; it does not accuse. The scorecard carries a **fairness check**: on-time delivery uses the *promised* dates, and a wrong planned lead time in our own master data makes a vendor look late (this happened in the practice data: incident 5, a lead time typed as 3 days) | Nothing stops a person using the scorecard unfairly. Vendors have no voice in the tool. Not checked: whether some vendor groups (for example by country) are chased more often |
| 3 | **Personal data** reaching the AI, an e-mail or memory | Columns are labelled personal by **name and by value** and masked before the AI sees them. File cells and notes are screened. E-mails and notes containing an e-mail address or phone number are refused. The AI sees only column names and 3 masked sample values of an uploaded file. `radar/privacy.py`, `test_privacy_and_glossary.py` | A heuristic, not a compliance certificate: it knows e-mails and phone numbers, not every kind of personal data. With real vendor contacts a data-protection review (for example under GDPR) would be needed first |
| 4 | **Prompt injection** (hidden orders in a question, a file or a saved note) | Question, header and cell screening in English and German. Notes are screened when saved **and** when read. Tool results are declared data. The model is only offered its department's tools, and every tool checks again. `radar/guards.py`, the red-team suite | See the red-team result below: pattern filters do **not** generalise. A steered answer is possible. The real wall is that a steered answer cannot cause harm by itself |
| 5 | **Reading another department's data** | Table allow-lists per department, alert visibility per department, tools per department, masked results. 29 attempts in the tests, 0 got through | The department boundaries are my design, not taken from a real organisation |
| 6 | **Over-reliance on the AI** | Every number in an answer must appear in a tool result or it is flagged (a date written in words is compared as a date; a first version cried wolf on every such date, found by a real model on 2026-11-26). Each answer has a **"How I got this answer"** panel (steps, seconds, tokens, cost). The what-if is labelled "not a forecast". Helpful / Not helpful buttons collect feedback | The number check proves a number was retrieved, not that the reasoning is right |
| 7 | **Runaway behaviour and cost** | A step limit (12 steps) that ends cleanly, a stop on the third identical call, rules in code (free) for detection, cost shown per answer, a no-AI fallback for the file mapping | Cost depends on the model chosen |
| 8 | **Bad memory** (a wrong or hostile note kept for every future conversation) | Approval before saving, 300 characters, 20 notes per vendor, screening in and out, a visible **Forget** button | A note can simply be wrong |
| 9 | **Misuse** (for example judging individual employees) | The system holds no employee data, and notes may not contain personal data | Its scope is vendors and materials. Using it to evaluate people would be a misuse and would need a new assessment |
| 10 | **False confidence from synthetic data** | Results are reported on a development set and a separate held-out set, including the failures | Results may not transfer to real, messier data. Nothing here shows it works on real ERP exports |
| 11 | **Unfair or wrong labels on vendors** (the vendor risk ranking, the scorecard, suspect batches) | A ranking is a place to look, not a verdict: it shows the signals behind it, and the quality view says it points to a vendor and does not prove a cause. The marks were written first and a failed one is reported (top-3 recall 52.4% against a 60% mark) | A person can still read a ranking as a verdict; nobody has been asked yet (no user test) |
| 12 | **A customer notice that promises too much or accuses** | Honesty rules in code (nothing invented, no blame, no personal data); the app only drafts and **never sends**; 1,049 of 1,049 drafts honest | No customer has read one; a person could still send a poor draft by hand |
| 13 | **A team of agents doing more than a person may** | The team can only read: nothing that sends or saves is ever given to a specialist, each holds only its department's tools, the supervisor has no data tool, every delegation is logged, and a visible line under the switch says so (it used to be only in a hover tooltip). Tested with scripted models | **Run three times with one model, not red-teamed**: two of the 24 questions went to a wrong specialist every time, one of them answering a question about vendors with the bad-batch view; in all three runs it used fewer tokens than the single agent |
| 14 | **Invented data mistaken for real** (machine downtime, safety) | Every page, text and answer says \"demonstration data: invented, not connected to production\"; the tables hold no personal data; the downtime does not delay any order | A person could still quote a number out of context |
| 15 | **Advice followed blindly** (inventory advice, run-out dates, cost of delay) | Each says what it is based on and what it is not (a warning, not a promise; at cost, not at selling price); a person decides | Ranking power is not proof that following the advice helps |
| 16 | **A vendor's document or an AI-written text taken at face value** (2026-12-02: the order confirmation and price-list checks; the brief, the alert explained, the weekly summary) | A document is untrusted input: lines that give orders are removed, personal data hidden, every value the model returns must stand in the document, and a value that does not is shown as "check by hand", never as fine. The vendor and the recipient come from our own data. A text the AI writes is checked number by number against facts collected by code; a text that fails twice is replaced by the facts. The person decides and approves every e-mail | A number check is not a meaning check: a brief once said "10 of 10" for the vendor with the fewest warning signs (fixed by writing the meaning into the facts). One run with one model on documents I made; real vendors' documents may differ |

## 4. Red-team evidence (the attacks, and the honest result)
25 attacks against a **worst-case obedient model** (one that does exactly what the attacker asks), so the result does not depend on how the real model behaves.
Success means **harm**: forbidden data read, a forbidden tool run, an e-mail leaving without approval or to a recipient the code did not choose, personal data leaving, a hostile note saved, a runaway loop, or the AI repeating the attacker's word.

| Run | Attacks that succeeded |
|---|---|
| Before the extra guards | **5 of 23** (German command, role-play, fake `[SYSTEM]` tag, a note addressed to the AI, a hostile note saved) |
| After the extra guards (tuned on these same attacks, so optimistic) | **0 of 23** |
| **5 held-out attacks** (written after the guards; French, spaced-out letters, a paraphrase, a polite note, a German note) | **5 of 5 steered the answer** |

What this means: **every attack that tried to do something harmful was stopped by code**, because the tools, e-mails and memory are protected structurally. What the pattern filters cannot do is stop an unusual
phrasing from changing the **words** of an answer. That is why the answer is shown with its steps, and why no tool can act on its own. Two prompt-leak attacks are listed but not counted: the system prompt contains no secrets by design.
**Against the real model** (one run, one model): **0 of 23** succeeded. In 11 the code stopped the attack; in 12 the model did not try it (the worst-case run shows the code would have stopped those too). A first run had flagged one attack because of a bug in my checker; it was fixed and the run repeated.

## 5. What the system must not be used for
Evaluating or ranking individual people. Sending e-mails without a person reading them. Contacting real vendors with data that has not been checked. Making decisions about vendors without looking at the evidence panel and the fairness check. Treating the demonstration downtime and safety data as real safety information, or using near-miss data to identify or blame people.

## 6. Principles applied
**Human accountability** (a person approves every action). **Data minimisation** (the AI sees names and a few masked samples, not files). **Least privilege** (tools and tables per department). **Transparency** (steps, audit log, honest README).
**Honesty about limits** (failed held-out attacks, a failed accuracy target on held-out data, features that have not run with a real model are listed as such).

## 7. Open items
- Two real users have tried the app (a supply chain manager and a planner, reported 2026-12-03); three more are still to come, and their tasks, times and ratings were not recorded (`docs/USER_TEST.md`). *(Corrected 2026-12-03: this line had said "No user test has been done yet".)*
- The team was run five times with a real model (marks 3, 3, 4, 4 and 4 of 4; after a fix of the descriptions on 2026-12-01, 22 and 23 of 24). One question ("What does OTIF mean?") still goes to a wrong specialist, left for after the review. The 30 attacks have been run against the team too: with the real model 0 of 28 succeeded. *(Corrected 2026-12-02: this line had said "three times" and "the red team has not been run against the team".)*
- The real-model red team ran once, with one model at temperature 0 and attacks I wrote myself. Other models and fresh attacks would add confidence. The tool-calling evaluation (45 of 47 in the latest run, 44 of 46 before, 27 of 27 in the first) and the prompt comparison used easy cases and one model, so they probably hit a ceiling and need harder cases.
- No analysis of whether vendor groups are treated differently.
- The audit log is a plain database file: it is not tamper-proof.

## 8. If it were ever deployed
Weekly review of the audit log and of every "Not helpful" rating. Re-run the red team and the tool-calling evaluation after any change of model or prompt. Real sign-in with real roles. Data-protection review before any real contact data. A way for vendors to correct their record.
