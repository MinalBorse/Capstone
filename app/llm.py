"""
llm.py - creates the language model (the agent's "brain").

Every agent calls get_llm(). So if we ever change provider or settings,
we change it HERE, in one place.

THE SPRINT 3 CONCEPTS USED HERE
    Harness: limits             -> timeout: one call never hangs forever        (Part 5)
    Harness: retries            -> max_retries: short network problems are
                                   retried automatically                        (Part 5)
    Consistent answers          -> temperature=0 (as consistent as possible,
                                   but not guaranteed identical)
    Choosing models             -> any model slug can be passed in; the admin
                                   picks one, the evaluation can pass --model    (Part 5)
    Model settings              -> temperature and reasoning effort can be passed in,
                                   the settings experiment compares them          (Sprint 1)
    Local models                -> LLM_PROVIDER=local uses LM Studio or Ollama on this
                                   computer: no data leaves it                    (Sprint 1)
    Multi-model support         -> OpenRouter: many providers through ONE
                                   OpenAI-compatible API                         (optional task)
    Fail early, clearly         -> get_api_key() raises ConfigError if the key is
                                   missing; service.py shows a clear message     (Part 5)

WHO CALLS IT
    agents/analyst.py   -> the agent's brain
    the AI judge         -> was in the Sprint 3 evaluation (a different model family)
"""

from langchain_openai import ChatOpenAI  # LangChain client for OpenAI-style APIs

from app.config import (
    MODEL,
    MODEL_MAX_RETRIES,
    MODEL_TIMEOUT_SECONDS,
    OPENROUTER_BASE_URL,
    get_api_key,
    llm_provider,
    local_base_url,
    local_model,
)

REASONING_EFFORTS = (
    "minimal",
    "low",
    "medium",
    "high",
)  # how hard a reasoning model may think (OpenRouter's unified setting)


def get_llm(
    model: str | None = None, *, temperature: float = 0.0, reasoning_effort: str | None = None
) -> ChatOpenAI:
    """Return a chat model: through OpenRouter (default) or on this computer (LLM_PROVIDER=local).

    Args:
        model: optional model slug, e.g. "openai/gpt-6-luna". If None, the default from
               config (.env) is used. With the local provider this is ignored: the local
               server uses LOCAL_MODEL, because the admin's cloud model choice means
               nothing to a local server.
        temperature: 0 = as consistent as possible (the default, good for data analysis).
               It does not guarantee identical answers.
        reasoning_effort: None (the model's own default) or 'minimal', 'low', 'medium',
               'high'. Only OpenRouter models get it: a local server may reject a field
               it does not know.

    Creating this object is cheap: it does NOT contact the server yet.
    """
    if not 0 <= temperature <= 2:
        raise ValueError("temperature must be between 0 and 2.")
    if reasoning_effort is not None and reasoning_effort not in REASONING_EFFORTS:
        raise ValueError(f"reasoning_effort must be one of {', '.join(REASONING_EFFORTS)}.")
    if llm_provider() == "local":
        base_url, api_key, name, extra = (
            local_base_url(),
            "not-needed",
            local_model(),
            None,
        )  # no key: nothing leaves this computer
    else:
        extra = {"reasoning": {"effort": reasoning_effort}} if reasoning_effort else None
        base_url, api_key, name = (
            OPENROUTER_BASE_URL,
            get_api_key(),
            model or MODEL,
        )  # get_api_key() raises ConfigError if missing
    return ChatOpenAI(
        model=name,
        base_url=base_url,
        api_key=api_key,
        temperature=temperature,
        # Give up on one call after this many seconds (app never hangs forever).
        timeout=MODEL_TIMEOUT_SECONDS,
        # Retry short network problems automatically.
        max_retries=MODEL_MAX_RETRIES,
        extra_body=extra,
    )
