# Delivery performance: does the OTIF bridge find the planted problem?

Pass marks written before the first run: `evaluation/delivery_targets.py`. No AI, no cost. Run: `uv run python evaluation/run_delivery_eval.py`.

| Target | Result |
|---|---|
| T1_exact: In EVERY comparison the points of all vendors (customers) add up to the change in OTIF. Difference below 0.000000001. | **PASS** |
| T2_short_vendor: validation: the vendor that delivers short (I6) is the biggest negative contributor (rank 1) on the supplier side. | **PASS** |
| T3_held_customer: validation: the customer whose orders are held (I7) is the biggest negative contributor (rank 1) on the customer side. | **PASS** |
| T4_slow_vendor: The vendor that slows down (I1) is among the three biggest negative contributors in at least 2 of the 3 datasets. | **PASS** |
| T5_quiet: In a quiet comparison (days 0 to 59 against days 60 to 119, before any problem) no vendor and no customer contributes more than 3.0 points, in every dataset. | **FAIL** |

## Every comparison

| Dataset | Side | Comparison | Planted | Rank of planted | Its points | Real change? | Top 3 contributors (points) | OTIF change | Biggest single part | Parts minus total |
|---|---|---|---|---|---|---|---|---|---|---|
| dev | supplier | I1 vendor slows down | V04 | 2 | -2.7 | signal | V07 -4.0, V04 -2.7, V09 -1.5 | -8.6 | 4.0 | 3.6e-15 |
| dev | supplier | quiet period (no problem) | - | - | - | - | V02 -1.5, V03 -0.9, V05 -0.6 | -2.3 | 1.5 | 2.2e-15 |
| dev | customer | quiet period (no problem) | - | - | - | - | C001 +0.0, C002 +0.0, C003 +0.0 | +0.0 | 0.0 | 0.0e+00 |
| heldout | supplier | I1 vendor slows down | V08 | 1 | -3.1 | signal | V08 -3.1, V10 -2.0, V01 -1.8 | -3.4 | 3.1 | 5.8e-15 |
| heldout | supplier | quiet period (no problem) | - | - | - | - | V02 -2.7, V07 -1.3, V09 -1.1 | -1.3 | 2.7 | 3.1e-15 |
| heldout | customer | quiet period (no problem) | - | - | - | - | C001 +0.0, C002 +0.0, C003 +0.0 | +0.0 | 0.0 | 0.0e+00 |
| validation | supplier | I1 vendor slows down | V09 | 1 | -10.5 | signal | V09 -10.5, V01 -0.5, V05 -0.4 | -7.1 | 10.5 | 1.8e-15 |
| validation | supplier | I6 vendor delivers short | V05 | 1 | -4.4 | signal | V05 -4.4, V07 -3.0, V10 -2.0 | -8.3 | 4.4 | 1.8e-15 |
| validation | customer | I7 customer orders held | C012 | 1 | -0.7 | signal | C012 -0.7, C001 +0.0, C003 +0.0 | -0.7 | 0.7 | 1.3e-15 |
| validation | supplier | quiet period (no problem) | - | - | - | - | V02 -6.1, V05 -5.5, V09 -2.1 | -12.6 | 6.1 | 3.6e-15 |
| validation | customer | quiet period (no problem) | - | - | - | - | C001 +0.0, C002 +0.0, C003 +0.0 | +0.0 | 0.0 | 0.0e+00 |

Rank 1 = the biggest negative contributor. Points are percentage points of OTIF.

## Added after T5 failed (NOT pre-registered): the signal-or-noise safeguard

In the quiet comparisons single vendors moved by several points through chance alone. The bridge therefore marks every entity
"signal" or "within noise" (a change smaller than two standard errors). This section checks that safeguard on the same comparisons.
It was chosen after seeing the T5 result, so it is a finding about a fix, not a pass mark that was set in advance.

- Planted problems marked **signal**: 5 of 5.
- Contributions of 3 points or more in the quiet comparisons: 2; of these, marked **within noise**: 0.
- Contributions of 3 points or more in ALL comparisons: 7; marked within noise: 1.

Planted problems NOT marked as signal:

**What this means.** The safeguard marked all 5 planted problems as signal, which is what we want. It did NOT mark 2 of the 2 large quiet-period swings as noise, so it does NOT remove the false alarms that made T5 fail. Each vendor is tested alone at about 1 chance in 20, and each comparison tests about 10 vendors, so an occasional 'signal' by chance is expected. Treat a single bar as a lead to check, not as proof.

- none
