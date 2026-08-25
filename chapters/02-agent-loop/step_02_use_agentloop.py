"""Step 2 — Same behavior with the reusable AgentLoop class.

Run: python chapters/02-agent-loop/step_02_use_agentloop.py

AgentLoop adds on top of the hand-rolled version: a Trace of every event,
an optional on_event hook, context-window fitting (Chapter 03), and typed
results (AgentResult with stop_reason).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.agent import AgentLoop
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ToolRegistry, Workspace, file_tools, make_tool


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "todo.txt").write_text("1. water the plants\n")

        registry = ToolRegistry()
        registry.register_all(file_tools(Workspace(root)))
        registry.register(
            make_tool(
                "get_weather",
                "Returns today's weather.",
                {"type": "object", "properties": {}, "additionalProperties": False},
                lambda args: "sunny, 24C",
            )
        )

        llm = FakeLLM(
            [
                scripted_tool_message(("get_weather", {}), content=None),
                scripted_tool_message(("read_file", {"path": "todo.txt"})),
                "It's sunny and 24C. Your todo says: 1. water the plants.",
            ]
        )

        agent = AgentLoop(
            llm,
            registry,
            system_prompt="You are helpful.",
            max_turns=6,
            on_event=lambda e: print("event:", e.render()),
        )
        result = agent.run("Should I water the plants outside? What's on my list?")

        print("\n--- trace ---")
        print(result.trace.render())
        print(f"\nstop_reason={result.stop_reason} turns={result.turns}")
        print("output:", result.output)


if __name__ == "__main__":
    main()
