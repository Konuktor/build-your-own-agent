"""Step 1 — The agent loop written by hand (~40 lines, no framework).

Run: python chapters/02-agent-loop/step_01_loop_by_hand.py

Once you have written this yourself, AgentLoop in src/byoa/agent/loop.py will
hold no surprises: it is this loop plus tracing, hooks, and context fitting.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.llm import LLM, FakeLLM, Message, scripted_tool_message
from byoa.tools import ToolRegistry, Workspace, file_tools


def hand_rolled_loop(llm: LLM, tools: ToolRegistry, task: str, max_turns: int = 8) -> str:
    messages: list[Message] = [
        Message(role="system", content="Use tools. Stop when you can answer."),
        Message(role="user", content=task),
    ]
    schemas = tools.schemas()

    for turn in range(1, max_turns + 1):
        response = llm.complete(messages, tools=schemas)
        assistant = response.message
        messages.append(assistant)

        if not assistant.tool_calls:                      # termination contract
            print(f"[turn {turn}] final answer")
            return assistant.text()

        for call in assistant.tool_calls:
            print(f"[turn {turn}] -> {call.name}({call.arguments})")
            observation = tools.execute(call.name, call.arguments)  # never raises
            print(f"[turn {turn}] <- {observation[:80]}...")
            messages.append(Message(role="tool", content=observation, tool_call_id=call.id))

    return "(stopped: max_turns reached)"


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "recipe.txt").write_text("Pancakes: flour, milk, eggs. Serves 4.\n")

        registry = ToolRegistry()
        registry.register_all(file_tools(Workspace(root)))

        llm = FakeLLM(
            [
                scripted_tool_message(("list_files", {})),
                scripted_tool_message(("read_file", {"path": "recipe.txt"})),
                "Pancakes need flour, milk, and eggs, and serve 4 people.",
            ]
        )
        answer = hand_rolled_loop(llm, registry, "What does the recipe serve?")
        print("\nanswer:", answer)


if __name__ == "__main__":
    main()
