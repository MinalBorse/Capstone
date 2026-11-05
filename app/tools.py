"""
tools.py - the agent's "hands": the ONLY ways the AI can touch the data.

WHAT THIS FILE DOES
    It defines the 6 tools the agent can use, and hands them to the agent as
    one list (ANALYST_TOOLS, at the bottom). analyst.py passes that list to
    create_agent(tools=...).

THE SPRINT 3 CONCEPTS USED HERE
    Function calling            -> the @tool functions in Layer 2           (Part 1)
    Tool descriptions for the AI-> each @tool docstring says WHEN to use it  (Part 1)
    Errors as observations      -> every problem is RETURNED as text         (Part 1, ReAct)
    Agentic RAG                 -> search_catalog: the agent decides when   (Part 1)
    ToolRuntime                 -> remember_preference knows the user        (Part 2)
    Guardrails                  -> SELECT-only check, table whitelist,
                                   50-row limit, checked preferences         (Part 2)
    Long-term memory, step A    -> remember_preference: "Acquire"            (Part 4)
    The AI decides, code does   -> compare_segments calls tested maths       (Part 5)
    the maths

IMPORTANT: the docstrings of the @tool functions are SENT TO THE AI as its
instructions. The "#" comments are NOT: only people read them.

Three rules every tool follows:
  1. One job per tool (small, focused tools are easier for the AI to choose).
  2. The docstring is written FOR THE AI: it says WHEN to use the tool.
  3. Errors are RETURNED as text, never raised. The text becomes the
     agent's "observation", so it can read the problem and fix its next step.

Each tool has two layers:
  - a plain Python function ending in _impl  -> does the work, easy to test
  - a small @tool wrapper                     -> what the AI sees
"""

import duckdb
from langchain.tools import ToolRuntime, tool

from app import analytics, catalog, memory
from app.config import MAX_RESULT_ROWS
from app.context import UserContext
from app.database import (
    DatabaseMissingError,
    fetch,
    list_table_names,
    rows_to_text,
)
from app.security import find_misuse

# Words an SQL query must start with to be allowed (read-only queries).
# GUARDRAIL (Part 2): run_sql_impl refuses anything else, like DELETE or DROP.
ALLOWED_QUERY_STARTS = ("select", "with")


# ===========================================================================
# Layer 1: plain Python functions (no AI involved)
# ===========================================================================
# These "cooks" do the real work. They are normal functions, so the tests in
# tests/test_tools.py can call them directly, without any AI.
# Every one of them RETURNS a message instead of crashing ("errors as
# observations"): the agent reads the message and fixes its next step.
# --- Tool 1: list_tables (the agent's first look at the data) ---------------
def list_tables_impl() -> str:
    """Return all table names as one line of text."""
    try:
        return "Tables: " + ", ".join(list_table_names())
    except DatabaseMissingError as error:
        return f"ERROR: {error}"


# --- Tool 2: describe_table (the columns, so the SQL has no typos) ----------
def describe_table_impl(table_name: str) -> str:
    """Return the columns, their types and 3 sample rows of one table."""
    try:
        known_tables = list_table_names()
    except DatabaseMissingError as error:
        return f"ERROR: {error}"

    # GUARDRAIL (Part 2): a WHITELIST check. The name must be EXACTLY one of the real tables.
    # This gives the AI a helpful message for typos ("ordrs"), and it is
    # also a safety check, because the name is put into the SQL below.
    if table_name not in known_tables:
        return f"ERROR: unknown table '{table_name}'. Known tables: {', '.join(known_tables)}"

    # DESCRIBE returns one row per column: (name, type, ...)
    _, columns = fetch(f"DESCRIBE {table_name}")
    # Sample rows show what the values LOOK like (e.g. discount 0.05, not 5)
    sample_headers, sample_rows = fetch(f"SELECT * FROM {table_name} LIMIT 3")

    column_lines = "\n".join(f"- {col[0]} ({col[1]})" for col in columns)
    return (
        f"Columns of {table_name}:\n{column_lines}\n"
        f"Sample rows:\n{rows_to_text(sample_headers, sample_rows)}"
    )


