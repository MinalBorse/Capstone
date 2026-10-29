"""
fake_model.py - a pretend AI for tests.

Real AI calls cost money, need internet and give different answers each time.
This fake model simply returns the replies we give it, in order. That lets us
test the whole agent loop (tools, middleware, memory) for free and reliably.
"""

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedModel(BaseChatModel):
    """Returns the AIMessages in `replies`, one per call."""

    replies: list = []
    seen_prompts: list = []  # the system prompt of every call, for checks

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self  # the fake model does not need the tool list

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        first = messages[0]
        self.seen_prompts.append(first.content if isinstance(first, SystemMessage) else "")
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    """An AI reply that asks for one tool."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])
