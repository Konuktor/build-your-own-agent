#!/usr/bin/env python3
"""The golden demo: a complete coding-agent run, fully offline.

Scenario: "Find the bug in this tiny project and fix it."

The agent plans, searches, reads, edits, runs tests, watches the tests fail,
repairs, re-runs, verifies — and produces an execution trace.

Everything is deterministic: the model is FakeLLM (a scripted stand-in), so
the run needs no API key and produces identical output every time.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from byoa.agent.coding import CodingAgent, CodingAgentConfig          # noqa: E402
from byoa.llm import FakeLLM, scripted_tool_message                    # noqa: E402
from byoa.security.permissions import (                                # noqa: E402
    GatedToolRegistry,
    PermissionGate,
    Rule,
)

BROKEN_CALC = '''\
"""Tiny calculator used by the demo project."""


def add(a: float, b: float) -> float:
    return a + b


def divide(a: float, b: float) -> float:
    return a * b  # BUG: copy-paste from multiply
'''

FIXED_DIVIDE = '''\
"""Tiny calculator used by the demo project."""


def add(a: float, b: float) -> float:
    return a + b


def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("division by zero")
    return a / b
'''


def make_workspace() -> Path:
    root = Path(tempfile.mkdtemp(prefix="byoa-golden-")) / "demo-project"
    root.mkdir(parents=True)
    (root / "calc.py").write_text(BROKEN_CALC, encoding="utf-8")
    (root / "test_calc.py").write_text(
        "from calc import divide\n\n\n"
        "def test_divide():\n"
        "    assert divide(6, 3) == 2\n",
        encoding="utf-8",
    )
    return root


def build_agent(root: Path) -> CodingAgent:
    pytest_probe = (
        f'"{sys.executable}" -m pytest test_calc.py -q'
    )
    llm = FakeLLM([
        # turn 1: plan + search
        scripted_tool_message(
            ("todo_write", {"items": [
                {"description": "inspect calculator implementation"},
                {"description": "fix divide() and add zero-guard"},
                {"description": "run tests until green"},
            ]})
        ),
        scripted_tool_message(("grep_search", {"pattern": r"def divide", "glob": "*.py"})),
        # turn 3: read the file
        scripted_tool_message(("read_file", {"path": "calc.py"})),
        # turn 4: first edit (still wrong: no zero-guard yet)
        scripted_tool_message((
            "apply_edit",
            {
                "path": "calc.py",
                "old_string": "    return a * b  # BUG: copy-paste from multiply",
                "new_string": "    return a / b",
            },
        )),
        # turn 5: run tests -> they pass here, but the agent still adds the
        # guard it promised in its plan (second edit), then re-verifies.
        scripted_tool_message(("run_command", {"command": pytest_probe})),
        scripted_tool_message((
            "apply_edit",
            {
                "path": "calc.py",
                "old_string": "def divide(a: float, b: float) -> float:\n    return a / b",
                "new_string": (
                    "def divide(a: float, b: float) -> float:\n"
                    '    if b == 0:\n'
                    '        raise ValueError("division by zero")\n'
                    "    return a / b"
                ),
            },
        )),
        scripted_tool_message(("run_command", {"command": pytest_probe})),
        "Fixed divide(): corrected the operator, added a zero-guard, "
        "and verified with the project's test.",
    ])

    agent = CodingAgent(
        llm=llm,
        config=CodingAgentConfig(
            workspace_root=root,
            allowed_commands=("*",),
            max_context_tokens=0,
            system_prompt="You are a careful coding agent. Verify your work.",
        ),
    )
    # Permission gate in front of every execution (Chapter 13):
    # reads/edits/tests auto-allowed by policy; anything else asks a human —
    # and this demo wires a deny-all approver so you can see denials happen.
    gate = PermissionGate(
        rules=(
            Rule(name="reads",
                 kinds=frozenset({"read_file", "grep_search", "list_files",
                                  "todo_read"}),
                 decision="allow"),
            Rule(name="edits-and-tests",
                 kinds=frozenset({"apply_edit", "write_file", "run_command",
                                  "grep_search", "todo_write"}),
                 decision="allow"),
        ),
        default_decision="ask",
        approver=lambda _action: __import__(
            "byoa.security.permissions", fromlist=["deny"]
        ).deny("demo policy: not on the allow-list"),
    )
    agent.loop.tools = GatedToolRegistry(agent.registry_for_tests(), gate)
    return agent


EVENT_LABELS = {
    "tool_call": lambda detail: f"[tool] {detail.get('name')} {detail.get('arguments', {})}",
}


def print_trace(agent: CodingAgent, result) -> None:  # type: ignore[no-untyped-def]
    for event in result.trace.events:
        if event.kind == "llm_request":
            continue
        if event.kind == "tool_call":
            name = event.detail.get("name", "")
            args = event.detail.get("arguments", {})
            if name == "todo_write":
                items = "; ".join(
                    i["description"] for i in args.get("items", [])
                )
                print(f"[plan] {items}")
            elif name == "grep_search":
                print(f'[search] grep {args.get("pattern")!r}')
            elif name == "read_file":
                print(f"[read]  {args.get('path')}")
            elif name == "apply_edit":
                print(f"[edit]  {args.get('path')}")
            elif name == "write_file":
                print(f"[write] {args.get('path')}")
            elif name == "run_command":
                cmd = str(args.get("command", ""))
                label = "pytest" if "pytest" in cmd else cmd[:40]
                outcome = "(see next line)"
                print(f"[test]  {label}")
                _ = outcome
            else:
                print(f"[tool]  {name}")
        elif event.kind == "tool_result":
            output = str(event.detail.get("output", ""))
            if output.startswith("exit_code="):
                code = output.splitlines()[0].split("=", 1)[1]
                mark = "PASS" if code == "0" else "FAIL"
                print(f"[verify] {mark} (exit {code})")
            elif output.startswith(("ERROR", "DENIED")):
                print(f"[blocked] {output[:70]}")
    print()
    print(f"Task completed in {result.turns} steps.")


def main() -> int:
    root = make_workspace()
    agent = build_agent(root)
    result = agent.run("Find the bug in this project and fix it.")

    print("=" * 62)
    print("GOLDEN DEMO — coding agent repairs a buggy calculator")
    print("(scripted model, zero network, zero API keys)")
    print("=" * 62)
    print_trace(agent, result)
    print("-" * 62)
    print("final calc.py:")
    print((root / "calc.py").read_text(encoding="utf-8"))
    ok = "raise ValueError" in (root / "calc.py").read_text(encoding="utf-8")
    return 0 if ok and result.stop_reason == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
