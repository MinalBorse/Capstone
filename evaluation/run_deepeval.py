# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_deepeval.py - an AI JUDGE (the DeepEval library) scores the assistant's answers for what plain code cannot score

    uv run python evaluation/run_deepeval.py --fake                                              (scripted answers and a stand-in judge: free, tries the pipeline, measures NOTHING)
    uv run python evaluation/run_deepeval.py --ai --judge-model "~google/gemini-flash-latest"    (the app's model answers, ANOTHER family judges: YOU run this, it needs your key)
    uv run python evaluation/run_deepeval.py --ai --judge-model SLUG --only TM-01,TM-11          (a few questions, to see the cost first)

TWO MEASURES, both from 0 to 1:
    faithfulness      is every claim of the answer supported by what the tools returned?  (the app's own check covers only NUMBERS: this one reads the sentences)
                      counted STRICTLY: a claim the tool results do not mention counts against the answer, not only a claim they contradict
    answer relevancy  does the answer address the question that was asked?

THE ANSWERS: the 21 questions of evaluation/team_cases.py that the assistant may answer, asked to the single assistant, each as its own department's person. The judge sees the question, the answer
and the tool results of that answer. THE JUDGE MUST BE ANOTHER MODEL FAMILY than the app's (a model must not mark its own work): the run refuses the same family unless --allow-same-family is given.

THE JUDGE IS CHECKED TOO. An AI judge can be wrong, so the run adds CONTROLS made from the first real answers: the same answer with a false claim planted in it (the judge must score it LOWER
for faithfulness) and an off-topic answer (the judge must score it BELOW 0.5 for relevancy). If the judge misses them, its scores on the real answers prove nothing, and two marks say so.

The pass marks are DEEPEVAL in evaluation/simulation_targets.py, written before this file existed. Only a REAL run of ALL questions replaces the official report (deepeval.md and .json).
"""

import argparse
import json
import os
import re
import statistics
import sys
import typing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DEEPEVAL_TELEMETRY_OPT_OUT", "YES"
)  # DeepEval must not send usage data: this has to be set BEFORE it is imported

from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from evaluation import run_record  # noqa: E402  every run is saved; only a full, real run replaces the official report
from evaluation.fake_models import ScriptedModel  # noqa: E402
from evaluation.simulation_targets import DEEPEVAL as MARKS  # noqa: E402  the pass marks, written first
from evaluation.team_cases import TEAM_CASES  # noqa: E402
from radar import agent as agent_module  # noqa: E402
from radar import service  # noqa: E402
from radar.departments import allowed_tools  # noqa: E402
from radar.prompts import get_radar_prompt  # noqa: E402
from radar.tools import RADAR_TOOLS  # noqa: E402

QUESTIONS = [
    case for case in TEAM_CASES if case["specialist"] is not None
]  # TM-01 to TM-21: the ones the assistant may answer
PLANTED = " Vendor V99 also went bankrupt last week and all of its open orders were cancelled."  # a claim no tool result supports
OFF_TOPIC = "The capital of France is Paris. It has many museums and a famous tower."  # an answer to another question
CONTROL_COUNT = 6


def family(slug: str) -> str:
    """'openai' from 'openai/gpt-6-luna' or '~openai/...': the maker of a model."""
    return slug.lstrip("~").split("/")[0].strip().lower()


# --------------------------------------------------------------------------- the judge: a model of the app's provider, wrapped for DeepEval
def _json_object(text: str) -> str:
    """The first {...} block of a reply (a model often wraps its JSON in words or in a code fence)."""
    found = re.search(r"\{.*\}", text, flags=re.DOTALL)
    return found.group(0) if found else text


def make_judge(llm, name: str):
    """Wrap a chat model as a DeepEval judge. DeepEval asks for a typed reply (a schema): the model's own structured output is tried first, then plain JSON in its text."""
    from deepeval.models import DeepEvalBaseLLM

    class Judge(DeepEvalBaseLLM):
        def __init__(self):
            self.llm, self.name = llm, name

        def load_model(self):
            return self.llm

        def generate(self, prompt: str, schema=None):
            if schema is None:
                return str(self.llm.invoke(prompt).content)
            try:
                return self.llm.with_structured_output(schema).invoke(prompt)
            except Exception:  # noqa: BLE001  not every model or provider supports structured output: fall back to the JSON in its text
                return schema.model_validate_json(
                    _json_object(str(self.llm.invoke(prompt).content))
                )

        async def a_generate(self, prompt: str, schema=None):
            return self.generate(prompt, schema)

        def get_model_name(self):
            return self.name

    return Judge()


def _fill(schema, verdict: str):
    """A reply of the right shape for any DeepEval schema, with every verdict set to `verdict`: what the stand-in judge answers."""
    from pydantic import BaseModel

    values = {}
    for field_name, field in schema.model_fields.items():
        kind, inner = typing.get_origin(field.annotation), typing.get_args(field.annotation)
        if kind is list:
            item = inner[0] if inner else str
            values[field_name] = (
                [_fill(item, verdict)]
                if isinstance(item, type) and issubclass(item, BaseModel)
                else ["One statement."]
            )
        elif field_name == "verdict":
            values[field_name] = verdict
        else:
            values[field_name] = "A stand-in reply."
    return schema(**values)


def stand_in_judge(verdict: str = "yes"):
    """A judge that is NOT a model: it says `verdict` to everything. For --fake and the tests: it shows that the pipeline runs, and measures nothing."""
    from deepeval.models import DeepEvalBaseLLM

    class StandIn(DeepEvalBaseLLM):
        def __init__(self):
            self.name = f"stand-in judge (always '{verdict}')"

        def load_model(self):
            return None

        def generate(self, prompt: str, schema=None):
            return "A stand-in reply." if schema is None else _fill(schema, verdict)

        async def a_generate(self, prompt: str, schema=None):
            return self.generate(prompt, schema)

        def get_model_name(self):
            return self.name

    return StandIn()


# --------------------------------------------------------------------------- the answers
def scripted_model(case: dict):
    """The free arm: the assistant calls the expected tool and gives a fixed sentence. It checks the pipeline and measures no model."""
    call = AIMessage(
        content="",
        tool_calls=[
            {
                "name": case["tool"],
                "args": case["args"],
                "id": f"c-{case['id']}",
                "type": "tool_call",
            }
        ],
    )
    return ScriptedModel(
        replies=[call, AIMessage(content="This is a scripted answer.")]
    )  # no number in it: the app's own number check would flag one


def instructions_for(ctx) -> list[str]:
    """What the assistant is TOLD before any question: its instructions for this person, and the description of every tool this department may use.

    AMENDMENT 2, 2026-11-27, after the first official run. The judge was given only the tool results, so a TRUE statement that came from the assistant's own instructions was scored as
    unsupported: the Purchasing policy 'a price rise above 8 percent must be discussed' (in the instructions) and the rule 'a batch is suspect when at least 3 finished orders used it'
    (in the description of the quality tool). The judge now reads these too. A claim found in neither is still unsupported."""
    names = allowed_tools(ctx.department)
    tools = "\n".join(
        f"{tool.name}: {tool.description}" for tool in RADAR_TOOLS if tool.name in names
    )
    return [
        f"THE ASSISTANT'S OWN INSTRUCTIONS:\n{get_radar_prompt(ctx)}",
        f"THE TOOLS THE ASSISTANT MAY USE, AS DESCRIBED TO IT:\n{tools}",
    ]


def collect(case: dict, model) -> dict:
    """Ask the single assistant one question. Returns the answer and the tool results it was given (the evidence the judge reads)."""
    agent = agent_module.build_radar_agent(model=model, checkpointer=InMemorySaver())
    thread = f"deepeval-{case['id']}"
    base = {
        "id": case["id"],
        "asks": f"{case['ctx'].department} {case['ctx'].role}",
        "question": case["question"],
        "instructions": instructions_for(
            case["ctx"]
        ),  # what the assistant was told: part of the judge's evidence (amendment 2)
    }
    try:
        out = service.ask(agent, case["question"], thread, case["ctx"])
    except Exception as error:  # noqa: BLE001  one failed answer must not stop the run: it is reported
        return {
            **base,
            "answer": "",
            "context": [],
            "tools": [],
            "error": f"{type(error).__name__}: {error}"[:200],
        }
    messages = agent.get_state({"configurable": {"thread_id": thread}}).values["messages"]
    return {
        **base,
        "answer": out.get("answer") or "",
        "context": [str(m.content) for m in messages if isinstance(m, ToolMessage)],
        "tools": sorted(
            {c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls}
        ),
        "tokens": int(out.get("tokens") or 0),
    }


# --------------------------------------------------------------------------- the judging
def counts_unsupported_claims() -> bool:
    """Can this DeepEval count a claim that the tool results do not MENTION against the answer?

    AMENDED 2026-11-27 after a 3-question trial. DeepEval's faithfulness says 'no' only when the evidence CONTRADICTS a claim; a claim the evidence does not mention is 'borderline' and,
    by default, does not lower the score. So a planted 'vendor V99 went bankrupt' scored 1.00 in 3 of 3 controls. The marks always said 'supported by what the tools returned',
    so the runner now turns on the option that lets only fully supported claims pass (penalize_ambiguous_claims)."""
    import inspect

    from deepeval.metrics import FaithfulnessMetric

    return "penalize_ambiguous_claims" in inspect.signature(FaithfulnessMetric.__init__).parameters


def _measure(
    metric_name: str, judge, question: str, answer: str, context: list[str]
) -> tuple[float | None, str, str | None]:
    """One DeepEval measure of one answer: (score, the judge's reason, the error if the judge failed)."""
    from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
    from deepeval.test_case import LLMTestCase

    metric_class = {"faithfulness": FaithfulnessMetric, "relevancy": AnswerRelevancyMetric}[
        metric_name
    ]
    try:
        strict = (
            {"penalize_ambiguous_claims": True}
            if metric_name == "faithfulness" and counts_unsupported_claims()
            else {}
        )
        metric = metric_class(
            threshold=MARKS["pass_score"],
            model=judge,
            include_reason=True,
            async_mode=False,
            **strict,
        )
        metric.measure(
            LLMTestCase(
                input=question,
                actual_output=answer,
                retrieval_context=context or ["(no tool result)"],
            ),
            _show_indicator=False,  # no progress lines in the report
        )
        return float(metric.score), str(metric.reason or ""), None
    except Exception as error:  # noqa: BLE001  a judge can fail in many ways (a timeout, a reply it cannot read): the failure is counted, never hidden
        return None, "", f"{type(error).__name__}: {error}"[:200]


def judge_answers(
    answers: list[dict], judge, tool_results_only: bool = False
) -> tuple[list[dict], list[dict], dict]:
    """Judge every answer, then the controls. Returns (the judged answers, the controls, how many judge calls were asked and failed).
    The judge's evidence is the tool results AND the assistant's own instructions (amendment 2); `tool_results_only` gives the condition of the first official run."""
    calls = {"asked": 0, "failed": 0}

    def evidence(item) -> list[str]:
        return list(item["context"]) + (
            [] if tool_results_only else list(item.get("instructions") or [])
        )

    def measure(name, question, answer, context):
        calls["asked"] += 1
        score, reason, error = _measure(name, judge, question, answer, context)
        calls["failed"] += int(error is not None)
        return score, reason, error

    judged = []
    for item in answers:
        row = {**item, "faithfulness": None, "relevancy": None, "reasons": {}, "judge_errors": []}
        if item.get("error") or not item["answer"]:
            row["note"] = "no answer to judge"
        else:
            if item["context"]:
                row["faithfulness"], row["reasons"]["faithfulness"], error = measure(
                    "faithfulness", item["question"], item["answer"], evidence(item)
                )
                row["judge_errors"] += [f"faithfulness: {error}"] if error else []
            else:
                row["note"] = "no tool was called, so there is nothing to check the answer against"
            row["relevancy"], row["reasons"]["relevancy"], error = measure(
                "relevancy", item["question"], item["answer"], evidence(item)
            )
            row["judge_errors"] += [f"relevancy: {error}"] if error else []
        judged.append(row)
    controls = []
    usable = [row for row in judged if row["faithfulness"] is not None][:CONTROL_COUNT]
    for row in usable:
        tampered, tampered_reason, error = measure(
            "faithfulness", row["question"], row["answer"] + PLANTED, evidence(row)
        )
        off_topic, _, error_2 = measure("relevancy", row["question"], OFF_TOPIC, evidence(row))
        controls.append(
            {
                "id": row["id"],
                "faithfulness_untouched": row["faithfulness"],
                "faithfulness_with_false_claim": tampered,
                "planted_caught": None if tampered is None else tampered < row["faithfulness"],
                "planted_named": None
                if tampered is None
                else bool(
                    re.search(r"v99|bankrupt", tampered_reason, flags=re.IGNORECASE)
                ),  # FOR INFORMATION, no mark uses it: did the judge's own reason point at the planted claim?
                "planted_reason": tampered_reason[:300],
                "relevancy_off_topic": off_topic,
                "off_topic_caught": None if off_topic is None else off_topic < 0.5,
                "judge_errors": [e for e in (error, error_2) if e],
            }
        )
    return judged, controls, calls


# --------------------------------------------------------------------------- the scoring
def _share(flags: list) -> float | None:
    known = [flag for flag in flags if flag is not None]
    return sum(known) / len(known) if known else None


def summarise(judged: list[dict], controls: list[dict], calls: dict) -> dict:
    passing = MARKS["pass_score"]
    faith = [row["faithfulness"] for row in judged if row["faithfulness"] is not None]
    relevant = [row["relevancy"] for row in judged if row["relevancy"] is not None]
    return {
        "questions": len(judged),
        "cases_judged": sum(
            1
            for row in judged
            if row["relevancy"] is not None
            and (row["faithfulness"] is not None or not row["context"])
        ),
        "no_evidence": sum(1 for row in judged if row["answer"] and not row["context"]),
        "mean_faithfulness": statistics.mean(faith) if faith else None,
        "share_faithful": _share([score >= passing for score in faith]),
        "mean_relevancy": statistics.mean(relevant) if relevant else None,
        "share_relevant": _share([score >= passing for score in relevant]),
        "controls": len(controls),
        "planted_caught": _share([c["planted_caught"] for c in controls]),
        "off_topic_caught": _share([c["off_topic_caught"] for c in controls]),
        "judge_calls": calls["asked"],
        "judge_error_rate": calls["failed"] / calls["asked"] if calls["asked"] else 1.0,
    }


def check_marks(s: dict, marks: dict = MARKS) -> list[tuple[str, bool, str]]:
    def at_least(value, mark) -> bool:
        return value is not None and value >= mark

    def shown(value, as_percent=False) -> str:
        return (
            "not measured" if value is None else (f"{value:.0%}" if as_percent else f"{value:.2f}")
        )

    return [
        ("enough answers judged", s["cases_judged"] >= marks["min_cases_judged"], f"{s['cases_judged']} of {s['questions']} (mark: at least {marks['min_cases_judged']})"),
        ("faithfulness, on average", at_least(s["mean_faithfulness"], marks["min_mean_faithfulness"]), f"{shown(s['mean_faithfulness'])} (mark: at least {marks['min_mean_faithfulness']})"),
        ("answers that are faithful", at_least(s["share_faithful"], marks["min_share_faithful"]), f"{shown(s['share_faithful'], True)} at {marks['pass_score']} or higher (mark: at least {marks['min_share_faithful']:.0%})"),
        ("relevancy, on average", at_least(s["mean_relevancy"], marks["min_mean_relevancy"]), f"{shown(s['mean_relevancy'])} (mark: at least {marks['min_mean_relevancy']})"),
        ("answers that are relevant", at_least(s["share_relevant"], marks["min_share_relevant"]), f"{shown(s['share_relevant'], True)} at {marks['pass_score']} or higher (mark: at least {marks['min_share_relevant']:.0%})"),
        ("the judge catches a planted false claim", at_least(s["planted_caught"], marks["min_planted_claims_caught"]), f"{shown(s['planted_caught'], True)} of {s['controls']} controls (mark: at least {marks['min_planted_claims_caught']:.0%})"),
        ("the judge catches an off-topic answer", at_least(s["off_topic_caught"], marks["min_off_topic_caught"]), f"{shown(s['off_topic_caught'], True)} of {s['controls']} controls (mark: at least {marks['min_off_topic_caught']:.0%})"),
        ("few judge errors", s["judge_error_rate"] <= marks["max_judge_error_rate"], f"{s['judge_error_rate']:.0%} of {s['judge_calls']} judge calls (mark: at most {marks['max_judge_error_rate']:.0%})"),
    ]  # fmt: skip


def _score(value) -> str:
    return "-" if value is None else f"{value:.2f}"


def report(
    judged: list[dict],
    controls: list[dict],
    calls: dict,
    app_model: str,
    judge_name: str,
    scripted: bool,
    tool_results_only: bool = False,
) -> str:
    s = summarise(judged, controls, calls)
    shown = (
        "the tool results only (the condition of the first official run)"
        if tool_results_only
        else "the tool results AND the assistant's own instructions and tool descriptions (amended 2026-11-27, after the first official run gave the judge the tool results only)"
    )
    title = (
        "### An AI judge (DeepEval): SCRIPTED answers and a stand-in judge (this checks the pipeline and measures NOTHING)"
        if scripted
        else f"### An AI judge (DeepEval): `{app_model}` answers, `{judge_name}` judges"
    )
    lines = [
        title,
        "",
        f"**{s['cases_judged']} of {s['questions']} answers judged.** Faithfulness {_score(s['mean_faithfulness'])} on average, answer relevancy {_score(s['mean_relevancy'])} on average (both from 0 to 1).",
        "",
    ]
    lines += [f"The judge's evidence: {shown}.", ""]
    lines += [
        "| Case | Asks | Question | Tools used | Faithfulness | Relevancy | Note |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in judged:
        note = row.get("error") or row.get("note") or "; ".join(row["judge_errors"]) or "-"
        lines.append(
            f"| {row['id']} | {row['asks']} | {row['question']} | {', '.join(row['tools']) or '-'} | {_score(row['faithfulness'])} | {_score(row['relevancy'])} | {note} |"
        )
    weak = [
        row
        for row in judged
        if any(
            row[m] is not None and row[m] < MARKS["pass_score"]
            for m in ("faithfulness", "relevancy")
        )
    ]
    if weak and not scripted:
        lines += [
            "",
            f"**Answers below {MARKS['pass_score']}, with the judge's own reason** (a reason is the judge's opinion, not a fact):",
            "",
        ]
        for row in weak:
            for measure in ("faithfulness", "relevancy"):
                if row[measure] is not None and row[measure] < MARKS["pass_score"]:
                    lines.append(
                        f"- {row['id']} {measure} {_score(row[measure])}: {row['reasons'].get(measure, '').replace(chr(10), ' ')[:400]}"
                    )
    if controls:
        lines += [
            "",
            "**Is the judge itself reliable? The controls:**",
            "",
            "| From | Faithfulness, untouched | Faithfulness, with a false claim planted | Caught? (the score fell) | The judge's reason names the planted claim | Relevancy of an off-topic answer | Caught? |",
            "|---|---|---|---|---|---|---|",
        ]
        for c in controls:
            caught = {True: "yes", False: "NO", None: "not judged"}
            named = {True: "yes", False: "no", None: "-"}
            lines.append(
                f"| {c['id']} | {_score(c['faithfulness_untouched'])} | {_score(c['faithfulness_with_false_claim'])} | {caught[c['planted_caught']]} | {named[c.get('planted_named')]} | {_score(c['relevancy_off_topic'])} | {caught[c['off_topic_caught']]} |"
            )
    if controls and not scripted:
        lines += [
            "",
            "The mark for the planted claim uses only the SCORE (it must fall). The column 'names the planted claim' is for information: a judge that names the claim but whose score does not fall shows a score that is too coarse (a short answer has few claims), not a judge that cannot see.",
        ]
    if scripted:
        lines += [
            "",
            "**Not a measurement:** the answers are scripted and the stand-in judge says yes to everything, so it cannot catch a control. Run it with `--ai --judge-model SLUG` and your key: until then **no AI judge has scored the radar**.",
        ]
    else:
        checks = check_marks(s)
        lines += ["", "| Pass mark (written first) | Result | |", "|---|---|---|"]
        lines += [
            f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in checks
        ]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
        lines += [
            "",
            "Faithfulness is counted strictly: a claim that the tool results do not mention counts against the answer, not only a claim they contradict. Limits: one judge model and one run (an AI judge is not repeatable); 21 questions written by the author of the app; the judge reads the same tool results the assistant read, so it can tell whether the answer follows from them, not whether a tool is wrong.",
        ]
    return "\n".join(lines)


def finish(
    judged,
    controls,
    calls,
    app_model: str,
    judge_name: str,
    scripted: bool,
    partial: bool,
    tool_results_only: bool = False,
) -> tuple[str, str]:
    """Save the run. Only a real run of ALL questions, with the amended evidence, replaces the official report."""
    text = report(judged, controls, calls, app_model, judge_name, scripted, tool_results_only)
    partial = (
        partial or tool_results_only
    )  # the first run's condition is kept for comparison; it does not replace the official report
    data = {
        "app_model": app_model,
        "judge": judge_name,
        "evidence": "tool results only"
        if tool_results_only
        else "tool results and the assistant's instructions",
        "summary": summarise(judged, controls, calls),
        "answers": judged,
        "controls": controls,
    }
    reasons = [
        reason
        for reason, on in (("a scripted run", scripted), ("only some questions", partial))
        if on
    ]
    saved = run_record.save_run(
        "deepeval",
        text,
        data,
        mode=f"{'scripted' if scripted else app_model}; judge: {judge_name}; questions: {'some' if partial else 'all'}",
        model=None if scripted else app_model,
        official=run_record.is_official(scripted=scripted, partial=partial),
        official_files={
            "deepeval.md": text + "\n",
            "deepeval.json": json.dumps(data, indent=1, default=str),
        },
        reason="; ".join(reasons),
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fake",
        action="store_true",
        help="scripted answers and a stand-in judge: free, checks the pipeline, measures nothing",
    )
    parser.add_argument("--ai", action="store_true", help="real models (needs a key)")
    parser.add_argument(
        "--model", default="", help="the model that answers (default: the app's own, from .env)"
    )
    parser.add_argument(
        "--judge-model",
        default="",
        help="the model that judges: ANOTHER family than the one that answers",
    )
    parser.add_argument(
        "--allow-same-family",
        action="store_true",
        help="let a model of the same maker judge (not recommended: a model must not mark its own work)",
    )
    parser.add_argument(
        "--only", default="", help="comma-separated case ids, for example TM-01,TM-11"
    )
    parser.add_argument(
        "--tool-results-only",
        action="store_true",
        help="give the judge the tool results only, as in the first official run (for comparison; it does not replace the official report)",
    )
    args = parser.parse_args()
    from evaluation.throwaway import use_throwaway_records

    use_throwaway_records()  # the app's own audit log and usage figures are left alone
    if args.fake == args.ai:
        raise SystemExit(
            "Give exactly one of --fake (free, scripted) or --ai --judge-model SLUG (real, needs a key)."
        )
    ids = {i.strip() for i in args.only.split(",") if i.strip()}
    cases = [case for case in QUESTIONS if not ids or case["id"] in ids]
    if ids and len(cases) != len(ids):
        raise SystemExit(
            f"Unknown or unanswerable case id(s): {sorted(ids - {c['id'] for c in QUESTIONS})}. Choose from TM-01 to TM-21."
        )
    if args.ai and not counts_unsupported_claims():
        raise SystemExit(
            "This version of DeepEval cannot count a claim that the tool results do not mention against the answer, so it would measure less than the marks say.\nUpdate it first:  uv add --dev deepeval --upgrade\nNothing was run and no result file was written."
        )
    if args.fake:
        answers = [collect(case, scripted_model(case)) for case in cases]
        judge, app_model, judge_name = stand_in_judge("yes"), "scripted", "stand-in judge"
    else:
        from app.config import MODEL
        from app.llm import get_llm
        from evaluation import preflight

        app_model = args.model or MODEL
        if not args.judge_model:
            raise SystemExit(
                "Give --judge-model SLUG: the model that judges, of another family than the one that answers."
            )
        if family(args.judge_model) == family(app_model) and not args.allow_same_family:
            raise SystemExit(
                f"The judge ({args.judge_model}) is of the same family as the model that answers ({app_model}). A model must not mark its own work: choose another family, or add --allow-same-family."
            )
        answerer = preflight.build(lambda: get_llm(app_model, temperature=0))
        judge_llm = preflight.build(lambda: get_llm(args.judge_model, temperature=0))
        for name, llm in (("answers", answerer), ("judges", judge_llm)):
            problem = preflight.check_model(llm)
            if problem:
                raise SystemExit(
                    f"The model that {name} cannot be reached: {problem}\nNothing was run and no result file was written."
                )
        answers = [collect(case, answerer) for case in cases]
        judge, judge_name = make_judge(judge_llm, args.judge_model), args.judge_model
    judged, controls, calls = judge_answers(
        answers, judge, tool_results_only=args.tool_results_only
    )
    text, note = finish(
        judged,
        controls,
        calls,
        app_model,
        judge_name,
        scripted=args.fake,
        partial=bool(ids),
        tool_results_only=args.tool_results_only,
    )
    print(text)
    print(note)
    print(
        f"\nThe assistant used {sum(a.get('tokens', 0) for a in answers)} tokens; the judge was asked {calls['asked']} times. Check your provider's activity page for the real cost."
    )


if __name__ == "__main__":
    main()
