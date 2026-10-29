"""
context.py - who is asking: the signed-in user.

Sprint 3, Part 2 separates two kinds of information:

  STATE   -> changes during a conversation (messages, tool results)
  CONTEXT -> fixed for the whole run (who the user is, their role, settings)

We pass a UserContext to the agent with every question:
    agent.stream(..., context=UserContext(...))

Then:
  - the middleware reads it to personalise the instructions
  - tools read it through ToolRuntime (hidden from the AI), for example to
    save a preference for the RIGHT user
"""

from dataclasses import dataclass


@dataclass(frozen=True)  # frozen=True: the values cannot be changed after creation
class UserContext:
    user_id: str  # the username, e.g. "maria"
    display_name: str  # shown in the app, e.g. "Maria Keller"
    role: str  # "manager" or "admin"
    answer_style: str  # one of the keys in config.ANSWER_STYLES
