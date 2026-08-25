"""Step 1 — Workspace tools: containment is the feature.

Run: python chapters/04-coding-agent/step_01_workspace_tools.py

Every path the model provides goes through Workspace.resolve(): absolute
escapes, `..` traversal, and symlink escapes are all refused before any I/O.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.tools import ToolRegistry, Workspace, file_tools


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "src").mkdir()
        (root / "src" / "app.py").write_text("print('hello')\n")
        (root / ".env").write_text("API_KEY=super-secret\n")

        registry = ToolRegistry()
        registry.register_all(file_tools(Workspace(root)))

        print("allowed:")
        print(" ", registry.execute("list_files", {}).replace("\n", " | "))
        print(" ", registry.execute("read_file", {"path": "src/app.py"}).strip())

        print("\nrefused (each returns an ERROR observation, not a crash):")
        for name, args in [
            ("read_file", {"path": "../../etc/passwd"}),
            ("read_file", {"path": "/etc/passwd"}),
            ("read_file", {"path": ".env"}),  # protected by default
            ("write_file", {"path": "../outside.txt", "content": "nope"}),
        ]:
            print(f"  {name}({args})")
            print("   ->", registry.execute(name, args).splitlines()[0])


if __name__ == "__main__":
    main()
