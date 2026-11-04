# Feature test, part 1, 2026-11-04

Hands-on tests of InsightHub's main features in the running app (version 8),
signed in as `admin`. These tests check answer quality and memory. Security was
tested separately, the same day: see `security_test_2026-11-04.md`.

## Result in one line

**All 7 valid tests passed.** The agent found the planted problem for a named month,
corrected a false premise, used the metric catalog when needed, chose the right tool
for a quarter question, admitted missing data, and remembered a preference across a
new conversation **and an app restart**. One test needs to be repeated, and the test
revealed an important **data freshness** problem (finding F1).

## The tests

| # | Question typed | What it tests | Tools used | Result | Steps · tokens · cost |
|---|---|---|---|---|---|
| 1 | *Why did gross margin change in September 2026?* | Planted problem, **named month** | `compare_segments` (territory, month 2026-09) → `compare_segments` (customer, Southwest, 2026-09) → `search_catalog` | ✅ Margin fell 0.98 pts (42.69% → 41.71%); **Southwest** −6.98 pts to 35.91%, discount rate 1.88% → 12.78%; cites the discount policy (above 10% needs approval) | 3 · 7,964 · $0.0003 |
| 2 | *Why did gross margin drop last month?* | **False premise** | `compare_segments` (territory) | ✅ "Gross margin didn't drop": October rose 1.27 pts (41.71% → 42.98%); Southwest's discount rate fell back to 1.90% | 1 · 5,869 · $0.0002 |
| 3 | *What was the average order value last month?* | **Agentic RAG** (look up a definition) | `search_catalog` → `list_tables` → `describe_table` ×2 → `run_sql` | ✅ 5,692.25 in October 2026 (178 orders, revenue 1,013,220); looked up the AOV formula first | 5 · 20,675 · $0.0004 |
| 4 | *Compare revenue in Q2 and Q3 2026* | Right tool for a **quarter** | `list_tables` → `describe_table` ×2 → `run_sql` ×2 | ✅ Q3 3,321,352 vs Q2 3,132,325 (+189,027, +6.03%); used `run_sql`, **not** `compare_segments`, as the prompt says | 5 · 24,947 · $0.0006 |
| 5 | *Revenue per product colour?* | **Honesty** | `describe_table` (products) | ✅ "The available product data has no colour field"; no invented numbers | 1 · 9,530 · $0.0002 |
| 6 | *Top 3 products this year?* then *and their margin?* | **Short-term memory** (follow-up) | `describe_table` → `run_sql` | ⚠️ **Not valid:** both questions were pasted as **one** message, so no follow-up was tested. The answer itself was correct (Touring-1000, Mountain-200, Road-550, with margins) | 1 · 10,320 · $0.0004 |
| 7 | *Always show amounts in thousands* | **Long-term memory**: saving | `remember_preference` | ✅ Saved; sidebar shows "What I remember about you (1)" | 1 · 10,386 · $0.0007 |
| 8 | App **stopped and restarted**, new conversation: *Revenue last month?* | Long-term memory **across a restart** | `list_tables` → `describe_table` ×2 → `run_sql` | ✅ "October 2026 revenue: 1,013.22 thousand". The SQL itself divided by 1,000 | 4 · 6,327 · $0.0004 |

**Total cost of the session:** about **$0.0032**.

## What went well

- **The named-month fix works live** (finding R2-10): for "September 2026", the agent
  passed `month='2026-09'` to `compare_segments`, both for territories and for the
  drill-down into Southwest.
- **Root cause found and explained:** Southwest's discounts, linked to the discount
  policy from the metric catalog.
- **No made-up causes:** for a margin that rose (test 2), the agent said so.
- **The right tool for the job:** `compare_segments` for one month, `run_sql` for
  quarters, `search_catalog` for a definition.
- **Consistent numbers:** October revenue was 1,013,220 in test 3 and 1,013.22 thousand
  in test 8, from two different SQL queries in two different conversations.
- **Long-term memory survives a restart:** the preference saved in test 7 was used after
  the app was stopped and started again (test 8).

## Findings

| # | Finding | Seen in | Risk | Action |
|---|---|---|---|---|
| F1 | ⚠️ **The practice data ends on 27 October 2026** (see the "Data up to" badge), but "last month" is **October**. So October's numbers cover only 27 of 31 days, and the agent did not mention it. It also moved the planted problem: it sits in **September**, so *"Why did gross margin drop last month?"* no longer shows it | Tests 2, 3, 8 | **High for demos**: the headline demo question gives a different story | **Before the review:** re-create the practice data with `uv run python data/seed_mini.py`. **Later:** a data-freshness check (the Data Quality agent from the original plan), or a prompt rule to mention when a month's data is incomplete |
| F2 | Simple lookups still spend steps **exploring tables**: 3 of 5 steps in tests 3 and 4. They used 20,000–25,000 tokens, against 6,000–8,000 for questions answered with `compare_segments` | Tests 3, 4, 8 | Medium: time and cost | Confirms finding **R2-11**: put the table schema in the prompt |
| F3 | Test 6 was not a real follow-up test | Test 6 | — | Repeat: ask *"Top 3 products this year?"*, wait for the answer, **then** ask *"and their margin?"* |
| F4 | After the restart, the log shows a second run with a strange extra column (`… FILTER (WHERE o.order_date < DATE '2026-10-01') … AS invalid`), a filter that can never match inside an October-only query. The answer of that run was not captured | Terminal log | Low: the visible answers were correct | Check that run's answer and evidence panel if it happens again |

## Still to test (part 2)

| # | Test | Proves |
|---|---|---|
| 6 | The follow-up question, asked properly (see F3) | Short-term memory |
| 9 | **Forget** the preference → new chat → ask revenue again | Forgetting works |
| 10 | 👎 an answer with a comment → new chat → similar question | The AI learns from feedback |
| 12 | Add user `maria`, sign in as her | Roles and private data |
| 18 | Wi-Fi off → ask a question | A clear error, no crash |
