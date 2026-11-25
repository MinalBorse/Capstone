# Every run

Written by `evaluation/run_record.py` after every run; do not edit it by hand.

Every run of the chaos, browser-bot and persona scripts is saved in `evaluation/results/runs/` with its date and time (UTC), mode, model and git commit. A run replaces the **official** report (for example `evaluation/results/chaos.md`) only if it is neither scripted (`--fake`) nor partial (`--only`, or fewer runs than the default). Every other run is saved here and leaves the official report alone.

| Date and time (UTC) | Script | Mode | Model | Commit | Verdict | Official report replaced? | Record |
|---|---|---|---|---|---|---|---|

0 run(s) saved.
