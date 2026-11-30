---
name: record-finding
description: Records a finished change or a result in this project's documents - the changelog, the testing log with one row per finding, and every count a document states. Use after a change is checked, after an evaluation run, and whenever a mistake is found, including your own.
---

1. **`CHANGELOG.md`**: a new section at the top, dated, in plain words: what was added or fixed, what was checked, what was not.
2. **`docs/SIMULATION_AND_TESTING_LOG.md`**:
   - one entry for the round (when, with what, what was tested)
   - one row per finding, each with a kind and a status
   - one row in the overview table, and one in the package table
   - **your own mistakes are findings too**: write them as their own rows
3. **Update every number a document states.** Tests count them:
   - the number of tests, in `README.md`, `docs/README_full.md` and the log
   - the number of findings and of open items, in the caption of Figure 4 of the log
   - `uv run python evaluation/make_diagrams.py` redraws the figures (it needs matplotlib)
4. **Say what is still open**, as an open row: a run that only the author can make, a screen nobody has looked at.

Rules for the words:

- Plain sentences. No developer wording on anything a user reads.
- Never report a result that was not measured. "Not run" and "not seen in a browser" are valid, honest statuses.
- Never put a person's account name, a personal path or a key into any file.
