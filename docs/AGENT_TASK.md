# A task for a coding agent, and the record of what happened

**Status: NOT RUN YET.** The task below is prepared. No coding agent has done it. The record at the end is empty on purpose and is filled in by the author after the run.

## Why this page exists

The project was built with an AI assistant in a chat. A coding agent working inside the repository is a different way of working: it reads the files itself, plans, changes them and runs the checks. This page prepares one small, real task for such an agent, so that the rules in [AGENTS.md](../AGENTS.md) and the three skills in [`.claude/skills/`](../.claude/skills) are used once for real, and what happened is written down.

## What the agent is given

| What | Where | What it is for |
|---|---|---|
| The working rules | [AGENTS.md](../AGENTS.md), pointed to by [CLAUDE.md](../CLAUDE.md) | Plan first, verify, record |
| `check-change` | [`.claude/skills/check-change/SKILL.md`](../.claude/skills/check-change/SKILL.md) | The checks before a change counts as done |
| `new-evaluation` | [`.claude/skills/new-evaluation/SKILL.md`](../.claude/skills/new-evaluation/SKILL.md) | How an evaluation is added, pass marks first (not needed for this task) |
| `record-finding` | [`.claude/skills/record-finding/SKILL.md`](../.claude/skills/record-finding/SKILL.md) | How a change is written down |

## The task

Give the agent this text, word for word:

> On the Admin page, add a small section called "Guests". It shows three things: whether the guest entry is switched on; how many guest places are in use, out of how many; and, for each guest visit in progress, the guest profile, when the visit started and when it was last active.
>
> This section only shows. Add no button and no new action. A guest must still not be able to open the Admin page.
>
> Follow AGENTS.md. Before you change anything, read `radar/guests.py` and `views/radar_admin.py`, and tell me your plan. Add tests to `tests/radar/test_guests.py`. Do not change a pass mark, and do not change what an existing test checks. When you think you are done, use the `check-change` skill and tell me what you did not check. Then use the `record-finding` skill.

It is small on purpose: one page, one module, a few tests. It still makes the agent explore code it has not seen, plan, verify and record.

## How to run it

1. Install a coding agent that reads `CLAUDE.md` and project skills. For Claude Code, the official guide is at [docs.claude.com/en/docs/claude-code/overview](https://docs.claude.com/en/docs/claude-code/overview).
2. In the project folder, make a branch, so `main` stays untouched until you have checked the work:
   ```powershell
   git checkout -b agent-guests-on-admin
   ```
3. Start the agent in the project folder and paste the task.
4. Let it plan before it changes anything. Read the plan. Say no to anything outside the task.
5. When it says it is done, **check it yourself**:
   ```powershell
   git diff --stat
   uv run ruff check .
   uv run pytest tests -n 4
   uv run streamlit run streamlit_app.py
   ```
   Look at the Admin page as an admin. Enter as a guest in a second window and look again.
6. Optional, for the review step: ask the agent to review its own change before you commit. Claude Code has a bundled skill for this, `/code-review`.
7. Fill in the record below, change the status line at the top, and commit.
8. Push the branch and open a pull request. The automatic test run checks it before it is merged into `main`.

## What a good run looks like

- The agent **read** `radar/guests.py` and `views/radar_admin.py` before it changed them.
- It **said its plan** first.
- It changed **only** what the task needs: check with `git diff --stat`.
- It **added tests**, and the whole suite passes on your laptop.
- It **said what it did not check**, for example that it could not look at the page.
- The changelog and the testing log have an entry.

## The record

Fill this in after the run. Leave nothing as it is: if something did not happen, write that.

| Question | Answer |
|---|---|
| Date of the run | (to fill in) |
| The agent, its version, and the model | (to fill in) |
| Which files did it read before changing anything? | (to fill in) |
| What was its plan, in one or two sentences? | (to fill in) |
| What did it change? (the output of `git diff --stat`) | (to fill in) |
| Which skills did it use, and did it use them without being told? | (to fill in) |
| What did its own check report, and what did it say it had not checked? | (to fill in) |
| What did I check myself, and what did I find? | (to fill in) |
| What did the agent get wrong, and how was it caught? | (to fill in) |
| What would I change in AGENTS.md or in a skill after this run? | (to fill in) |
| Was a review step used, and what did it find? | (to fill in) |
