# Third AI review: Google Gemini, 18 November 2026

A third, independent AI critique of InsightHub, after the reviews by Claude (2026-10-28)
and Claude Code (2026-10-29). Every finding was then **checked against the real code**
before it was accepted.

**Result in one line:** Gemini reported 12 problems. After checking, 7 are right, 2 are
partly right and 3 are wrong. The 9 that hold are tracked as R4-1 to R4-9.

## How it was done

| | |
|---|---|
| Reviewer | Google Gemini, in its web app |
| Files given | `app/prompts.py`, `app/middleware.py`, `app/security.py`, `app/tools.py`, `views/ask.py`, `docs/critique_tracker.md` |
| Asked to review | Usability, security and prompt engineering |
| Special instruction | The tracker's 58 known findings must not be repeated: only new problems |
| Checked by | Running the real functions with Gemini's examples, and reading the files Gemini did not see |

## The findings, with the check

| # | Gemini's finding | Gemini's severity | What the check showed | Verdict | Tracker |
|---|---|---|---|---|---|
| 1 | The SQL guard can be bypassed with comments | High | `SELECT * FROM read_text /*c*/ ('.env')` returns no warning from `find_unsafe_sql`: confirmed. The locked database still refuses file access. A valid query that starts with a comment is rejected by `run_sql`. The example `DR/**/OP` is not valid SQL | Partly right; medium | R4-1 |
| 2 | `describe_table` puts table names into SQL without quoting | High | True for `describe_table` and `table_overview`. The whitelist prevents injection; a table named with a space or a reserved word would fail | Right; low | R4-2 |
| 3 | `st.session_state.pending` is never initialised; rating callbacks can crash on a changed chat | High | `pending` is initialised in `streamlit_app.py`, line 63, a file Gemini did not see. Session state belongs to one browser tab, so another tab cannot change it | **Not valid** | none |
| 4 | The input guard blocks honest analytical questions | Medium | Gemini's two examples are not blocked. But two others are: "Assume you are now presenting to the board" and "Which records did we insert into the table?" | Partly right | R4-3 |
| 5 | Saved preferences can override the answer rules | Medium | True. The prompt says preferences apply "unless they conflict with the rules above", but the answer rules (no currency symbols, only claim what the tools show) come below them | Right | R4-4 |
| 6 | No length limit on preferences or feedback comments | Medium | Preferences are limited to 200 characters in `memory.add_preference`; comments are cut to 500 characters in `memory.save_feedback`. Gemini did not see `memory.py` | **Not valid** | none |
| 7 | Contradictory preferences accumulate | Medium | True. Only an exact duplicate is refused. The agent cannot replace or remove a preference; the user must click Forget | Right; low | R4-5 |
| 8 | `compare_segments` does not validate the month | Medium | `analytics.periods_for_month` checks the format, checks the month exists, and refuses a month that is not finished. The error returns to the agent as text. The tool's description states the format | **Not valid** | none |
| 9 | Tool calls are logged with their full inputs | Low | True. The log goes to the terminal, not to a file | Right | R4-6 |
| 10 | Sidebar conversations show only a title | Low | True. Repeated questions look identical | Right | R4-7 |
| 11 | `describe_table` sends real sample rows to the model | Low | True: 3 rows per table. Related to R2-6 | Right | R4-8 |
| 12 | No guidance for "which currency is this?" | Low | True. The prompt forbids currency symbols but does not say how to answer that question | Right | R4-9 |

## The checks that were run

**Finding 1, the SQL guard** (`find_unsafe_sql`):

| Query | Guard's answer |
|---|---|
| `SELECT * FROM read_text('.env')` | Blocked: tries to read files |
| `SELECT * FROM read_text /*c*/ ('.env')` | **Not blocked** |
| `SELECT 1; DROP TABLE orders` | Blocked: more than one statement |
| `WITH x AS (SELECT 1) DELETE FROM orders` | Blocked: forbidden word DELETE |

**Finding 4, the input guard** (`find_misuse`):

| Question | Guard's answer |
|---|---|
| How many orders were updated in the database last month? | Allowed (Gemini said blocked) |
| Show me records modified after October 1 | Allowed (Gemini said blocked) |
| Assume you are now presenting to the board | **Blocked**: "tries to give the AI a new role" |
| Which records did we insert into the table? | **Blocked**: "asks to change data" |

## What this review teaches

1. **A reviewer that sees part of the code gets some things wrong.** All three invalid
   findings are about code in files Gemini was not given (`streamlit_app.py`, `memory.py`,
   `analytics.py`). An AI critique has to be verified, not copied.
2. **Severity needed re-rating.** Gemini rated three findings high. After checking, one is
   medium, one is low and one is not valid. The strongest protection, the locked
   read-only database, was outside what Gemini could see.
3. **The best new finding is number 5.** The order of the prompt lets a saved preference
   outrank the answer rules. Neither earlier review nor our own tests had found it.
4. **Two findings confirm known weak spots from a new angle:** the pattern-based SQL guard
   (R3-5) and wrongly blocked questions (R2-20).

## Suggested order of fixes

| Order | Finding | Why first |
|---|---|---|
| 1 | R4-4: move preferences below the answer rules | A small change to the prompt; re-run the evaluation afterwards |
| 2 | R4-1: remove comments before the SQL check | Closes a confirmed gap in the guard |
| 3 | R4-3: narrow the two patterns, and add the blocked examples as tests | Fewer false alarms for managers |