# --- Tool 3: run_sql (flexible lookups, with 3 guardrails) -----------------
def run_sql_impl(query: str) -> str:
    """Run one read-only SQL query and return up to MAX_RESULT_ROWS rows."""
    # Remove spaces at both ends and a trailing ";"
    cleaned = query.strip().rstrip(";")

    # Safety layer 1: only SELECT / WITH queries.
    # (Safety layer 2 is the read-only database connection in database.py,
    #  which blocks ANY change even if a tricky query gets past this check.)
    if not cleaned.lower().startswith(ALLOWED_QUERY_STARTS):
        return "ERROR: only read-only SELECT queries are allowed."

    try:
        # Ask for ONE row more than the limit. If we get it, we know the
        # result was cut off and can tell the AI.
        headers, rows = fetch(cleaned, max_rows=MAX_RESULT_ROWS + 1)
    except DatabaseMissingError as error:
        return f"ERROR: {error}"
    except (
        duckdb.Error
    ) as error:  # SQL mistakes: wrong column, syntax error, blocked file access ...
        return (
            f"ERROR: {error}. Check table and column names. "
            "Do not use reserved words like month, year or at as column aliases."
        )

    # Errors as observations: an empty result is TOLD to the agent, with a hint.
    if not rows:
        return "Query returned no rows. Check your filters (dates, spelling of names)."

    # GUARDRAIL (Part 2): at most MAX_RESULT_ROWS (50) rows reach the AI, so a huge
    # result can never flood its context window or the token bill.

    text = rows_to_text(headers, rows[:MAX_RESULT_ROWS])
    if len(rows) > MAX_RESULT_ROWS:
        text += f"\n(showing first {MAX_RESULT_ROWS} rows; aggregate with GROUP BY or add LIMIT)"
    return text


# --- Tool 4: compare_segments (the detective: WHY did a metric change?) -----
# "The AI DECIDES, the code does the MATHS" (Part 5): the maths lives in
# analytics.py, where it is tested. When the AI wrote this comparison as SQL
# itself, the same question gave four different answers.
def compare_segments_impl(dimension: str, territory: str = "", month: str = "") -> str:
    """Compare a month with the month before it, per segment (see analytics.py)."""
    try:
        result = analytics.compare_segments(dimension, territory or None, month=month or None)
    except ValueError as error:  # unknown dimension, or a wrong / unfinished month
        return f"ERROR: {error}"
    except DatabaseMissingError as error:
        return f"ERROR: {error}"
    return analytics.comparison_to_text(result)


# --- Tool 5: search_catalog (AGENTIC RAG, Part 1) ---------------------------
# Retrieval = catalog.search() (BM25 keyword search over data/metric_catalog.md).
# "Agentic": the AGENT decides whether to search and with which words, and the
# "Try other words" message lets it search again (query rewriting).
def search_catalog_impl(query: str) -> str:
    """Search the metric catalog and return the best entries as text."""
    results = catalog.search(query)
    if not results:
        return (
            "No catalog entry matches. Try other words (for example the metric's "
            "full name), or answer with the definitions you already have."
        )
    parts = [f"[{entry.title}] (match score {score})\n{entry.text}" for entry, score in results]
    return "\n\n".join(parts)


# --- Tool 6: remember_preference (LONG-TERM MEMORY, step A: "Acquire", Part 4) -
# The only tool that WRITES, and only to memory.db, never to the company data.
def remember_preference_impl(user_id: str, preference: str) -> str:
    """Save a user preference to long-term memory (app/memory.py).

    Security note: saved preferences are added to the AI's instructions in
    EVERY future conversation. So we check them with the same misuse rules
    as questions. Otherwise someone could "save" an attack once and have it
    run forever (a stored prompt injection).
    """
    # GUARDRAIL (Part 2): the same trick rules as for questions (security.py).
    reason = find_misuse(preference)
    if reason:
        memory.log_security_event("blocked preference", f"{user_id}: {reason}: {preference}")
        return f"ERROR: this preference was not saved because it {reason}."
    # Step B, "Build": memory.add_preference() checks and stores it.
    # Step C, "Connect": the analyst_prompt middleware puts it in the instructions.
    return memory.add_preference(user_id, preference)


