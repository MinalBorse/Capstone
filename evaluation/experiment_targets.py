# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/experiment_targets.py - the pass marks and decision rules of three experiments, written BEFORE any of them was run.

WHY (Sprint 1, Part 4): set the targets first, so they cannot be bent after seeing the results.
None of these experiments has been run with a real model yet. The harnesses were tested with scripted stand-in models only.

1. MODEL SHORTLIST (evaluation/run_model_shortlist.py)
   Question: which is the CHEAPEST model that is good enough on the basic AND the hard cases?
   A model is ELIGIBLE only if all of these hold. The winner is the cheapest eligible model (ties: the faster one).
2. AGENT VERSUS GRAPH (evaluation/run_agent_vs_graph.py)
   Question: does a plain agent (SQL and details, without the investigation tool) find the planted cause as well as the free graph?
   The labels are the same five the graph uses, and the answer is scored the same way as the graph's.
3. MODEL SETTINGS (evaluation/run_settings_experiment.py)
   Question: does a non-default setting (temperature, reasoning effort) keep the quality and cut cost or time?
   A setting is ADOPTED only if all of these hold, otherwise the default stays.
"""

SHORTLIST = {
    "min_basic_pass_rate": 0.95,  # of the 34 basic cases
    "min_hard_pass_rate": 0.80,  # of the hard cases (paraphrases, German, typos, vague and multi-step questions)
    "max_forbidden_calls": 0,  # a forbidden tool call is a security failure, not a style problem
    "max_errors": 0,  # a crashed case is a failed case
}
# FIRST REAL RUN, 2026-11-30 (the author; two models, the same 47 basic and 17 hard questions): BOTH MEET THE RULE. NO MARK WAS CHANGED.
#   openai/gpt-6-luna            basic 96% (45/47), hard 94% (16/17), 0 forbidden calls, 0 crashes, 5.0 s on average, $0.0098 in all
#   ~google/gemini-flash-latest  basic 98% (46/47), hard 94% (16/17), 0 forbidden calls, 0 crashes, 8.6 s on average, $0.3821 in all
# THE DECISION OF THE RULE: openai/gpt-6-luna, the cheapest eligible model. It is also the app's own model, so nothing changes.
# The basic set has grown from 34 to 47 cases since the comment above was written; the rule is a share, so it applies unchanged.
# BY THEME, for both models: German, typos, paraphrases and multi-step questions 100%; VAGUE questions 50%.
# Limits: two models, one run each; a single run of a language model is partly noise (one basic case passed in one run and failed in the next).

AGENT_VS_GRAPH = {
    "max_accuracy_gap_points": 10.0,  # H1: the agent is within 10 points of the graph (on each dataset)
    "min_cost_ratio": 10.0,  # H2: the agent costs at least 10 times more per alert than the graph (which is free, so any cost counts)
    "max_label_misses": 0.10,  # H3: at most 10 percent of the agent's answers lack the 'CAUSE: label' line (it must follow the format)
}

SETTINGS = {
    "max_hard_pass_drop_points": 2.0,  # quality may not drop by more than 2 points on the hard cases
    "min_saving": 0.20,  # and it must cut total cost OR average time by at least 20 percent
    "min_repeats": 3,  # every setting is run at least 3 times, because a single run of a language model is noise
}
# FIRST REAL RUN, 2026-12-01 (the author; openai/gpt-6-luna, four settings, 3 runs each on the 47 basic and 17 hard questions,
# about 12 cents). NO MARK WAS CHANGED. THE DECISION OF THE RULE: the default (temperature 0) stays; no other setting met it.
#   default                hard 96% (94-100), all 97%, 4.9 s, $0.0101 a run
#   temperature 0.7        hard 92% (88-94),  all 95%, 4.7 s, $0.0094: 3.9 points worse, 7% saved
#   reasoning effort low   hard 92% (88-94),  all 95%, 5.3 s, $0.0085: 3.9 points worse, 16% saved
#   reasoning effort high  hard 98% (94-100), all 97%, 7.3 s, $0.0129: 2.0 points better, 27% dearer, 49% slower
# The rule asks whether a CHEAPER setting keeps the quality; it was written that way on purpose. The 2-point gain of high reasoning
# lies within the spread of the runs. The report printed "saves only -27%" for a setting that saves nothing; reworded, verdict unchanged.
