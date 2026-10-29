"""
test_errors.py - each kind of AI-provider problem gets its own clear message.

We pretend the AI provider fails in different ways, by making a fake agent
raise the real OpenAI error types, and check what the user is told.
"""

import httpx
import openai
import pytest

import app.service as service
from app.context import UserContext

REQUEST = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")


def http_error(error_class, status: int):
    """Build a real OpenAI HTTP error, e.g. a 401 AuthenticationError."""
    return error_class(
        "provider error", response=httpx.Response(status, request=REQUEST), body=None
    )


class FailingAgent:
    """A stand-in for the agent that fails straight away with a chosen error."""

    def __init__(self, error):
        self.error = error

    def stream(self, *args, **kwargs):
        raise self.error


@pytest.mark.parametrize(
    "error, expected_words",
    [
        (http_error(openai.AuthenticationError, 401), "API key"),
        (http_error(openai.RateLimitError, 429), "busy"),
        (http_error(openai.NotFoundError, 404), "model is not available"),
        (http_error(openai.BadRequestError, 400), "shorter question"),
        (http_error(openai.InternalServerError, 500), "had a problem"),
        (openai.APITimeoutError(request=REQUEST), "too long to respond"),
        (openai.APIConnectionError(request=REQUEST), "internet connection"),
        (ValueError("a bug in our own code"), "was logged"),
    ],
)
def test_each_problem_gets_its_own_message(monkeypatch, error, expected_words):
    monkeypatch.setattr(service, "build_analyst", lambda model=None: FailingAgent(error))
    user = UserContext("maria", "Maria", "manager", "balanced")
    result = service.ask_analyst("How many orders?", "t1", user)
    assert expected_words in result.error
    assert result.answer == ""
