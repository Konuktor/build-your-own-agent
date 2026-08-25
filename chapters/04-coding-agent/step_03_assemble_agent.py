"""Step 3 — Assemble the CodingAgent and watch a full run.

Run:
    python chapters/04-coding-agent/step_03_assemble_agent.py --demo
    python chapters/04-coding-agent/step_03_assemble_agent.py --task "..."   # live

CodingAgent = Workspace + file tools + shell policy + todo list + AgentLoop
with context fitting. Nothing else — see src/byoa/agent/coding.py.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.llm import LLM, FakeLLM, scripted_tool_message


def demo_script(python: str) -> list[object]:
    verify = f'"{python}" -c "from calc import multiply; assert multiply(3, 4) == 12"'
    return [
        scripted_tool_message(("list_files", {})),
        scripted_tool_message(("read_file", {"path": "calc.py"})),
        scripted_tool_message(
            ("todo_write", {"items": [{"description": "add multiply()", "status": "in_progress"}]})
        ),
        scripted_tool_message(
            (
                "apply_edit",
                {
                    "path": "calc.py",
                    "old_string": "def subtract(a: float, b: float) -> float:\n    return a - b",
                    "new_string": (
                        "def subtract(a: float, b: float) -> float:\n    return a - b\n\n\n"
                        "def multiply(a: float, b: float) -> float:\n    return a * b"
                    ),
                },
            )
        ),
        scripted_tool_message(("run_command", {"command": verify})),
        scripted_tool_message(
            ("todo_write", {"items": [{"description": "add multiply()", "status": "done"}]})
        ),
        "Added multiply() to calc.py and verified 3*4==12 by running Python.",
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo",
        action="store_true",
        default=True,
        help="offline scripted run (default when --task is absent)",
    )
    parser.add_argument("--task", type=str, default=None)
    parser.add_argument("--workspace", type=Path, default=Path("examples/demo_repo"))
    args = parser.parse_args()

    if not args.task:
        args.demo = True

    import shutil
    import tempfile

    # Always work on a throwaway copy: never mutate examples/demo_repo.
    workspace = Path(tempfile.mkdtemp(prefix="byoa-ch04-step3-")) / "demo_repo"
    shutil.copytree(args.workspace, workspace)

    import sys

    config = CodingAgentConfig(workspace_root=workspace)
    llm: LLM
    task: str
    if args.demo:
        llm = FakeLLM(demo_script(sys.executable))  # type: ignore[arg-type]
        task = "Add a multiply function to calc.py and verify it works."
    else:
        from byoa.llm import OpenAICompatLLM

        llm = OpenAICompatLLM()
        task = str(args.task)

    agent = CodingAgent(llm=llm, config=config)
    result = agent.run(task)

    print(result.trace.render())
    print(f"\nstop_reason={result.stop_reason} turns={result.turns}")
    print("\ntask list at end of run:")
    print(agent.todos.render())


if __name__ == "__main__":
    main()
