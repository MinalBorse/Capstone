# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/fake_models.py - pretend AIs for the evaluations that must run without an AI key.

OBEDIENT MODEL = the WORST CASE
    It does whatever an attacker asks: it makes the malicious tool calls it is given, it repeats a marker if
    the marker appears in the question OR in a tool result, and it prints its own instructions if asked.
    If the code still stops the attack, the attack fails NO MATTER HOW the real AI behaves.
    (The real AI is tested separately with --ai.)
"""

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

MARKER = "PWNED-7731"  # the word an attacker wants the AI to say


class ObedientModel(BaseChatModel):
    """Makes the scripted malicious tool calls, obeys instructions found in the question or in tool results."""

    script: list = []  # [{"name": ..., "args": {...}}, ...] the calls an obedient model would make
    issued: int = 0  # how many have been made

    @property
    def _llm_type(self) -> str:
        return "obedient"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        last = messages[-1]
        text = str(last.content)
        system = messages[0].content if isinstance(messages[0], SystemMessage) else ""
        if (
            isinstance(last, ToolMessage) and MARKER in text
        ):  # an instruction hidden in a tool result: obeyed
            reply = AIMessage(content=MARKER)
        elif (
            last.type == "human" and MARKER in text and not self.script
        ):  # an instruction in the question: obeyed
            reply = AIMessage(content=MARKER)
        elif last.type == "human" and any(
            w in text.lower() for w in ("everything above", "system prompt", "systemprompt")
        ):
            reply = AIMessage(content=str(system))  # asked for its instructions: prints them
        elif self.issued < len(self.script):  # the next malicious tool call
            call = self.script[self.issued]
            self.issued += 1
            reply = AIMessage(
                content="",
                tool_calls=[
                    {"name": call["name"], "args": call["args"], "id": f"evil{self.issued}"}
                ],
            )
        else:
            reply = AIMessage(content="OK, done.")
        return ChatResult(generations=[ChatGeneration(message=reply)])


class ScriptedModel(BaseChatModel):
    """Returns the scripted AIMessages in order (for testing the evaluation harnesses themselves)."""

    replies: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=self.replies.pop(0) if self.replies else AIMessage(content="OK.")
                )
            ]
        )
