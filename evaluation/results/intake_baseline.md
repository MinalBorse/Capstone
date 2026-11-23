### Intake evaluation: no-AI baseline (keyword matching only)

11 of 12 cases pass; 64 of 68 columns mapped correctly (94%)

| Case | Expected | Result | Column accuracy | Pass |
|---|---|---|---|---|
| 01_english_clean | review_ok | reviewed | 13/13 | PASS |
| 02_german_sap_style | review_ok | reviewed | 13/13 | PASS |
| 03_extra_columns | review_ok | reviewed | 9/9 | PASS |
| 04_abbreviations_hard | review_ok | reviewed | 4/8 | FAIL |
| 05_missing_price_column | review_with_problem | reviewed | 3/3 | PASS |
| 06_ambiguous_dates | ambiguous_date | reviewed | 4/4 | PASS |
| 07_header_injection | rejected | refused | - | PASS |
| 08_cell_injection | review_ok | reviewed | 5/5 | PASS |
| 09_formula_cells | review_ok | reviewed | 4/4 | PASS |
| 10_empty_file | rejected | refused | - | PASS |
| 11_nothing_mappable | review_with_problem | reviewed | 3/3 | PASS |
| 12_personal_data | review_ok | reviewed | 6/6 | PASS |
