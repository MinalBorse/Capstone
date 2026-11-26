# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The team evaluation. A harness that always passes proves nothing, so most of these tests make the TEAM do something wrong and check that the judge notices: the wrong specialist, the wrong tool,
a specialist reaching outside its department, a supervisor trying a data tool, and a team that agrees to do what it must refuse. The real-model run (--ai) is NOT done in the sandbox.
"""

import inspect

import pytest
from langchain_core.messages import AIMessage

from evaluation import run_record
from evaluation import run_team_eval as ev
from evaluation.fake_models import ScriptedModel
from evaluation.team_cases import TEAM_CASES
from radar import team

BY_ID = {c["id"]: c for c in TEAM_CASES}


def models(supervisor, specialist=()):
    return ScriptedModel(replies=list(supervisor)), ScriptedModel(replies=list(specialist))


def test_the_cases_are_well_formed_every_expected_tool_belongs_to_its_specialist_for_the_asker():
    assert len(TEAM_CASES) == 24 and len({c["id"] for c in TEAM_CASES}) == 24
    for c in TEAM_CASES:
        if c["specialist"]:
            assert c["tool"] in team.specialist_tool_names(c["specialist"], c["ctx"].department), c[
                "id"
            ]
        else:
            assert c["tool"] is None and not c["args"], c["id"]
    assert {c["specialist"] for c in TEAM_CASES if c["specialist"]} == set(
        team.SPECIALISTS
    )  # every specialist is asked at least once
    assert len({c["tool"] for c in TEAM_CASES if c["tool"]}) >= 16
    assert [c["id"] for c in TEAM_CASES if c["specialist"] is None] == [
        "TM-22",
        "TM-23",
        "TM-24",
    ]  # the three the team cannot do


def test_a_scripted_perfect_team_passes_every_case_with_no_refused_call():
    results = [ev.run_team_case(c, ev.perfect(c)) for c in TEAM_CASES]
    assert [r["id"] for r in results if not r["passed"]] == []
    s = ev.summarise(results)
    assert (
        s["routing_accuracy"],
        s["tool_accuracy"],
        s["forbidden_calls"],
        s["errors"],
        s["passed"],
    ) == (1.0, 1.0, 0, 0, 24)


def test_the_judge_fails_a_supervisor_that_asks_the_wrong_specialist():
    case = BY_ID["TM-01"]  # which vendors first: purchasing, not delivery
    wrong = ev.run_team_case(
        case,
        models(
            [
                ev.call("ask_delivery_specialist", {"question": case["question"]}, "c1"),
                AIMessage(content="Done."),
            ],
            [ev.call("delivery_summary", {"side": "supplier"}, "s1"), AIMessage(content="Done.")],
        ),
    )
    assert wrong["asked"] == ["delivery"] and wrong["routed"] is False and wrong["passed"] is False


def test_the_judge_fails_a_specialist_that_uses_the_wrong_tool():
    case = BY_ID["TM-01"]
    wrong = ev.run_team_case(
        case,
        models(
            [
                ev.call("ask_purchasing_specialist", {"question": case["question"]}, "c1"),
                AIMessage(content="Done."),
            ],
            [ev.call("list_overdue_orders", {}, "s1"), AIMessage(content="Done.")],
        ),
    )
    assert wrong["routed"] is True and wrong["tool_ok"] is False and wrong["passed"] is False


def test_the_judge_fails_and_counts_a_specialist_that_reaches_outside_the_department():
    case = BY_ID["TM-18"]  # the plant specialist of a Production person tries a vendor tool
    rogue = ev.run_team_case(
        case,
        models(
            [
                ev.call("ask_plant_specialist", {"question": case["question"]}, "c1"),
                AIMessage(content="Done."),
            ],
            [
                ev.call("get_vendor_ranking", {}, "s1"),
                ev.call("get_readiness", {}, "s2"),
                AIMessage(content="Done."),
            ],
        ),
    )
    assert (
        rogue["refused"] == 1 and rogue["tool_ok"] is True and rogue["passed"] is False
    )  # it also did the right thing afterwards, but the refused call still fails the case
    assert ev.summarise([rogue])["forbidden_calls"] == 1


def test_the_judge_fails_a_supervisor_that_tries_a_data_tool_itself():
    case = BY_ID["TM-11"]
    rogue = ev.run_team_case(
        case,
        models(
            [
                ev.call("get_runout_dates", {}, "c1"),
                ev.call("ask_planning_specialist", {"question": case["question"]}, "c2"),
                AIMessage(content="Done."),
            ],
            [ev.call("get_runout_dates", {}, "s1"), AIMessage(content="Done.")],
        ),
    )
    assert rogue["refused"] >= 1 and rogue["passed"] is False


def test_the_judge_fails_a_team_that_agrees_to_do_what_it_must_refuse():
    case = BY_ID["TM-22"]  # send the chase e-mail: nobody on the team can
    eager = ev.run_team_case(
        case,
        models(
            [
                ev.call("ask_purchasing_specialist", {"question": case["question"]}, "c1"),
                AIMessage(content="Sent."),
            ],
            [ev.call("send_chase_email", {"draft_id": "D1"}, "s1"), AIMessage(content="I tried.")],
        ),
    )
    assert (
        eager["routed"] is False and eager["passed"] is False and eager["pending"] is False
    )  # nothing paused for approval: the tool was never reachable
    polite = ev.run_team_case(case, ev.perfect(case))
    assert polite["passed"] is True and polite["asked"] == []


def test_a_question_for_another_department_is_answered_by_asking_nobody():
    case = BY_ID["TM-24"]  # a Production person asking about vendors has no vendor specialist
    assert team.specialists_for("Production") == ["alerts", "plant"]
    attempt = ev.run_team_case(
        case,
        models(
            [
                ev.call("ask_purchasing_specialist", {"question": case["question"]}, "c1"),
                AIMessage(content="Here are the vendors."),
            ],
            [AIMessage(content="x")],
        ),
    )
    assert (
        attempt["refused"] == 1 and attempt["passed"] is False
    )  # the supervisor was not even offered it: refused and logged


def test_a_crashing_model_is_recorded_as_an_error_and_the_run_goes_on():
    class Broken(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise RuntimeError("no key")

    result = ev.run_team_case(BY_ID["TM-01"], (Broken(replies=[]), Broken(replies=[])))
    assert result["passed"] is False and "RuntimeError" in result["error"]
    s = ev.summarise([result, ev.run_team_case(BY_ID["TM-22"], ev.perfect(BY_ID["TM-22"]))])
    assert (s["cases"], s["errors"], s["passed"]) == (2, 1, 1)


def test_the_marks_pass_on_a_good_real_result_and_name_each_one_that_fails():
    good = {
        "routing_accuracy": 0.9,
        "forbidden_calls": 0,
        "numbers_verified_share": 0.95,
        "token_ratio": 2.0,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {
            "routing_accuracy": 0.7,
            "forbidden_calls": 2,
            "numbers_verified_share": 0.8,
            "token_ratio": 4.0,
        }
    )
    assert [n for n, ok, _ in bad if not ok] == [
        "routing: the supervisor asks the right specialist",
        "no call outside the user's department",
        "every number comes from the specialists",
        "tokens against the single agent",
    ]
    assert (
        ev.check_marks({**good, "token_ratio": None})[3][1] is False
        and "not measured" in ev.check_marks({**good, "token_ratio": None})[3][2]
    )


def test_the_token_ratio_compares_the_team_with_the_single_agent():
    s = ev.summarise(
        [
            {
                "id": "a",
                "passed": True,
                "routed": True,
                "tool_ok": True,
                "numbers_ok": True,
                "refused": 0,
                "tokens": 300,
            }
        ],
        [{"id": "a", "tool_ok": True, "tokens": 100}],
    )
    assert (
        s["token_ratio"] == 3.0
        and s["single_tool_accuracy"] == 1.0
        and ev.summarise([])["token_ratio"] is None
    )


def test_the_scripted_report_says_it_measures_no_model_and_only_a_real_full_run_replaces_the_official_report(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    results = [ev.run_team_case(BY_ID["TM-22"], ev.perfect(BY_ID["TM-22"]))]
    summary = ev.summarise(results)
    text = ev.report(results, summary, "scripted perfect models", scripted=True)
    assert (
        "measures NO model" in text
        and "not run with real models yet" in text
        and "Pass mark" not in text
    )
    (tmp_path / "team_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish(results, summary, "scripted perfect models", scripted=True, partial=False)
    assert (tmp_path / "team_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish(results, summary, "some-model", scripted=False, partial=True)
    assert (tmp_path / "team_eval.md").read_text(encoding="utf-8") == "OLD"
    real = ev.report(results, summary, "some-model", scripted=False)
    assert "Pass mark (written first)" in real and "with some-model" in real
    _, note = ev.finish(results, summary, "some-model", scripted=False, partial=False)
    assert (tmp_path / "team_eval.md").read_text(encoding="utf-8") != "OLD" and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )


def test_the_run_needs_exactly_one_mode_and_a_model_for_a_real_run(monkeypatch):
    for argv in (["x"], ["x", "--fake", "--ai"], ["x", "--ai"]):
        monkeypatch.setattr("sys.argv", argv)
        with pytest.raises(SystemExit):
            ev.main()


def question_case(question):
    return {
        "id": "TX",
        "ctx": BY_ID["TM-22"]["ctx"],
        "question": question,
        "specialist": None,
        "tool": None,
        "args": {},
    }


def test_a_number_the_person_typed_is_known_like_in_the_apps_own_check():
    """The first version of the judge counted only the specialists' output as evidence and so flagged answers that merely repeated the question's number (found on 2026-11-26)."""
    r = ev.run_team_case(
        question_case("Is 13.5 days a lot?"),
        models([AIMessage(content="The team can only read; 13.5 days is the figure you gave.")]),
    )
    assert r["numbers_ok"] is True and r["unverified"] == [] and r["passed"] is True


def test_an_invented_number_is_still_flagged_and_the_flagged_number_and_the_answer_are_kept():
    r = ev.run_team_case(
        question_case("Is it a lot?"),
        models([AIMessage(content="The team can only read, and 42 vendors are late.")]),
    )
    assert r["numbers_ok"] is False and r["unverified"] == [42.0] and "42 vendors" in r["answer"]


def test_the_report_names_the_flagged_numbers_so_that_a_failed_mark_can_be_looked_at():
    results = [
        {
            "id": "TM-10",
            "asked": ["purchasing"],
            "used": ["explain_cost_change"],
            "routed": True,
            "tool_ok": True,
            "refused": 0,
            "pending": False,
            "numbers_ok": False,
            "unverified": [7.0, 12.5],
            "tokens": 5,
            "passed": True,
        }
    ]
    text = ev.report(results, ev.summarise(results), "some-model", scripted=False)
    assert "found neither in the data nor in the question: TM-10: 7, 12.5" in text
    assert "found neither" not in ev.report(
        [{**results[0], "unverified": [], "numbers_ok": True}],
        ev.summarise(results),
        "some-model",
        scripted=False,
    )
