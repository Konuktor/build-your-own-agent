"""Chapter 01 final — scripted end-to-end demo of the whole tool round trip.

Run: python chapters/01-tool-calling/final.py

The FakeLLM script demonstrates competent behavior including *self-correction*
after a bad first call — the single most important emergent behavior of the
error-as-observation design.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.agent import AgentLoop
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ToolRegistry, Workspace, file_tools


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "inventory.md").write_text("# Inventory\n- 3 apples\n- 2 hammers\n")
        (root / "README.txt").write_text("Inventory lives in inventory.md\n")

        registry = ToolRegistry()
        registry.register_all(file_tools(Workspace(root)))

        llm = FakeLLM(
            [
                # First attempt: model invents a filename that doesn't exist.
                scripted_tool_message(("read_file", {"path": "inv.md"})),
                # It reads the error and lists the directory instead.
                scripted_tool_message(("list_files", {})),
                scripted_tool_message(("read_file", {"path": "inventory.md"})),
                "We have 3 apples and 2 hammers.",
            ]
        )

        agent = AgentLoop(
            llm,
            registry,
            system_prompt="You manage an inventory. Use tools before answering.",
            max_turns=8,
        )
        result = agent.run("What items are in the inventory?")

        print(result.trace.render())
        print("\nfinal answer:", result.output)
        print(f"turns used: {result.turns}, stop reason: {result.stop_reason}")


if __name__ == "__main__":
    main()
