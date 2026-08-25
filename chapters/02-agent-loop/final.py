"""Chapter 02 final — success case plus deliberate failure modes.

Run:
    python chapters/02-agent-loop/final.py                          # success
    python chapters/02-agent-loop/final.py --failure-mode max_turns
    python chapters/02-agent-loop/final.py --failure-mode malformed_args

Failure modes are features when they are *bounded* and *observable*.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from byoa.agent import AgentLoop
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ToolRegistry, Workspace, file_tools


def build_agent(script: list[object], root: Path, max_turns: int) -> AgentLoop:
    registry = ToolRegistry()
    registry.register_all(file_tools(Workspace(root)))
    llm = FakeLLM(script)  # type: ignore[arg-type]
    return AgentLoop(llm, registry, system_prompt="Use tools; be brief.", max_turns=max_turns)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--failure-mode",
        choices=["max_turns", "malformed_args", "repetition", "error_budget"],
    )
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "data.txt").write_text("answer=42\n")

        if args.failure_mode == "repetition":
            script = [scripted_tool_message(("read_file", {"path": "data.txt"})) for _ in range(8)]
            from byoa.agent.limits import RunLimits

            agent = build_agent(script, root, max_turns=20)
            agent.limits = RunLimits(max_turns=20, repeat_window=4)
            result = agent.run("Same call, same result, forever.")
        elif args.failure_mode == "error_budget":
            script = [scripted_tool_message(("missing_tool", {})) for _ in range(6)]
            from byoa.agent.limits import RunLimits

            agent = build_agent(script, root, max_turns=20)
            agent.limits = RunLimits(max_turns=20, max_consecutive_tool_errors=3)
            result = agent.run("Every tool fails.")
        elif args.failure_mode == "max_turns":
            # Model never stops calling tools -> loop must stop itself.
            script = [scripted_tool_message(("read_file", {"path": "data.txt"})) for _ in range(5)]
            agent = build_agent(script, root, max_turns=3)
            result = agent.run("Read data.txt forever.")
        elif args.failure_mode == "malformed_args":
            script = [
                scripted_tool_message(("read_file", {"wrong_key": True})),
                scripted_tool_message(("read_file", {"path": "data.txt"})),
                "Recovered: the file contains answer=42.",
            ]
            agent = build_agent(script, root, max_turns=6)
            result = agent.run("Read data.txt.")
        else:
            script = [
                scripted_tool_message(("read_file", {"path": "data.txt"})),
                "The file contains answer=42.",
            ]
            agent = build_agent(script, root, max_turns=6)
            result = agent.run("What is in data.txt?")

        print(result.trace.render())
        print(f"\nstop_reason={result.stop_reason!r} turns={result.turns}")
        print(f"tool errors observed: {result.trace.tool_errors()}")
        print(f"output: {result.output[:200]}")


if __name__ == "__main__":
    main()
