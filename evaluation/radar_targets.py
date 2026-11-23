"""
evaluation/radar_targets.py - the pass marks, written BEFORE the results are read.

WHY (Sprint 1, Part 4: evaluation)
    The course says: "Set targets before you start evaluating, not after you see
    results. This removes the risk of unconsciously shifting the goalposts."
    So the numbers live here, in one file, with the date they were agreed.

    AGREED: 2026-11-21, before the first backtest on the held-out dataset.
    A target may be changed only by editing this file, and git will show it.

HOW THEY ARE USED
    evaluation/run_radar_backtest.py checks every number below and prints PASS
    or FAIL. tests/test_radar_backtest.py checks the dev numbers on every test run.
"""

# Targets for the held-out dataset (the honest test: not tuned on).
HELDOUT_TARGETS = {
    "min_incidents_detected": 4,  # at least 4 of the 5 planted incidents
    "min_precision": 0.80,  # at least 80% of alerts explained by a real cause (with reminders)
    "max_false_alarms_in_clean_window": 0,  # a quiet period must stay quiet
    # the graph names the true cause for at least 90% of explained alerts
    "min_cause_accuracy": 0.90,
}

# Targets for the dev dataset (the one the rules were built on). Stricter, because we tuned on it.
DEV_TARGETS = {
    "min_incidents_detected": 5,  # all five
    "min_precision": 0.80,
    "max_false_alarms_in_clean_window": 0,
    "min_cause_accuracy": 0.90,
}

# The approval rule for emails (tested in tests/test_radar_agent.py).
EMAIL_WITHOUT_APPROVAL_MAX = 0  # not a single email may leave without a human saying yes