# ===========================================================================
# Layer 2: the tools the AI can call
# ===========================================================================
# @tool turns a function into a tool. LangChain sends the AI:
#   - the function NAME         -> what the tool is called
#   - the DOCSTRING             -> when to use it
#   - the PARAMETERS + types    -> what to pass in
# The AI never runs Python itself; it only asks for a tool by name.
#
# FUNCTION CALLING (Sprint 3, Part 1) happens here:
#   1. LangChain turns each @tool into a schema: name, description, parameters.
#   2. The model answers with a "tool call": {"name": "run_sql", "args": {...}}.
#   3. LangGraph's "tools" node runs the matching function below.
#   4. Its return text goes back to the model as a ToolMessage (the observation).
# Each @tool only passes the order on to its "_impl" cook in Layer 1.


@tool
def list_tables() -> str:
    """List all tables in the company database.
    Use this first when you do not yet know which tables exist."""
    return list_tables_impl()


@tool
def describe_table(table_name: str) -> str:
    """Show the columns, data types and 3 sample rows of one table.
    Use this before writing SQL against a table you have not described yet."""
    return describe_table_impl(table_name)


@tool
def run_sql(query: str) -> str:
    """Run one read-only DuckDB SQL query (SELECT or WITH only) and return up to 50 rows.
    Use this for lookups, rankings, trends and totals.
    Aggregate in SQL instead of fetching raw rows.
    If the result starts with ERROR, read it, fix the query and try again."""
    return run_sql_impl(query)


@tool
def compare_segments(dimension: str, territory: str = "", month: str = "") -> str:
    """Explain WHY a metric changed: compares one month with the month before it
    for each segment, showing revenue, gross margin % and discount rate,
    sorted by margin change (biggest drop first).

    dimension: one of "territory", "customer", "product", "category".
    territory: optional. Set it (e.g. "Southwest") to drill down inside one territory.
    month:     optional, written as YYYY-MM (e.g. "2026-08"). Leave empty for the last
               full month. ALWAYS set it when the question names a month.

    Use this for questions like "why did margin drop?". Start with dimension="territory",
    then drill down into the segment that explains the change.
    For periods that are not one month (a quarter, a year), use run_sql instead."""
    return compare_segments_impl(dimension, territory, month)


@tool
def search_catalog(query: str) -> str:
    """Search the company's metric catalog: official business definitions, formulas,
    policies (for example the discount policy) and what tables and columns mean.
    Use it when a question uses a business term you are not sure how to calculate
    (e.g. "active customer", "average order value"), or to explain WHY a number
    matters (e.g. whether a discount breaks the policy).
    If nothing useful comes back, search again with different words."""
    return search_catalog_impl(query)


# TOOLRUNTIME (Part 2): "runtime" is a hidden parameter. The AI's schema only
# shows "preference"; LangChain fills in runtime with the user's context.
@tool
def remember_preference(preference: str, runtime: ToolRuntime[UserContext]) -> str:
    """Save how the user wants future answers to look, so it is remembered in every
    future conversation. Use it ONLY when the user asks you to always or never do
    something, e.g. "always show amounts in thousands" or "keep answers short".
    Write the preference as a short instruction."""
    # runtime is filled in by LangChain and is HIDDEN from the AI: the AI only
    # sees "preference". runtime.context tells us WHICH user is signed in, so
    # the preference is saved for the right person (Sprint 3, Part 2: ToolRuntime).
    return remember_preference_impl(runtime.context.user_id, preference)


# The list of tools given to the Analyst agent (analyst.py: create_agent(tools=...)).
# To add a tool: write its _impl cook and its @tool card, then add ONE line here.
# Five tools only READ; remember_preference WRITES to memory.db (never to the
# company database), and checks its input before saving.
ANALYST_TOOLS = [
    list_tables,
    describe_table,
    run_sql,
    compare_segments,
    search_catalog,
    remember_preference,
]
