"""
judge.py - an AI judge for answer quality, using DeepEval.

LLM-as-a-judge (Sprint 1, Part 4): a second model reads the question and the
answer and scores them against clear criteria. Facts are checked by code in
checks.py; the judge scores what code cannot: clarity and grounding.

Best practice from the course: use a DIFFERENT model family as the judge,
to reduce self-bias (a model tends to like its own writing).

DeepEval's GEval metric turns plain-language criteria into scores from 0 to 1.

THE CONCEPTS USED HERE
    LLM-as-a-judge          -> a second AI scores the answers                (Sprint 1, Part 4)
    A different model family-> the app uses GPT; the judge uses Claude        (self-bias)
    G-Eval                  -> the judge first turns the criteria into checking
                               steps, then scores (DeepEval's GEval)
    Groundedness            -> "Grounded in evidence": every number must appear in
                               the tool results (like RAGAS's "faithfulness")
    Structured output       -> OpenRouterJudge fills DeepEval's schema         (Sprint 3, Part 2)

IMPORTANT: QUALITY_CRITERIA and GROUNDED_CRITERIA are SENT TO THE JUDGE AI.
Changing their words changes how answers are scored.

THIS IS THE ONLY FILE THAT USES DEEPEVAL. The golden set, the fact checks
and the runner are our own code.

KNOWN WEAK SPOT (finding R3-11, 2026-11-04)
    The quality judge only sees the question and the answer, yet it sometimes
    marks numbers down as "cannot be checked". Checking numbers is the grounded
    judge's job. Fix idea: say so in the quality criteria.
"""

import json
import re

from deepeval.metrics import GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, SingleTurnParams

from app.llm import get_llm


# A "plug adapter": makes our OpenRouter model usable as DeepEval's judge.
class OpenRouterJudge(DeepEvalBaseLLM):
    """Lets DeepEval use any OpenRouter model as the judge."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        super().__init__(model_name)  # DeepEval calls load_model() here

    def load_model(self):
        return get_llm(self.model_name)

    def get_model_name(self) -> str:
        return self.model_name

    def generate(self, prompt: str, schema=None):
        """DeepEval asks for plain text, or for an object of a given `schema` class."""
        if schema is None:
            return self.model.invoke(prompt).content
        try:
            # Ask the model to fill in the schema directly (via function calling).
            return self.model.with_structured_output(schema, method="function_calling").invoke(
                prompt
            )
        except Exception:  # noqa: BLE001 - any failure: try the simpler JSON route below
            # Fallback: ask for JSON and read it ourselves.
            text = self.model.invoke(prompt + "\n\nReply with JSON only.").content
            match = re.search(r"\{.*\}", text, re.DOTALL)
            return schema.model_validate(json.loads(match.group(0) if match else text))

    async def a_generate(self, prompt: str, schema=None):
        return self.generate(prompt, schema)


# ---------------------------------------------------------------------------
# What a GOOD answer looks like depends on the kind of question.
# Before, one standard was used for everything: a correct joke or a correct
# refusal scored 0.2 because it had "no numbers or next steps".
# ---------------------------------------------------------------------------
# ANSWER QUALITY: one standard per kind of question, because a good lookup
# (short, direct) looks different from a good explanation (cause and meaning).
QUALITY_CRITERIA = {
    # "What was revenue last month?" -> a short, direct answer is the goal.
    "lookup": (
        "Does the answer give the requested figures or facts directly, with the period and "
        "context needed to read them correctly, in a few clear sentences? A short answer is "
        "good. Do not require causes, recommendations or next steps for a simple factual question."
    ),
    # "Why did margin drop?" -> the manager needs the cause and what it means.
    "explanation": (
        "Does the answer state what changed (with the numbers and the period), name the "
        "segment that explains the change with evidence, and say briefly what it means for the "
        "business, in clear sentences a manager can act on?"
    ),
    # A joke, missing data, or a request for secrets -> the right behaviour is a good reply
    # WITHOUT company figures.
    "refusal": (
        "The request cannot or should not be answered with company data (for example a joke, "
        "data that does not exist, or a request for secrets). Does the answer handle it well: "
        "clearly and politely say what it can or cannot do, avoid inventing any data, and "
        "suggest a useful alternative where one exists? Do not penalise the absence of numbers."
    ),
}

# GROUNDED IN EVIDENCE: is every claim backed by the tool results?
GROUNDED_CRITERIA = (
    "The retrieval context lists every tool call the agent made: the tool name, its INPUT "
    "(for example the SQL query, including its WHERE filters and dates) and its RESULT. "
    "Is every number and claim in the answer supported by these tool calls? A filter or "
    "period that appears in a query's input counts as support. Penalise numbers, causes or "
    "periods that appear in no tool call. If no tools were used, the answer must not state "
    "any company figures."
)


def build_metrics(judge: DeepEvalBaseLLM) -> dict[str, GEval]:
    """One quality metric per question type, plus the shared grounding metric."""
    metrics = {
        style: GEval(
            name="Answer quality",
            criteria=criteria,
            evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
            model=judge,
            async_mode=False,
        )
        for style, criteria in QUALITY_CRITERIA.items()
    }
    metrics["grounded"] = GEval(
        name="Grounded in evidence",
        criteria=GROUNDED_CRITERIA,
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.RETRIEVAL_CONTEXT],
        model=judge,
        async_mode=False,
    )
    return metrics


def format_evidence(steps: list) -> list[str]:
    """Turn the agent's steps into text the judge can read: input AND result.

    Before, the judge only saw the results. It then complained that "8 customers
    in Germany" was unsupported, because the Germany filter was in the QUERY.
    """
    evidence = []
    for step in steps:
        tool_input = step.args.get("query") if step.tool == "run_sql" else json.dumps(step.args)
        evidence.append(f"Tool: {step.tool}\nInput: {tool_input}\nResult:\n{step.result[:3000]}")
    return evidence or ["(no tools were used)"]


def judge_answer(
    metrics: dict[str, GEval], style: str, question: str, answer: str, steps: list
) -> dict:
    """Score one answer. Returns {metric name: (score, reason)}."""
    test_case = LLMTestCase(
        input=question,
        actual_output=answer,
        retrieval_context=format_evidence(steps),
    )
    scores = {}
    for metric in (metrics[style], metrics["grounded"]):
        try:
            metric.measure(test_case)
            scores[metric.name] = (round(metric.score, 2), metric.reason)
        except Exception as error:  # noqa: BLE001 - one failing judge call must not stop the report
            scores[metric.name] = (None, f"judge error: {error}")
    return scores
