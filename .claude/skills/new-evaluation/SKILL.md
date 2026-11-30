---
name: new-evaluation
description: Adds a new evaluation or simulation to this project the way all the others were added - pass marks first, then the runner, then the result recorded as it came out. Use when asked to measure, evaluate, benchmark, compare or red-team something in the app.
---

Follow these steps in order. Do not skip the first one.

1. **Write the pass marks before any other code**, in `evaluation/simulation_targets.py`.
   Next to the marks, write what the evaluation is, what counts as success, and what it does NOT cover.
2. **Compare against the plain alternative** where one exists (a keyword search, fixed code, the single assistant).
   Before setting a mark for a second system, run the first one under the same conditions.
3. **Build the runner** in `evaluation/run_<name>.py`.
   - A free mode with a scripted stand-in for the model, to try the pipeline. It measures nothing and says so.
   - A real mode. Check that the model can be reached before spending anything (`evaluation/preflight.py`).
   - Save every run with `evaluation/run_record.py`. A scripted or partial run never replaces an official report.
4. **If a model judges answers, test the judge too**: plant a false claim, add an off-topic answer.
5. **Add tests** for the runner's logic, the marks and the report. No test may call a real model.
6. **After a real run, read the failing answers**, not only the scores. Decide for each whose fault it is: the app's, or the test setup's.
7. **Never change a mark after a result is seen.** A failed mark stays on record. If the setup was wrong, fix the runner and write an amendment next to the marks, with the result that led to it.

Then use the `record-finding` skill.
