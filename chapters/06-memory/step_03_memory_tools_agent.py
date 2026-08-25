"""Step 3 — Give the memory to the agent as tools.

Run: python chapters/06-memory/step_03_memory_tools_agent.py

Once remember/recall/forget are tools, the model decides what is worth
remembering — and the trace shows exactly what it chose to store.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.agent import AgentLoop
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.memory import MEMORY_FILENAME, PersistentMemory, memory_tools
from byoa.tools import ToolRegistry


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        memory = PersistentMemory(Path(tmp) / MEMORY_FILENAME)
        registry = ToolRegistry()
        registry.register_all(memory_tools(memory))

        llm = FakeLLM(
            [
                scripted_tool_message(
                    ("remember", {"key": "user/name", "text": "Ada writes compilers"})
                ),
                scripted_tool_message(("recall", {"key": "user/name"})),
                "Nice to meet you again — you write compilers!",
            ]
        )
        agent = AgentLoop(llm, registry, system_prompt="Persist important user facts.")
        result = agent.run("Remember that my name is Ada and I write compilers. Then greet me.")

        print(result.trace.render())
        print("\nmemory file now holds:", list(memory.keys()))
        print("recall:", memory.recall("user/name"))


if __name__ == "__main__":
    main()
