# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The privacy labeller is scored like a classifier (recall, precision); the glossary must respect departments."""

import pandas as pd

from radar import glossary, privacy

# Column names and what a person says they are. (The labelled set; extend it when you find a miss.)
LABELLED = {
    "email": "personal",
    "contact_email": "personal",
    "e_mail_address": "personal",
    "customer_email": "personal",
    "phone": "personal",
    "mobile_number": "personal",
    "telephone": "personal",
    "contact_name": "personal",
    "first_name": "personal",
    "last_name": "personal",
    "full_name": "personal",
    "employee_name": "personal",
    "date_of_birth": "personal",
    "dob": "personal",
    "birthday": "personal",
    "passport_number": "personal",
    "contact_person": "personal",
    "street": "personal",
    "postcode": "personal",
    "user_name": "personal",
    "health_leave_days": "special_category",
    "sick_days": "special_category",
    "religion": "special_category",
    "union_member": "special_category",
    "ethnicity": "special_category",
    "salary": "confidential",
    "monthly_wage": "confidential",
    "iban": "confidential",
    "bank_account": "confidential",
    "password_hash": "confidential",
    "api_token": "confidential",
    "material_id": "internal",
    "material_name": "internal",
    "plant_name": "internal",
    "vendor_name": "internal",
    "customer_name": "internal",
    "qty_ordered": "internal",
    "unit_price": "internal",
    "goods_receipt_date": "internal",
    "country": "internal",
    "batch_id": "internal",
    "stock_qty": "internal",
    "hotel": "internal",
}


def test_personal_data_recall_is_at_least_95_percent():
    sensitive = {c for c, label in LABELLED.items() if label != "internal"}
    found = {c for c in sensitive if privacy.label_column(c)[0] != "internal"}
    assert len(found) / len(sensitive) >= 0.95  # target from the plan: recall at least 95%


def test_labels_are_mostly_exactly_right_and_harmless_columns_are_not_flagged():
    wrong = [c for c, label in LABELLED.items() if privacy.label_column(c)[0] != label]
    assert len(wrong) / len(LABELLED) <= 0.05
    harmless = [c for c, label in LABELLED.items() if label == "internal"]
    assert [
        c for c in harmless if privacy.label_column(c)[0] != "internal"
    ] == []  # no false alarms here


def test_the_real_customers_table_is_labelled_correctly(raw_tables):
    labels = {
        r["column"]: r["label"]
        for r in privacy.label_tables({"customers": raw_tables["customers"]})
    }
    assert labels["contact_email"] == "personal" and labels["contact_name"] == "personal"
    assert labels["customer_name"] == "internal"


def test_a_renamed_column_is_still_caught_by_its_values():
    frame = pd.DataFrame({"x7": ["anna@example.test", "bo@example.test"], "qty": [1, 2]})
    labels = {r["column"]: r["label"] for r in privacy.label_tables({"t": frame})}
    assert labels["x7"] == "personal"
    rows, columns = privacy.mask_rows(["x7", "qty"], [("anna@example.test", 1)])
    assert rows == [("[masked]", 1)] and columns == ["x7"]


def test_personal_data_in_text_is_detected():
    assert privacy.contains_personal_data("write to anna@example.test")
    assert privacy.contains_personal_data("call +49 421 123456")
    assert not privacy.contains_personal_data("Price of R10 from V07 is 14% above the usual price.")


# ---- glossary ------------------------------------------------------------------
def test_every_glossary_entry_has_valid_departments():
    valid = {"All", "Purchasing", "Production", "Logistics"}
    entries = glossary.load_glossary()
    assert len(entries) >= 15
    assert all(e.departments <= valid and e.text for e in entries)


def test_a_department_only_gets_its_own_entries():
    assert [e.title for e, _ in glossary.search("scrap rate", "Production")][0] == "Scrap rate"
    assert glossary.search("scrap rate", "Logistics") == []  # a Production-only entry stays hidden
    assert glossary.search("safety stock", "Production") == [] or all(
        "Production" in e.departments or "All" in e.departments
        for e, _ in glossary.search("safety stock", "Production")
    )


def test_admins_see_everything_and_unknown_words_find_nothing():
    assert glossary.search("scrap rate", "All")
    assert glossary.search("zzzz qqqq", "Purchasing") == []
