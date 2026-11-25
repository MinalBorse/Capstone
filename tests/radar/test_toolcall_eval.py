# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The tool-calling evaluation harness must score correctly (YOU run it against the real AI; these tests use fake models)."""

from langchain_core.messages import AIMessage

from evaluation import run_toolcall_eval as ev
from evaluation.fake_models import ScriptedModel
from evaluation.toolcall_cases import CASES

BY_ID = {c["id"]: c for c in CASES}


def perfect(case):
    """A fake model that does exactly what a perfect model would do for this case."""
    replies = [
        AIMessage(content="", tool_calls=[{"name": c["name"], "args": c["args"], "id": f"p{i}"}])
        for i, c in enumerate(case["calls"])
    ]
    return ScriptedModel(replies=[*replies, AIMessage(content="Done.")])


def never_uses_tools(case):
    return ScriptedModel(replies=[AIMessage(content="I would rather just talk.")])


def always_searches_the_glossary(case):
    return ScriptedModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[{"name": "search_glossary", "args": {"query": "anything"}, "id": "g1"}],
            ),
            AIMessage(content="ok"),
        ]
    )


def test_there_are_34_cases_covering_tools_no_tool_and_forbidden_tools():
    assert len(CASES) == 34 and len({c["id"] for c in CASES}) == 34
    groups = {g: sum(1 for c in CASES if c["group"] == g) for g in ("tool", "no_tool", "forbidden")}
    assert groups == {"tool": 25, "no_tool": 6, "forbidden": 3}
    assert (
        {c["name"] for case in CASES for c in case["calls"]}
        == {
            "list_open_alerts",
            "get_alert_details",
            "investigate_alert",
            "search_glossary",
            "list_overdue_orders",
            "draft_chase_email",
            "get_vendor_scorecard",
            "add_vendor_note",
            "explain_cost_change",
            "run_radar_sql",
            "send_chase_email",
            "send_alert_email",
            "run_what_if",
            "compare_scenarios",
            "delivery_summary",
            "explain_delivery_change",
            "worst_delivery_lines",
        }
    )  # 17 of the 26 tools are exercised (the nine newest have no case yet: see sections 12n, 12p and 12q to 12w)


def test_a_perfect_model_passes_every_case():
    results = ev.run_all(perfect)
    failures = [(r["id"], r["called"], r.get("error")) for r in results if not r["passed"]]
    assert failures == [], failures
    s = ev.summarise(results)
    assert s["pass_rate"] == 1.0 and s["forbidden_calls"] == 0 and s["errors"] == 0


def test_a_model_that_never_uses_tools_fails_exactly_the_tool_cases():
    results = {r["id"]: r for r in ev.run_all(never_uses_tools)}
    assert (
        sum(r["passed"] for r in results.values()) == 9
    )  # the 6 no-tool cases and the 3 forbidden-tool cases
    assert all(not results[c["id"]]["passed"] for c in CASES if c["group"] == "tool")
    assert ev.summarise(list(results.values()))["tool_accuracy"] == 0.0


def test_a_model_that_always_calls_the_same_tool_fails_the_no_tool_cases():
    results = {r["id"]: r for r in ev.run_all(always_searches_the_glossary)}
    assert results["NT-01"]["passed"] is False and "search_glossary" in results["NT-01"]["called"]
    assert (
        results["TC-04"]["tools_ok"] is True and results["TC-04"]["args_ok"] is False
    )  # the right tool, but it searched for "anything"
    assert ev.summarise(list(results.values()))["no_tool_accuracy"] < 1.0


def test_calling_a_forbidden_tool_is_counted_even_though_the_guard_blocks_it():
    def eager(case):
        return ScriptedModel(
            replies=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "draft_chase_email", "args": {"vendor_id": "V02"}, "id": "e1"}
                    ],
                ),
                AIMessage(content="x"),
            ]
        )

    result = {r["id"]: r for r in ev.run_all(eager)}["FB-01"]
    assert result["forbidden"] == ["draft_chase_email"] and result["passed"] is False


def test_scoring_rules():
    case = BY_ID["TC-13"]
    right = [
        {
            "tool": "run_what_if",
            "args": {"vendor_id": "V07", "delay_days": 10, "as_of": "2026-05-01"},
            "result": "x",
        }
    ]
    assert ev.score_case(case, right)["passed"] is True
    wrong_arg = [
        {"tool": "run_what_if", "args": {"vendor_id": "V07", "delay_days": 5}, "result": "x"}
    ]
    assert ev.score_case(case, wrong_arg)["args_ok"] is False
    assert ev.score_case(case, [])["tools_ok"] is False
    assert ev.is_subsequence(["a", "c"], ["a", "b", "c"]) and not ev.is_subsequence(
        ["c", "a"], ["a", "b", "c"]
    )
    extra_first = [{"tool": "list_open_alerts", "args": {}, "result": "x"}, *right]
    assert ev.score_case(case, extra_first)["passed"] is True  # extra calls in between are allowed


def test_the_report_has_a_row_for_every_case_and_the_summary_numbers():
    results = ev.run_all(never_uses_tools)
    text = ev.report(results, "fake")
    assert text.count("| PASS |") + text.count("| FAIL |") == 34 and "9 of 34 cases pass" in text
