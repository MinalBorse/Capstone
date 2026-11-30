# Instructions for a coding agent

Read [AGENTS.md](AGENTS.md) before any change and follow it. It holds the working rules of this project and the commands.

Three skills in `.claude/skills/` hold the procedures that are used again and again:

- `check-change`: the checks before a change counts as done
- `new-evaluation`: how an evaluation is added, pass marks first
- `record-finding`: how a change or a result is written down

Before you change a file, read it. Before you say something is done, run `check-change` and say what was not checked.
