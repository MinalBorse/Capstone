"""
config.py - ALL settings of the app live in this one file.

Why one file?
    If every file read the .env file or had its own copy of a number
    (like "25 steps"), changing a setting would mean hunting through
    the whole project. Here, every setting has ONE home.

Other files do:   from app.config import DB_PATH, MODEL, ...

THE SPRINT 3 CONCEPTS USED HERE
    Harness: limits      -> section 6, "Safety limits": steps, rows, lengths (Part 5)
    Harness: time limits -> MODEL_TIMEOUT_SECONDS, MODEL_MAX_RETRIES          (Part 5)
    Two memory databases -> THREADS_DB_PATH and MEMORY_DB_PATH                (Part 4)
    Knowledge base       -> CATALOG_PATH, for agentic RAG                     (Part 1)
    Choosing models      -> MODEL, the default; the admin can change it       (Part 5)
    Personalisation      -> ANSWER_STYLES                                     (optional task)
    Secrets stay secret  -> the API key and admin password come from .env,
                            which is never uploaded to GitHub
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------
import os  # built-in: read environment variables
from pathlib import Path  # built-in: work with file paths on any OS

from dotenv import load_dotenv  # installed package: reads the .env file

# ---------------------------------------------------------------------------
# 1. Find the project folder
# ---------------------------------------------------------------------------
# __file__ is the path of THIS file (app/config.py).
# .resolve()  -> make it a full path, e.g. D:\AI app\Sprint3DataAnalyst\app\config.py
# .parent     -> the "app" folder
# .parent     -> the project folder
# This works no matter which folder you start the app from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 2. Load the .env file (your API key and model name live there)
# ---------------------------------------------------------------------------
# override=True means: if Windows already has an EMPTY variable with the
# same name, the value from .env wins. (This fixed the 401 error earlier.)
load_dotenv(PROJECT_ROOT / ".env", override=True)


# ---------------------------------------------------------------------------
# 3. App information (shown in the user interface)
# ---------------------------------------------------------------------------
APP_NAME = "InsightHub"
APP_TAGLINE = "Ask questions about your company data in plain language."


# ---------------------------------------------------------------------------
# 4. Paths
# ---------------------------------------------------------------------------
# The "/" operator JOINS path parts when used on Path objects.
DATA_DIR = PROJECT_ROOT / "data"

# The company data the agent analyses (read-only for the agent).
DB_PATH = DATA_DIR / "insighthub.duckdb"

# Two small SQLite databases for MEMORY (the pattern from Sprint 3, Part 4):
#   threads.db -> every conversation, saved automatically by LangGraph's checkpointer
#   memory.db  -> our own tables: conversation titles, preferences, settings, security log
THREADS_DB_PATH = DATA_DIR / "threads.db"
MEMORY_DB_PATH = DATA_DIR / "memory.db"

# The metric catalog: business definitions the agent can search (agentic RAG)
CATALOG_PATH = DATA_DIR / "metric_catalog.md"


# ---------------------------------------------------------------------------
# 5. Model settings
# ---------------------------------------------------------------------------
# os.getenv(NAME, DEFAULT): read NAME from the environment,
# or use DEFAULT if it is not set. So the model can be changed in .env
# without touching any code.
MODEL = os.getenv("INSIGHTHUB_MODEL", "openai/gpt-6-luna")

# OpenRouter speaks the same "language" as the OpenAI API,
# so we only need to point the client at this address.
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Seconds we wait for ONE model call before giving up.
MODEL_TIMEOUT_SECONDS = 60

# How many times a failed model call is retried (network hiccups).
MODEL_MAX_RETRIES = 2


# ---------------------------------------------------------------------------
# 6. Safety limits
# ---------------------------------------------------------------------------
# HARNESS (Sprint 3, Part 5): each limit protects against one specific risk.

# An agent decides by itself when to stop. This stops "runaway loops"
# (an agent that keeps calling tools forever and burns money).
MAX_AGENT_STEPS = 30  # used as LangGraph's recursion_limit (Part 3) in service.py

# A single SQL query may return at most this many rows to the model.
# Huge results waste tokens and make the model reason WORSE.
MAX_RESULT_ROWS = 50

# Questions longer than this are rejected before calling the model.
MAX_QUESTION_CHARS = 500

# Long-term memory limits: how many preferences we keep, and how long each may be.
# (Every preference is added to the AI's instructions, so we keep them short.)
MAX_PREFERENCES = 10
MAX_PREFERENCE_CHARS = 200

# How many past conversations the sidebar lists.
MAX_CONVERSATIONS_LISTED = 10


# How many of a user's recent "thumbs down" comments are added to the AI's
# instructions, so it learns from them (feedback loop).
MAX_FEEDBACK_LESSONS = 5

# How many catalog entries the search_catalog tool returns.
CATALOG_RESULTS = 3


# ---------------------------------------------------------------------------
# 7. Users, admin area and model choice
# ---------------------------------------------------------------------------
# On the very first start, an "admin" user is created with this password.
# After that, the admin creates the other users on the Admin page.
ADMIN_PASSWORD = os.getenv("INSIGHTHUB_ADMIN_PASSWORD", "").strip()
ADMIN_USERNAME = "admin"

# The two roles a user can have.
ROLES = {
    "manager": "Manager: asks questions",
    "admin": "Admin: asks questions and manages the app",
}

# Passwords are never stored as plain text. They are "hashed" many times
# (PBKDF2). More rounds = slower for attackers trying to guess passwords.
PASSWORD_HASH_ROUNDS = 200_000

# How each user can choose answers to look (personalisation).
# Key = stored value, value = what the AI is told.
ANSWER_STYLES = {
    "balanced": "Balanced: key numbers first, then a short explanation.",
    "concise": "Concise: at most three short sentences, numbers first.",
    "detailed": "Detailed: numbers first, then a fuller explanation with the evidence.",
    "formal": "Formal: written like a short business report.",
}

# Models the admin can pick from. The "~...-latest" names are OpenRouter
# aliases that always point to the newest model of that family
# (see Sprint 1, Part 2). Key = model slug, value = friendly name.
AVAILABLE_MODELS = {
    MODEL: "Default from .env",
    "openai/gpt-6-luna": "OpenAI GPT-6 Luna (course model)",
    "~openai/gpt-mini-latest": "OpenAI mini, newest",
    "~anthropic/claude-sonnet-latest": "Anthropic Claude Sonnet, newest",
    "~google/gemini-flash-latest": "Google Gemini Flash, newest",
}


# ---------------------------------------------------------------------------
# 8. LangSmith tracing (observability)
# ---------------------------------------------------------------------------
# LangChain sends traces to LangSmith AUTOMATICALLY when these variables are
# set in .env. No code is needed to turn it on; this function only reports
# whether it is on, so the Admin page can show it.
def langsmith_enabled() -> bool:
    """True when LangSmith tracing is switched on in .env."""
    tracing_on = os.getenv("LANGSMITH_TRACING", "").strip().lower() == "true"
    has_key = bool(os.getenv("LANGSMITH_API_KEY", "").strip())
    return tracing_on and has_key


LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "default")


# ---------------------------------------------------------------------------
# 9. A custom error type for setup problems
# ---------------------------------------------------------------------------
class ConfigError(RuntimeError):
    """Raised when the app is not set up correctly (for example: no API key).

    Having our OWN error type lets other code recognise setup problems
    and show a helpful message instead of a scary traceback.
    """


# ---------------------------------------------------------------------------
# 10. Read and check the API key
# ---------------------------------------------------------------------------
def get_api_key() -> str:
    """Return the OpenRouter API key, or raise ConfigError if it looks wrong.

    This is a FUNCTION (not a constant) on purpose: the check only runs
    when a model is actually needed. Pages that do not use the model
    (like the data overview) keep working even without a key.
    """
    # .strip() removes spaces that are easily copied by accident.
    key = os.getenv("OPENROUTER_API_KEY", "").strip()

    # Every OpenRouter key starts with "sk-or-". This one check catches:
    # an empty key, the placeholder text, and keys from other providers.
    if not key.startswith("sk-or-"):
        raise ConfigError(
            "Your OpenRouter API key is missing or invalid. "
            "Add it to the .env file as OPENROUTER_API_KEY=sk-or-... and restart the app."
        )
    return key


# ---------------------------------------------------------------------------
# 11. Which model provider? OpenRouter (the default) or a model on THIS computer
# ---------------------------------------------------------------------------
# A local model (LM Studio, Ollama) keeps every prompt on this computer: nothing is
# sent to a cloud provider. Both servers speak the OpenAI-style API, so the same client
# is used with another address.
PROVIDERS = ("openrouter", "local")
DEFAULT_LOCAL_BASE_URL = (
    "http://localhost:1234/v1"  # LM Studio. For Ollama use http://localhost:11434/v1
)


def llm_provider() -> str:
    """'openrouter' (default) or 'local', from LLM_PROVIDER in .env.

    Read at call time, so a test can change it.
    """
    value = os.getenv("LLM_PROVIDER", "openrouter").strip().lower()
    if value not in PROVIDERS:
        raise ConfigError(f"LLM_PROVIDER must be one of {', '.join(PROVIDERS)}, not '{value}'.")
    return value


def local_base_url() -> str:
    """Where the local model server listens."""
    return os.getenv("LOCAL_BASE_URL", DEFAULT_LOCAL_BASE_URL).strip() or DEFAULT_LOCAL_BASE_URL


def local_model() -> str:
    """The model name the local server should use (the server lists its models)."""
    return os.getenv("LOCAL_MODEL", "local-model").strip() or "local-model"


def where_data_goes() -> dict:
    """Plain facts for the Admin panel: does company data leave this computer, and how?"""
    local = llm_provider() == "local"
    traced = langsmith_enabled()
    doors = []
    if not local:
        doors.append("prompts and tool results go to OpenRouter and the model provider")
    if traced:
        doors.append("every step is also sent to LangSmith")
    return {
        "model": "a model on this computer" if local else "OpenRouter (cloud)",
        "tracing": "LangSmith is ON" if traced else "LangSmith is off",
        "stays_local": not doors,
        "doors": doors,
    }


def data_stays_local() -> bool:
    """True only when the model runs here AND no tracing service receives the prompts."""
    return where_data_goes()["stays_local"]
