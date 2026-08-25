"""Step 4 — Repository introspection: see the code before changing it.

Run: python chapters/04-coding-agent/step_04_repo_introspection.py

Three read-only tools give the agent situational awareness without a
heavyweight indexer:

- repo_summary    file counts, sizes, shallow tree
- symbol_search   def/class definitions by regex (py/js/ts/go/rs)
- vcs_snapshot    git status --porcelain + diff --stat (soft-fails outside git)
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from byoa.tools.fs import (
    Workspace,
    repo_summary_tool,
    symbol_search_tool,
    vcs_snapshot_tool,
)


def make_workspace(with_git: bool) -> tuple[Workspace, dict[str, object]]:
    root = Path(tempfile.mkdtemp(prefix="byoa-ch04-introspect-"))
    (root / "src").mkdir()
    (root / "src" / "auth.py").write_text(
        "def login(user):\n    return user\n\nclass Session:\n    pass\n"
    )
    if with_git:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    ws = Workspace(root)
    tools: dict[str, object] = {
        "repo_summary": repo_summary_tool(ws),
        "symbol_search": symbol_search_tool(ws),
        "vcs_snapshot": vcs_snapshot_tool(ws),
    }
    return ws, tools


def main() -> None:
    _ws, tools = make_workspace(with_git=True)

    print("=== repo_summary ===")
    print(tools["repo_summary"].func({}))  # type: ignore[attr-defined]

    print("\n=== symbol_search('sess') ===")
    print(tools["symbol_search"].func({"query": "sess"}))  # type: ignore[attr-defined]

    print("\n=== vcs_snapshot after an edit ===")
    (_ws2, tools2) = make_workspace(with_git=True)
    # simulate a working-tree change for the demo
    auth = next(_ws2.root.glob("src/auth.py"))
    auth.write_text(auth.read_text() + "\n# edited\n")
    print(tools2["vcs_snapshot"].func({}))  # type: ignore[attr-defined]

    _ws3, tools3 = make_workspace(with_git=False)
    print("\n=== vcs_snapshot outside a git repo (honest soft failure) ===")
    print(tools3["vcs_snapshot"].func({}))  # type: ignore[attr-defined]


if __name__ == "__main__":
    main()
