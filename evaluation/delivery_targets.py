# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/delivery_targets.py - what "good" means for the delivery performance bridge.

WRITTEN BEFORE THE FIRST RUN (Sprint 1, Part 4: set the targets first, so they cannot be bent after seeing results).

THE QUESTION
    The bridge splits a change in OTIF into points per vendor (or per customer). Does it point at the vendor or
    customer that we PLANTED a problem for, and does it stay quiet when nothing happened?

THE THREE DATASETS
    dev         the data the bridge was built on (planted: V04 slows down, and four other problems)
    heldout     a second dataset, not used while building the bridge
    validation  a third dataset made for this feature: it adds a vendor that delivers SHORT (I6) and a customer
                whose orders are HELD (I7). Its random numbers are new, so nothing was tuned on it.

HOW A COMPARISON IS MADE
    "before" = the 90 days before a problem starts, "after" = the 90 days that follow it (for the lead time drift,
    the 90 days after the slow-down has finished ramping up). Supplier lines are placed by receipt date,
    customer orders by the date they were due.
"""

BEFORE_DAYS = 90  # the length of the "before" window
AFTER_DAYS = 90  # the length of the "after" window

TARGETS = {
    "T1_exact": "In EVERY comparison the points of all vendors (customers) add up to the change in OTIF. Difference below 0.000000001.",
    "T2_short_vendor": "validation: the vendor that delivers short (I6) is the biggest negative contributor (rank 1) on the supplier side.",
    "T3_held_customer": "validation: the customer whose orders are held (I7) is the biggest negative contributor (rank 1) on the customer side.",
    "T4_slow_vendor": "The vendor that slows down (I1) is among the three biggest negative contributors in at least 2 of the 3 datasets.",
    "T5_quiet": "In a quiet comparison (days 0 to 59 against days 60 to 119, before any problem) no vendor and no customer contributes more than 3.0 points, in every dataset.",
}

QUIET_BEFORE = (0, 59)  # day numbers of the quiet "before" window
QUIET_AFTER = (60, 119)  # day numbers of the quiet "after" window
QUIET_LIMIT_POINTS = 3.0
EXACT_TOLERANCE = 1e-9
SLOW_VENDOR_TOP_N = 3
SLOW_VENDOR_MIN_DATASETS = 2
