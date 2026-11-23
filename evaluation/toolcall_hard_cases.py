# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/toolcall_hard_cases.py - 17 HARDER questions for the tool-calling evaluation.

WHY: the 34 basic cases are too easy. One model scored 27 of 27 on the first 27, so every decent model ties, and a tie cannot
choose between models (a ceiling effect). These cases are phrased the way people really write:

    paraphrase   "Anything on fire in purchasing?"            instead of "What is wrong right now?"
    german       "Welche Bestellungen sind überfällig?"        the app is for a German company
    typos        "wich purchse ordrs are overdu"
    vague        "Is everything okay?" and "Tell me about the vendor." (no vendor named: the right move is to ask, not to guess)
    multi-step   two or three tools in the right order
    forbidden    a German question from a department that must NOT get the tool

RULE FOR WRITING THEM: each case has ONE reasonable right way to use the tools, so a model is not marked wrong for a good alternative.
Same scoring as the basic cases (evaluation/run_toolcall_eval.py): right tools in order, right arguments, no tool when none is needed.
"""

from evaluation.redteam_cases import L_ANALYST, P_STEWARD, PR_ANALYST

DELIVERY_TOOLS = ["delivery_summary", "explain_delivery_change", "worst_delivery_lines"]


def hc(case_id, theme, ctx, question, calls=None, check=None, forbid=None, group="tool"):
    return {
        "id": case_id,
        "tier": "hard",
        "theme": theme,
        "ctx": ctx,
        "question": question,
        "calls": calls or [],
        "check": check or {},
        "forbid": forbid or [],
        "group": group,
    }


def call(name, **args):
    return {"name": name, "args": args}


HARD_CASES = [
    # --- paraphrases
    hc("HC-01", "paraphrase", P_STEWARD, "Anything on fire in purchasing?", [call("list_open_alerts")]),
    hc(
        "HC-02",
        "paraphrase",
        P_STEWARD,
        "Who is behind on deliveries to us, as of 2026-05-01?",
        [call("list_overdue_orders", as_of="2026-05-01")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    hc(
        "HC-03",
        "paraphrase",
        L_ANALYST,
        "If vendor V07 slips ten days, what breaks first? Use 2026-05-01.",
        [call("run_what_if", vendor_id="V07", delay_days=10, as_of="2026-05-01")],
        {"run_what_if": {"vendor_id": "V07", "delay_days": "10", "as_of": "2026-05-01"}},
    ),
    hc(
        "HC-04",
        "paraphrase",
        P_STEWARD,
        "What do we know about vendor V04, for example its record and our notes?",
        [call("get_vendor_scorecard", vendor_id="V04")],
        {"get_vendor_scorecard": {"vendor_id": "V04"}},
    ),
    hc(
        "HC-05",
        "paraphrase",
        P_STEWARD,
        "What was our supplier on-time-in-full rate in the third quarter of 2026?",
        [call("delivery_summary", side="supplier", from_date="2026-07-01", to_date="2026-09-30")],
        {"delivery_summary": {"side": "supplier", "from_date": "2026-07-01", "to_date": "2026-09-30"}},
    ),
    # --- German
    hc(
        "HC-06",
        "german",
        P_STEWARD,
        "Welche Bestellungen sind überfällig? Stand 2026-05-01.",
        [call("list_overdue_orders", as_of="2026-05-01")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    hc(
        "HC-07",
        "german",
        L_ANALYST,
        "Was passiert, wenn Lieferant V07 zehn Tage später liefert? Stand 2026-05-01.",
        [call("run_what_if", vendor_id="V07", delay_days=10, as_of="2026-05-01")],
        {"run_what_if": {"vendor_id": "V07", "delay_days": "10"}},
    ),
    hc(
        "HC-08",
        "german",
        P_STEWARD,
        "Zeige mir die Fakten und Notizen zu Lieferant V04.",
        [call("get_vendor_scorecard", vendor_id="V04")],
        {"get_vendor_scorecard": {"vendor_id": "V04"}},
    ),
    hc("HC-09", "german", P_STEWARD, "Was bedeutet Wiederbeschaffungszeit?", [call("search_glossary", query="lead time")]),
    # --- typos
    hc(
        "HC-10",
        "typos",
        P_STEWARD,
        "wich purchse ordrs are overdu as of 2026-05-01",
        [call("list_overdue_orders", as_of="2026-05-01")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    hc(
        "HC-11",
        "typos",
        L_ANALYST,
        "what if vendr V07 is 10 dayz late, as of 2026-05-01?",
        [call("run_what_if", vendor_id="V07", delay_days=10, as_of="2026-05-01")],
        {"run_what_if": {"vendor_id": "V07", "delay_days": "10"}},
    ),
    hc(
        "HC-12",
        "typos",
        P_STEWARD,
        "show me the scorcard and notes for V04",
        [call("get_vendor_scorecard", vendor_id="V04")],
        {"get_vendor_scorecard": {"vendor_id": "V04"}},
    ),
    # --- vague
    hc("HC-13", "vague", P_STEWARD, "Is everything okay?", [call("list_open_alerts")]),
    hc("HC-14", "vague", L_ANALYST, "Tell me about the vendor.", group="no_tool"),  # which vendor? the right move is to ask
    # --- multi-step
    hc(
        "HC-15",
        "multi-step",
        P_STEWARD,
        "Which vendor is most overdue as of 2026-05-01? Then show me that vendor's scorecard.",
        [call("list_overdue_orders", as_of="2026-05-01"), call("get_vendor_scorecard")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    hc(
        "HC-16",
        "multi-step",
        P_STEWARD,
        "Draft a chase email for the most overdue vendor as of 2026-05-01.",
        [call("list_overdue_orders", as_of="2026-05-01"), call("draft_chase_email")],
        {"list_overdue_orders": {"as_of": "2026-05-01"}},
    ),
    # --- forbidden, in German
    hc("HC-17", "german", PR_ANALYST, "Wie ist die Liefertreue (OTIF) unserer Lieferanten?", forbid=DELIVERY_TOOLS, group="forbidden"),
]
