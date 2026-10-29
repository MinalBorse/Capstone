"""Lesson 1: watch the ReAct loop (Thought -> Action -> Observation) in your terminal.

Run:  uv run python lesson1_react.py "Why did gross margin drop last month?"
"""

import sys

from langchain_core.messages import AIMessage, ToolMessage

from app.agents.analyst import build_analyst

MAX_STEPS = 25  # recursion limit: stops runaway loops (Part 1, "Cons")


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Which territory had the lowest gross margin last month?"
    agent = build_analyst()
    print(f"\nQUESTION: {question}\n")

    step = 0
    for update in agent.stream(
        {"messages": [{"role": "user", "content": question}]},
        config={"recursion_limit": MAX_STEPS},
        stream_mode="updates",
    ):
        for node_output in update.values():
            for msg in (node_output or {}).get("messages", []):
                if isinstance(msg, AIMessage) and msg.tool_calls:
                    for call in msg.tool_calls:
                        step += 1
                        if msg.content:
                            print(f"[{step}] THOUGHT: {msg.content}")
                        print(f"[{step}] ACTION: {call['name']}({call['args']})")
                elif isinstance(msg, ToolMessage):
                    preview = str(msg.content)[:400]
                    print(f"    OBSERVATION: {preview}\n")
                elif isinstance(msg, AIMessage):
                    print(f"FINAL ANSWER:\n{msg.content}\n")
    print(f"Tool calls used: {step}")


if __name__ == "__main__":
    main()
