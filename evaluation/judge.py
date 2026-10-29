"""
judge.py - an AI judge for answer quality, using DeepEval.

LLM-as-a-judge (Sprint 1, Part 4): a second model reads the question and the
answer and scores them against clear criteria. Facts are checked by code in
checks.py; the judge scores what code cannot: clarity and grounding.

Best practice from the course: use a DIFFERENT model family as the judge,
to reduce self-bias (a model tends to like its own writing).

DeepEval's GEval metric turns plain-language criteria into scores from 0 to 1.
"""

import json
import re

from deepeval.metrics import GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, SingleTurnParams

from app.llm import get_llm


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


def build_metrics(judge: DeepEvalBaseLLM) -> list[GEval]:
    """The two quality metrics, written as plain-language criteria."""
    quality = GEval(
        name="Answer quality",
        criteria=(
            "Does the answer directly address the business question, give the key numbers "
            "first, and explain them in clear, short sentences a manager can act on?"
        ),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=judge,
        async_mode=False,
    )
    grounded = GEval(
        name="Grounded in evidence",
        criteria=(
            "Is every number and claim in the answer supported by the retrieval context "
            "(the tool results the agent received)? Penalise numbers or causes that do not "
            "appear in, or cannot be calculated from, the retrieval context."
        ),
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.RETRIEVAL_CONTEXT],
        model=judge,
        async_mode=False,
    )
    return [quality, grounded]


def judge_answer(metrics: list[GEval], question: str, answer: str, evidence: list[str]) -> dict:
    """Score one answer. Returns {metric name: (score, reason)}."""
    test_case = LLMTestCase(
        input=question,
        actual_output=answer,
        # The tool results are the "retrieved context" the answer must be based on.
        retrieval_context=[text[:3000] for text in evidence] or ["(no tools were used)"],
    )
    scores = {}
    for metric in metrics:
        try:
            metric.measure(test_case)
            scores[metric.name] = (round(metric.score, 2), metric.reason)
        except Exception as error:  # noqa: BLE001 - one failing judge call must not stop the report
            scores[metric.name] = (None, f"judge error: {error}")
    return scores
