"""Chapter 04 final — the coding agent end-to-end against the demo repo.

Run (offline, no key):
    python chapters/04-coding-agent/final.py --demo
    python chapters/04-coding-agent/final.py --demo --reset   # restore demo_repo first

The scripted model performs the canonical loop:
inspect -> plan -> modify -> test -> report, entirely inside examples/demo_repo.

For real usage prefer the CLI:
    byoa-agent "<task>" --workspace examples/demo_repo --allow 'pytest*'
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_REPO = REPO_ROOT / "examples" / "demo_repo"

OLD = "def subtract(a: float, b: float) -> float:\n    return a - b"
NEW = OLD + "\n\n\ndef multiply(a: float, b: float) -> float:\n    return a * b"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="offline scripted run on a temp copy")
    args = parser.parse_args()
    if not args.demo:
        parser.error("this offline demo requires --demo; see README for live usage")

    from byoa.agent.coding import CodingAgent, CodingAgentConfig
    from byoa.llm import FakeLLM, scripted_tool_message

    # Work on a throwaway copy so the checked-in demo repo is never mutated.
    workspace = Path(tempfile.mkdtemp(prefix="byoa-ch04-")) / "demo_repo"
    shutil_copytree(DEMO_REPO, workspace)

    probe = "import sys; sys.path.insert(0, '.'); from calc import multiply"
    verify = f'"{sys.executable}" -c "{probe}; assert multiply(6, 7) == 42"'
    script = [
        scripted_tool_message(("list_files", {})),
        scripted_tool_message(("grep_search", {"pattern": r"^def ", "glob": "*.py"})),
        scripted_tool_message(("read_file", {"path": "calc.py"})),
        scripted_tool_message(
            (
                "todo_write",
                {
                    "items": [
                        {"description": "add multiply()", "status": "in_progress"},
                        {"description": "verify 6*7 == 42", "status": "pending"},
                    ]
                },
            )
        ),
        scripted_tool_message(
            ("apply_edit", {"path": "calc.py", "old_string": OLD, "new_string": NEW})
        ),
        scripted_tool_message(("run_command", {"command": verify})),
        scripted_tool_message(
            (
                "todo_write",
                {
                    "items": [
                        {"description": "add multiply()", "status": "done"},
                        {"description": "verify 6*7 == 42", "status": "done"},
                    ]
                },
            )
        ),
        "Added multiply(a, b). Verified with an inline check: exit_code=0. Done.",
    ]

    llm = FakeLLM(script)  # type: ignore[arg-type]
    config = CodingAgentConfig(workspace_root=workspace)
    agent = CodingAgent(llm=llm, config=config)

    result = agent.run("Add a multiply function to calc.py and verify it.")

    print("=" * 62)
    print("CODING AGENT RUN (scripted, offline)")
    print("=" * 62)
    print(result.trace.render())
    print("-" * 62)
    print(f"stop_reason={result.stop_reason} turns={result.turns}")
    print("\ntask list:")
    print(agent.todos.render())
    print("\ncalc.py now contains multiply:", "def multiply" in (workspace / "calc.py").read_text())


def shutil_copytree(src: Path, dst: Path) -> None:
    import shutil

    shutil.copytree(src, dst)


if __name__ == "__main__":
    main()
