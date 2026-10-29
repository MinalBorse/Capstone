# InsightHub lessons

Learning scripts that go with Sprint 3. They import code from `app/` but are **not part of the app** you submit.
Run every lesson from the project folder with `uv run python -m lessons.<file_name>`.

| Lesson | Course part | Script | Status |
|---|---|---|---|
| 1. Your first ReAct agent | Part 1 | `lesson01_react.py` | Done |
| 2. Custom state, ToolRuntime and context | Part 2 | – | Next |
| 3. Middleware | Part 2 | – | |
| 4. LangGraph supervisor and investigator loop | Part 3 | – | |
| 5. Checkpointers and conversation memory | Part 3 | – | |
| 6. Long-term memory and human-in-the-loop | Part 4 | – | |
| 7. Agentic RAG (Catalog agent) | Part 1 | – | |
| 8. Streamlit UI | Project | – | |
| 9. Evaluation and review preparation | Project | – | |

## Lesson 1: Your first ReAct agent

**Run:**

```powershell
uv run python -m lessons.lesson01_react "Why did gross margin drop last month?"
```

**Key ideas**

- An LLM becomes an agent inside a loop: Thought → Action (tool call) → Observation (tool result) → repeat until it can answer.
- Pipeline: the developer fixes the steps. Agent: the next step is chosen from what was just observed.
- Tool docstrings tell the model *when* to use each tool.
- Tools return errors as text, so the agent can read them and fix its query instead of crashing.
- The model can make several independent tool calls in one step (parallel tool calls).
- The agent decides when it has enough evidence, so it can stop too early (first run found *that* discounts doubled, not *where*).
- Safety basics: read-only database, SELECT-only check, recursion limit.

**What the first run showed**

1. Confirmed the drop (margin 42.69% → 41.71%).
2. Tested product mix by category: margin fell inside every category, so mix was not the cause.
3. Compared margin before discounts (slightly up) with the discount rate (1.95% → 4.21%): discounting explains the drop.
4. Stopped before checking territory, so it missed Southwest. Fixed with prompt rules 5–7 in `app/prompts.py`.

**Review questions**

1. What makes the Analyst an agent rather than a pipeline?
2. Why do the tools return errors instead of raising them?
3. Which architecture type is the Analyst (Part 1 table)?
4. Name two agent risks and how the code handles them.
5. Give one question that does not need an agent.
