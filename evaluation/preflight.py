# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/preflight.py - one cheap test call BEFORE an experiment spends money on 51 questions.

WHY: a wrong model name or a missing key makes EVERY case crash. Without this check the report looks like "the model is bad"
(3% pass, 0% on the hard cases) when the truth is "the model was never reached". That happened once, with placeholder names.
Now a model that cannot answer one trivial question is skipped with the real error message, and no result file is written for it.
"""

from app.config import ConfigError


def hint_for(message: str) -> str:
    """A plain-words guess at what is wrong, from the error text."""
    low = message.lower()
    if "valid model" in low or "404" in low or ("model" in low and "not found" in low):
        return "The model name is probably wrong. Copy the exact name from the Admin page or from openrouter.ai/models."
    if "401" in low or "api key" in low or "unauthorized" in low or "authentication" in low:
        return "The API key is missing or wrong (OPENROUTER_API_KEY in .env)."
    if "connect" in low or "timed out" in low or "timeout" in low:
        return "The server cannot be reached: check the internet, or that the local model server is running."
    if "429" in low or "rate limit" in low:
        return "Too many requests: wait a minute and try again."
    return ""


def check_model(llm) -> str | None:
    """Ask one trivial question. Returns None when the model answered, otherwise the error and a hint."""
    try:
        llm.invoke("Reply with the single word OK.")
    except Exception as error:  # noqa: BLE001  any failure means "not usable"
        text = f"{type(error).__name__}: {error}"[:300]
        hint = hint_for(text)
        return text + (f" | {hint}" if hint else "")
    return None


def split_usable(llms: dict) -> tuple[dict, dict]:
    """(models that answered, {name: the problem} for the others)."""
    usable, failed = {}, {}
    for name, llm in llms.items():
        problem = check_model(llm)
        if problem:
            failed[name] = problem
        else:
            usable[name] = llm
    return usable, failed


def build(factory):
    """Create a model, or stop the program with a clear message when the setup is wrong (for example a missing key)."""
    try:
        return factory()
    except ConfigError as error:
        raise SystemExit(f"{error}\nNothing was run and no result file was written.") from error
