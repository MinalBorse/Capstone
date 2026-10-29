"""
llm.py - creates the language model (the agent's "brain").

Every agent calls get_llm(). So if we ever change provider or settings,
we change it HERE, in one place.
"""

from langchain_openai import ChatOpenAI  # LangChain client for OpenAI-style APIs

from app.config import (
    MODEL,
    MODEL_MAX_RETRIES,
    MODEL_TIMEOUT_SECONDS,
    OPENROUTER_BASE_URL,
    get_api_key,
)


def get_llm(model: str | None = None) -> ChatOpenAI:
    """Return a chat model that talks to OpenRouter.

    Args:
        model: optional model slug, e.g. "openai/gpt-6-luna".
               If None, the default from config (.env) is used.

    Creating this object is cheap: it does NOT contact the server yet.
    The first real request happens when the agent sends a message.
    """
    return ChatOpenAI(
        # "a or b" -> use a if it is set, otherwise b
        model=model or MODEL,
        # Send requests to OpenRouter instead of OpenAI's own servers.
        base_url=OPENROUTER_BASE_URL,
        # get_api_key() raises ConfigError if the key is missing.
        api_key=get_api_key(),
        # 0 = as consistent as possible (good for data analysis).
        # Note: it does NOT guarantee identical answers every time.
        temperature=0,
        # Give up on one call after this many seconds (app never hangs forever).
        timeout=MODEL_TIMEOUT_SECONDS,
        # Retry short network problems automatically.
        max_retries=MODEL_MAX_RETRIES,
    )
