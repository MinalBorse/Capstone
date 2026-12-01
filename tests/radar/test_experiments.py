# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The three experiments (model shortlist, model settings, agent versus graph) and the 17 hard cases.

YOU run them against real models. These tests check that the machinery is right, with stand-in models and made-up numbers:
the cases are well-formed, the selection and decision rules do exactly what was written down in evaluation/experiment_targets.py,
and the scoring cannot be fooled. Nothing here says anything about how good a real model is.
"""

import os

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from evaluation import experiment_targets as targets
from evaluation import run_agent_vs_graph as avg
from evaluation import run_model_shortlist as short
from evaluation import run_settings_experiment as rse
from evaluation.fake_models import ScriptedModel
from evaluation.toolcall_cases import CASES
from evaluation.toolcall_hard_cases import HARD_CASES
from radar import service
from radar.agent import build_radar_agent
from radar.alerts import Alert
from radar.departments import ALL_TOOLS
from radar.tools import RADAR_TOOLS

TOOL_ARGS = {tool.name: set(tool.args) for tool in RADAR_TOOLS}


def perfect(case):
    replies = [
        AIMessage(content="", tool_calls=[{"name": c["name"], "args": c["args"], "id": f"p{i}"}])
        for i, c in enumerate(case["calls"])
    ]
    return ScriptedModel(replies=[*replies, AIMessage(content="Done.")])


def silent(case):
    return ScriptedModel(replies=[AIMessage(content="I would rather just talk.")])


# ---------------------------------------------------------------- the hard cases
def test_the_hard_cases_are_well_formed_and_cover_every_theme():
    assert len(HARD_CASES) == 17 and len({c["id"] for c in HARD_CASES}) == 17
    assert not {c["id"] for c in HARD_CASES} & {
        c["id"] for c in CASES
    }  # no clash with the 46 basic cases
    assert {c["theme"] for c in HARD_CASES} == {
        "paraphrase",
        "german",
        "typos",
        "vague",
        "multi-step",
    }
    assert (
        all(c["tier"] == "hard" for c in HARD_CASES)
        and sum(c["theme"] == "german" for c in HARD_CASES) == 5
    )


def test_every_hard_case_refers_to_real_tools_and_real_parameters():
    for case in HARD_CASES:
        for step in case["calls"]:
            assert step["name"] in ALL_TOOLS, case["id"]
            assert set(step["args"]) <= TOOL_ARGS[step["name"]], (case["id"], step["args"])
        for tool, expected in case["check"].items():
            assert set(expected) <= TOOL_ARGS[tool], (case["id"], tool)
        assert set(case["forbid"]) <= ALL_TOOLS, case["id"]


def test_a_perfect_model_passes_every_hard_case_and_a_silent_one_passes_only_the_two_that_expect_no_call():
    assert all(r["passed"] for r in short.run_model(perfect, HARD_CASES))
    silent_results = short.run_model(silent, HARD_CASES)
    assert sorted(r["id"] for r in silent_results if r["passed"]) == [
        "HC-14",
        "HC-17",
    ]  # the vague question and the forbidden German one


# ---------------------------------------------------------------- the model shortlist
def row(name, basic=1.0, hard=1.0, cost=0.01, seconds=2.0, forbidden=0, errors=0):
    tier = lambda rate, n: {"pass_rate": rate, "passed": round(rate * n), "cases": n}  # noqa: E731
    summary = {
        "tiers": {"basic": tier(basic, 34), "hard": tier(hard, 17)},
        "themes": {"german": {"pass_rate": hard}},
        "forbidden_calls": forbidden,
        "errors": errors,
        "total_cost": cost,
        "avg_seconds": seconds,
        "cases": 51,
    }
    return {"model": name, "results": [], "summary": summary}


def test_the_cheapest_eligible_model_wins():
    rows = [
        row("expensive", cost=0.05),
        row("cheap", cost=0.01),
        row("cheapest-but-weak", cost=0.001, hard=0.70),
    ]
    assert short.choose_model(rows)["model"] == "cheap"


def test_a_tie_on_cost_goes_to_the_faster_model():
    assert (
        short.choose_model(
            [row("slow", cost=0.01, seconds=9.0), row("fast", cost=0.01, seconds=3.0)]
        )["model"]
        == "fast"
    )


def test_a_forbidden_call_or_a_crash_disqualifies_even_the_cheapest_model():
    rows = [
        row("cheapest", cost=0.0001, forbidden=1),
        row("crashy", cost=0.0002, errors=1),
        row("safe", cost=0.02),
    ]
    assert short.choose_model(rows)["model"] == "safe"
    assert (
        "1 forbidden tool call" in short.failures_of_rule(rows[0]["summary"])[0]
        and "1 crashed case" in short.failures_of_rule(rows[1]["summary"])[0]
    )


def test_an_unknown_cost_is_never_called_the_cheapest():
    assert (
        short.choose_model([row("unknown", cost=None), row("known", cost=0.5)])["model"] == "known"
    )


def test_the_thresholds_are_exactly_the_ones_written_down_first():
    at_the_line = row(
        "edge",
        basic=targets.SHORTLIST["min_basic_pass_rate"],
        hard=targets.SHORTLIST["min_hard_pass_rate"],
    )
    assert short.failures_of_rule(at_the_line["summary"]) == []
    assert short.failures_of_rule(row("a", basic=0.94)["summary"]) and short.failures_of_rule(
        row("b", hard=0.79)["summary"]
    )


def test_when_nobody_qualifies_the_report_says_so_and_names_the_reasons():
    text = short.report([row("weak", hard=0.5), row("also-weak", basic=0.8)])
    assert (
        "No model qualifies" in text
        and "hard cases 50%, needs 80%" in text
        and "basic cases 80%, needs 95%" in text
    )


def test_a_tie_at_one_hundred_percent_is_called_out_as_cases_that_are_too_easy():
    text = short.report([row("a", cost=0.02), row("b", cost=0.01)])
    assert "still too easy to separate them" in text and "**b** is the cheapest" in text


def test_the_whole_pipeline_with_stand_in_models_picks_the_perfect_one():
    rows = short.evaluate_models({"perfect": perfect, "silent": silent})
    assert short.choose_model(rows)["model"] == "perfect"
    assert short.failures_of_rule(rows[1]["summary"]) and not short.failures_of_rule(
        rows[0]["summary"]
    )
    assert (
        rows[0]["summary"]["tiers"]["basic"]["cases"] == len(CASES) == 47
        and rows[0]["summary"]["tiers"]["hard"]["cases"] == 17
    )


# ---------------------------------------------------------------- the settings experiment
def profile(hard_pass, cost, seconds):
    """Made-up results for 10 basic and 10 hard cases."""
    results = []
    for tier in ("basic", "hard"):
        for i in range(10):
            results.append(
                {
                    "tier": tier,
                    "passed": (i < hard_pass * 10) if tier == "hard" else True,
                    "tools_ok": None,
                    "args_ok": None,
                    "forbidden": [],
                    "steps": 1,
                    "tokens": 100,
                    "seconds": seconds,
                    "cost": cost / 20,
                    "error": None,
                }
            )
    return results


PROFILES = {
    (): (0.8, 1.00, 10.0),  # the default
    (("temperature", 0.7),): (0.8, 0.90, 9.5),  # saves only about 10 percent
    (("reasoning_effort", "low"),): (0.8, 0.60, 6.0),  # same quality, 40 percent cheaper: adopted
    (("reasoning_effort", "high"),): (0.9, 2.00, 20.0),  # better but twice the cost: not a saving
}


def fake_run_model(profiles):
    return lambda factory, cases=None: profile(*profiles[tuple(sorted(factory(None).items()))])


def test_the_grid_runs_every_setting_several_times_and_aggregates(monkeypatch):
    monkeypatch.setattr(rse, "run_model", fake_run_model(PROFILES))
    rows = rse.run_grid(lambda settings: settings, repeats=3)
    assert [r["setting"] for r in rows] == [name for name, _ in rse.GRID] and all(
        r["repeats"] == 3 for r in rows
    )
    assert (
        rows[0]["hard_mean"] == pytest.approx(0.8)
        and rows[2]["cost"] == pytest.approx(0.60)
        and rows[3]["hard_mean"] == pytest.approx(0.9)
    )


def test_only_the_setting_that_keeps_quality_and_saves_enough_is_adopted(monkeypatch):
    monkeypatch.setattr(rse, "run_model", fake_run_model(PROFILES))
    decision = rse.decide(rse.run_grid(lambda settings: settings, repeats=3))
    by_name = {v["setting"]: v for v in decision["verdicts"]}
    assert (
        by_name["reasoning effort low"]["adopt"]
        and decision["choice"] == "reasoning effort low"
        and decision["changed"]
    )
    assert (
        not by_name["temperature 0.7"]["adopt"]
        and "saves only" in by_name["temperature 0.7"]["why_not"][0]
    )
    assert not by_name["reasoning effort high"][
        "adopt"
    ]  # better quality is not the question; it costs twice as much
    # A setting that costs MORE is not said to "save only -100%" (the first real run printed "saves only -27%", 2026-12-01)
    why = " ".join(by_name["reasoning effort high"]["why_not"])
    assert (
        "saves nothing:" in why and "dearer or slower at best" in why and "saves only -" not in why
    )


def test_a_cheaper_setting_that_hurts_quality_is_rejected(monkeypatch):
    worse = {
        **PROFILES,
        (("reasoning_effort", "low"),): (0.5, 0.30, 3.0),
    }  # 70 percent cheaper but 30 points worse
    monkeypatch.setattr(rse, "run_model", fake_run_model(worse))
    decision = rse.decide(rse.run_grid(lambda settings: settings, repeats=3))
    low = next(v for v in decision["verdicts"] if v["setting"] == "reasoning effort low")
    assert (
        not low["adopt"]
        and "drops 30.0 points" in low["why_not"][0]
        and decision["choice"] == "default (temperature 0)"
        and not decision["changed"]
    )


def test_too_few_repeats_unknown_costs_and_zero_costs_are_handled(monkeypatch):
    monkeypatch.setattr(rse, "run_model", fake_run_model(PROFILES))
    few = rse.decide(rse.run_grid(lambda settings: settings, repeats=2))
    assert all(not v["adopt"] and "only 2 repeats" in v["why_not"][0] for v in few["verdicts"])
    assert (
        rse.saving(None, 1.0) is None
        and rse.saving(1.0, None) is None
        and rse.saving(0, 1.0) is None
        and rse.saving(2.0, 1.0) == pytest.approx(0.5)
    )


def test_the_settings_report_names_the_decision_and_warns_about_noise(monkeypatch):
    noisy = dict(PROFILES)
    monkeypatch.setattr(rse, "run_model", fake_run_model(noisy))
    rows = rse.run_grid(lambda settings: settings, repeats=3)
    rows[1]["hard_min"], rows[1]["hard_max"] = (
        0.6,
        0.9,
    )  # one setting varied by 30 points between runs
    text = rse.report(rows, rse.decide(rows), "stand-in")
    assert (
        "**reasoning effort low** (a change from the default)" in text
        and "temperature 0.7 varied by 10 points or more" in text
    )


# ---------------------------------------------------------------- agent versus graph
ALERT = Alert(
    alert_id="PRICE_JUMP:V07|R10:2026-06-04",
    alert_type="PRICE_JUMP",
    entity="V07|R10",
    department="Purchasing",
    severity="urgent",
    first_detected="2026-06-04",
    message="Price of R10 from V07 is 15% above the usual price.",
    evidence={"change_pct": 0.15},
)
CASE = {
    "dataset": "dev",
    "alert": ALERT,
    "incident": "I4",
    "truth": "price_increase",
    "graph": "price_increase",
    "graph_correct": True,
}


@pytest.mark.parametrize(
    "answer,label",
    [
        ("It is the vendor.\nCAUSE: price_increase", "price_increase"),
        ("cause: Bad_Batch", "bad_batch"),
        (
            "CAUSE: bad_batch\nOn reflection:\nCAUSE: master_data_error",
            "master_data_error",
        ),  # the LAST line counts
        ("CAUSE: made_up_label", None),
        ("I think it is the price.", None),
        (None, None),
    ],
)
def test_the_cause_label_is_read_from_the_last_cause_line_and_must_be_one_of_the_five(
    answer, label
):
    assert avg.parse_label(answer) == label


def scripted(answer):
    return ScriptedModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_alert_details", "args": {"alert_id": ALERT.alert_id}, "id": "a"}
                ],
            ),
            AIMessage(content=answer),
        ]
    )


def test_the_agent_arm_scores_right_wrong_and_unformatted_answers():
    right = avg.ask_agent(CASE, scripted("The vendor raised the price.\nCAUSE: price_increase"))
    wrong = avg.ask_agent(CASE, scripted("Looks like a bad delivery.\nCAUSE: bad_batch"))
    unformatted = avg.ask_agent(CASE, scripted("I think it is the price."))
    assert right["agent_correct"] and not right["label_missing"] and right["steps"] == 1
    assert (
        not wrong["agent_correct"] and not wrong["label_missing"] and wrong["agent"] == "bad_batch"
    )
    assert (
        not unformatted["agent_correct"]
        and unformatted["label_missing"]
        and unformatted["agent"] is None
    )


def test_a_crash_is_a_wrong_answer_and_not_a_stopped_experiment():
    class Broken(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise RuntimeError("the network is down")

    out = avg.ask_agent(CASE, Broken(replies=[]))
    assert (
        not out["agent_correct"] and out["label_missing"] and "the network is down" in out["error"]
    )


def test_the_plain_agent_cannot_use_the_investigation_graph():
    assert (
        "investigate_alert" not in {t.name for t in avg.PLAIN_TOOLS}
        and len(avg.PLAIN_TOOLS) == len(RADAR_TOOLS) - 1
    )
    tricky = ScriptedModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "investigate_alert", "args": {"alert_id": ALERT.alert_id}, "id": "x"}
                ],
            ),
            AIMessage(content="CAUSE: price_increase"),
        ]
    )
    agent = build_radar_agent(model=tricky, checkpointer=InMemorySaver(), tools=avg.PLAIN_TOOLS)
    out = service.ask(agent, "Which cause?", "no-graph", avg.EVALUATOR)
    assert (
        "not a valid tool" in str(out["steps"][0]["result"]).lower()
    )  # the model asked for it and was refused


def rows_with(agent_correct, graph_correct, n=10, cost=0.01, missing=0):
    return [
        {
            "graph_correct": i < graph_correct,
            "agent_correct": i < agent_correct,
            "agent": "x",
            "graph": "x",
            "label_missing": i < missing,
            "steps": 4,
            "tokens": 3000,
            "seconds": 8.0,
            "cost": cost,
            "used_graph_tool": False,
        }
        for i in range(n)
    ]


def test_the_three_hypotheses_are_judged_exactly_as_written_down_first():
    ok = avg.judge({"dev": avg.summarise(rows_with(agent_correct=8, graph_correct=9), True)})
    assert (
        ok["H1_accuracy"][0][1] and ok["H2_cost"][0][1] and ok["H3_format"][0][1]
    )  # a gap of exactly 10 points is allowed
    worse = avg.judge(
        {"dev": avg.summarise(rows_with(agent_correct=6, graph_correct=9, missing=3), True)}
    )
    assert not worse["H1_accuracy"][0][1] and not worse["H3_format"][0][1]
    unknown_cost = avg.judge({"dev": avg.summarise(rows_with(8, 9, cost=None), True)})
    assert unknown_cost["H2_cost"][0][1] is None


def test_the_reports_for_both_modes():
    full = avg.report(
        {"dev": avg.summarise(rows_with(8, 9), True)},
        avg.judge({"dev": avg.summarise(rows_with(8, 9), True)}),
        True,
        "stand-in",
    )
    assert (
        "H1_accuracy on dev: **PASS**" in full
        and "which must be 0: 0" in full
        and "Agent cost per alert" in full
    )
    graph_only = avg.report({"dev": avg.summarise(rows_with(0, 9), False)}, {}, False)
    assert "Graph arm only" in graph_only and "none (graph only)" in graph_only


@pytest.mark.skipif(
    not os.getenv("RADAR_SLOW_TESTS"),
    reason="a replay takes about 20 seconds per dataset; run with RADAR_SLOW_TESTS=1",
)
def test_the_graph_arm_reproduces_the_backtest_numbers_in_the_readme():
    cases = avg.build_cases("dev")
    assert (
        len(cases) == 15
        and round(sum(c["graph_correct"] for c in cases) / len(cases), 2)
        == 1.0  # was 0.93 before the cause finder change of 2026-11-25
    )


# ---------------------------------------------------------------- a wrong model name must never look like a bad model
# Real incident: the example commands were run with the placeholders MODEL_A, MODEL_B, MODEL_C. Every call failed, and the report said
# "3% basic, 0% hard", which looks like a bad model. The truth was "the model was never reached".
class Unreachable(ScriptedModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise RuntimeError("Error code: 400 - 'MODEL_A is not a valid model ID'")


def working():
    return ScriptedModel(replies=[])  # answers OK. to everything


def test_the_preflight_passes_a_working_model_and_explains_a_broken_one():
    from evaluation import preflight

    assert preflight.check_model(working()) is None
    problem = preflight.check_model(Unreachable(replies=[]))
    assert (
        "MODEL_A is not a valid model ID" in problem and "model name is probably wrong" in problem
    )
    assert "API key" in preflight.hint_for(
        "Error code: 401 - Unauthorized"
    ) and "cannot be reached" in preflight.hint_for("Connection error.")
    assert (
        "Too many requests" in preflight.hint_for("Error 429 rate limit")
        and preflight.hint_for("something else") == ""
    )
    usable, failed = preflight.split_usable({"good": working(), "MODEL_A": Unreachable(replies=[])})
    assert list(usable) == ["good"] and list(failed) == ["MODEL_A"]


def test_a_missing_key_stops_the_run_with_the_real_message_and_not_a_traceback():
    from app.config import ConfigError
    from evaluation import preflight

    def no_key():
        raise ConfigError("Your OpenRouter API key is missing or invalid.")

    with pytest.raises(SystemExit, match="API key is missing"):
        preflight.build(no_key)


def test_the_report_says_that_nearly_every_case_crashing_means_a_setup_problem_and_shows_the_error():
    rows = short.evaluate_models({"MODEL_A": lambda case: Unreachable(replies=[])})
    summary = rows[0]["summary"]
    assert (
        summary["errors"] == len(CASES) + len(HARD_CASES) - 1 == 63
        and summary["tiers"]["basic"]["passed"] == 1
    )  # only the guard case passes: it never needs a model
    text = short.report(rows)
    assert (
        "Crashed cases" in text
        and "says nothing about the model" in text
        and "MODEL_A is not a valid model ID" in text
    )
    assert "setup problem and not at the model" in text and short.choose_model(rows) is None


def test_a_few_crashes_are_listed_but_not_called_a_setup_problem():
    weak = row("flaky", basic=0.9, errors=2)
    weak["errors_seen"] = ["TimeoutError: the call took too long"]
    text = short.report([weak, row("fine", cost=0.01)])
    assert (
        "2 of 51 cases crashed" in text
        and "TimeoutError" in text
        and "says nothing about the model" not in text
    )
    assert "**fine** is the cheapest" in text


def test_the_shortlist_command_skips_an_unreachable_model_and_runs_the_others(
    monkeypatch, tmp_path, capsys
):
    import sys

    import app.llm

    monkeypatch.setattr(short, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_model_shortlist.py", "--models", "REAL_ONE,MODEL_A"])
    monkeypatch.setattr(
        app.llm,
        "get_llm",
        lambda name=None: working() if name == "REAL_ONE" else Unreachable(replies=[]),
    )
    short.main()
    text = (tmp_path / "model_shortlist.md").read_text(encoding="utf-8")
    assert (
        "SKIPPED MODEL_A" in capsys.readouterr().out
        and "Models that were not run" in text
        and "| REAL_ONE |" in text
        and "| MODEL_A |" not in text
    )


def test_the_shortlist_command_writes_no_result_file_when_no_model_can_be_reached(
    monkeypatch, tmp_path
):
    import sys

    import app.llm

    monkeypatch.setattr(short, "RESULTS", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["run_model_shortlist.py", "--models", "MODEL_A,MODEL_B,MODEL_C"]
    )
    monkeypatch.setattr(app.llm, "get_llm", lambda name=None: Unreachable(replies=[]))
    with pytest.raises(SystemExit, match="no result file was written"):
        short.main()
    assert not (tmp_path / "model_shortlist.md").exists()


def settings_rows():
    base = {"repeats": 3, "hard_min": 0.8, "hard_max": 0.8, "all_mean": 0.9, "tokens": 100.0}
    return [
        {
            **base,
            "setting": "default (temperature 0)",
            "hard_mean": 0.8,
            "seconds": 10.0,
            "cost": 1.0,
        },
        {**base, "setting": "temperature 0.7", "hard_mean": 0.8, "seconds": 9.5, "cost": 0.9},
        {**base, "setting": "reasoning effort low", "hard_mean": 0.8, "seconds": 6.0, "cost": 0.6},
    ]


def test_the_settings_command_skips_a_setting_the_model_rejects_and_says_so(monkeypatch, tmp_path):
    import sys

    import app.llm

    seen = []
    monkeypatch.setattr(rse, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_settings_experiment.py", "--model", "REAL_ONE"])
    monkeypatch.setattr(
        app.llm,
        "get_llm",
        lambda model=None, **settings: (
            Unreachable(replies=[]) if settings.get("reasoning_effort") == "high" else working()
        ),
    )
    monkeypatch.setattr(
        rse,
        "run_grid",
        lambda model_for, repeats, grid, cases: (
            seen.append([name for name, _ in grid]) or settings_rows()
        ),
    )
    rse.main()
    text = (tmp_path / "settings_experiment.md").read_text(encoding="utf-8")
    assert "reasoning effort high" not in seen[0] and len(seen[0]) == 3
    assert "Settings that were not run" in text and "**reasoning effort high**: SKIPPED" in text


def test_the_settings_command_writes_nothing_when_even_the_default_cannot_run(
    monkeypatch, tmp_path
):
    import sys

    import app.llm

    monkeypatch.setattr(rse, "RESULTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_settings_experiment.py", "--model", "MODEL_A"])
    monkeypatch.setattr(app.llm, "get_llm", lambda model=None, **settings: Unreachable(replies=[]))
    with pytest.raises(SystemExit, match="no result file was written"):
        rse.main()
    assert not (tmp_path / "settings_experiment.md").exists()


def test_the_agent_versus_graph_command_stops_before_any_work_when_the_model_is_unreachable(
    monkeypatch, tmp_path
):
    import sys

    import app.llm

    monkeypatch.setattr(avg, "RESULTS", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["run_agent_vs_graph.py", "--model", "MODEL_A", "--datasets", "dev"]
    )
    monkeypatch.setattr(app.llm, "get_llm", lambda name=None: Unreachable(replies=[]))
    with pytest.raises(SystemExit, match="could not answer a test question"):
        avg.main()  # fast: it stops before the 20-second replay
    assert not (tmp_path / "agent_vs_graph.md").exists()


# ---------------------------------------------------------------- the per-alert view and the step limit (added 2026-11-26 after a 3-alert trial showed 0% and 12.3 steps on average)
def test_an_agent_that_never_stops_is_recorded_as_cut_off_by_the_step_limit_and_one_that_answers_is_not():
    from tests.fake_model import tool_call

    class Broken(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise RuntimeError("the network is down")

    endless = ScriptedModel(
        replies=[tool_call("search_glossary", {"query": f"term {n}"}, f"c{n}") for n in range(40)]
    )
    cut = avg.ask_agent(CASE, endless)
    assert (
        cut["stopped_by_limit"] is True
        and cut["label_missing"] is True
        and cut["agent"] is None
        and "I stopped because" in cut["answer"]
    )
    answered = avg.ask_agent(CASE, scripted("The vendor raised the price.\nCAUSE: price_increase"))
    assert answered["stopped_by_limit"] is False and "CAUSE: price_increase" in answered["answer"]
    assert (
        avg.ask_agent(CASE, Broken(replies=[]))["stopped_by_limit"] is False
    )  # a crash is not a cut-off


def agent_rows():
    return [
        {
            **CASE,
            "dataset": "dev",
            "graph": "price_increase",
            "graph_correct": True,
            "agent": None,
            "agent_correct": False,
            "label_missing": True,
            "steps": 12,
            "tokens": 30000,
            "seconds": 20.0,
            "cost": 0.002,
            "answer": "I stopped because this took more than 12 steps.",
            "stopped_by_limit": True,
        },
        {
            **CASE,
            "dataset": "dev",
            "graph": "price_increase",
            "graph_correct": True,
            "agent": "bad_batch",
            "agent_correct": False,
            "label_missing": False,
            "steps": 7,
            "tokens": 20000,
            "seconds": 12.0,
            "cost": 0.001,
            "answer": "Looks like scrap.\nCAUSE: bad_batch",
            "stopped_by_limit": False,
        },
    ]


def test_the_report_shows_each_alert_what_the_agent_said_and_how_many_were_cut_off():
    rows = agent_rows()
    summaries = {"dev": avg.summarise(rows, True)}
    assert summaries["dev"]["step_limit_stops"] == 1
    text = avg.report(summaries, avg.judge(summaries), True, "some-model", rows, 12)
    assert "cut off by the step limit in 1 of 2 alerts" in text and "the limit was 12 steps" in text
    assert (
        "| dev | " in text
        and "(no valid label)" in text
        and "| bad_batch |" in text
        and "Looks like scrap." in text
    )
    plain = avg.report(
        summaries, avg.judge(summaries), True, "some-model"
    )  # without rows the report is as before
    assert "Alert by alert" not in plain and "cut off by the step limit in 1 of 2" in plain


def test_a_second_step_limit_is_applied_only_when_asked_and_the_apps_own_stays_otherwise(
    monkeypatch,
):
    from radar import service

    monkeypatch.setattr(service, "MAX_AGENT_STEPS", 12)
    assert avg.apply_step_limit(0) == 12 and service.MAX_AGENT_STEPS == 12
    assert avg.apply_step_limit(30) == 30 and service.MAX_AGENT_STEPS == 30


# ---------------------------------------------------------------- the amendment: the agent is not told to use a tool it was not given (2026-11-26)
def test_the_agent_arm_is_not_told_to_use_the_investigation_tool_and_the_real_prompt_is_restored():
    from langchain_core.messages import SystemMessage

    from radar import middleware
    from radar.context import RadarContext

    seen = []

    class Recorder(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            seen.append(" ".join(str(m.content) for m in messages if isinstance(m, SystemMessage)))
            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    original = middleware.get_radar_prompt
    out = avg.ask_agent(
        CASE, Recorder(replies=[AIMessage(content="Price.\nCAUSE: price_increase")])
    )
    assert out["agent_correct"] is True and seen
    assert "investigate_alert" not in seen[0] and "read its details and check the data" in seen[0]
    assert middleware.get_radar_prompt is original  # the app's own instructions are back
    assert "investigate_alert" in original(
        RadarContext("x", "X", "admin", "All")
    )  # and they still name the tool for the real app


def test_the_replaced_line_is_checked_before_a_run_and_the_report_says_which_instructions_were_used(
    monkeypatch,
):
    avg.check_instructions()  # passes now: the app's instructions contain the line
    monkeypatch.setattr(avg, "get_radar_prompt", lambda ctx: "some other instructions")
    with pytest.raises(SystemExit):
        avg.check_instructions()
    rows = [
        {
            **CASE,
            "dataset": "dev",
            "graph": "price_increase",
            "graph_correct": True,
            "agent": "price_increase",
            "agent_correct": True,
            "label_missing": False,
            "steps": 5,
            "tokens": 20000,
            "seconds": 10.0,
            "cost": 0.001,
            "answer": "CAUSE: price_increase",
            "stopped_by_limit": False,
        }
    ]
    summaries = {"dev": avg.summarise(rows, True)}
    assert "the line telling the agent to use the investigation tool is replaced" in avg.report(
        summaries, avg.judge(summaries), True, "m", rows, 12
    )
    assert "Agent instructions" not in avg.report(
        {"dev": avg.summarise(rows, False)}, {}, False
    )  # the free graph-only report does not claim it


# ---------------------------------------------------------------- the second amendment: the agent reads the database of the alert's own dataset (2026-11-26)
def test_each_alert_is_investigated_on_its_own_datasets_database_and_the_app_setting_is_restored():
    from radar import config

    seen = []

    class Recorder(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            seen.append(config.EBIKE_DB_PATH.name)
            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    before = config.EBIKE_DB_PATH
    for dataset in ("heldout", "dev"):
        avg.ask_agent(
            {**CASE, "dataset": dataset},
            Recorder(replies=[AIMessage(content="Price.\nCAUSE: price_increase")]),
        )
    assert seen == ["ebike_heldout.duckdb", "ebike_dev.duckdb"]
    assert before == config.EBIKE_DB_PATH  # the setting is back after each alert
    seen.clear()
    without_dataset = {key: value for key, value in CASE.items() if key != "dataset"}
    avg.ask_agent(
        without_dataset, Recorder(replies=[AIMessage(content="Price.\nCAUSE: price_increase")])
    )  # no dataset: the app's own setting stays
    assert seen == [before.name]


def test_the_database_setting_is_restored_even_when_the_agent_crashes():
    from radar import config

    class Broken(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise RuntimeError("the network is down")

    before = config.EBIKE_DB_PATH
    out = avg.ask_agent({**CASE, "dataset": "heldout"}, Broken(replies=[]))
    assert out["error"] and before == config.EBIKE_DB_PATH
    with avg.dataset_database("validation"):
        assert config.EBIKE_DB_PATH.name == "ebike_validation.duckdb"
    assert before == config.EBIKE_DB_PATH


def test_the_report_says_that_each_alert_is_investigated_on_its_own_dataset():
    rows = [
        {
            **CASE,
            "dataset": "dev",
            "graph": "price_increase",
            "graph_correct": True,
            "agent": "price_increase",
            "agent_correct": True,
            "label_missing": False,
            "steps": 5,
            "tokens": 20000,
            "seconds": 10.0,
            "cost": 0.001,
            "answer": "CAUSE: price_increase",
            "stopped_by_limit": False,
        }
    ]
    summaries = {"dev": avg.summarise(rows, True)}
    text = avg.report(summaries, avg.judge(summaries), True, "m", rows, 12)
    assert (
        "every alert is investigated on the database of its own dataset" in text
        and "heldout agent numbers from before the amendment are void" in text
    )
