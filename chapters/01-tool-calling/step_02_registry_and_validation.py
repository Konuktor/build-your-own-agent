"""Step 2 — The registry: validated dispatch and error-as-observation.

Run: python chapters/01-tool-calling/step_02_registry_and_validation.py

The registry is the security boundary of an agent: nothing runs unless it is
registered, arguments validate against the declared schema, and every failure
is converted into a string the model can read and recover from.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.tools import ToolRegistry, Workspace, file_tools


def build_registry(root: Path) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register_all(file_tools(Workspace(root)))
    return registry


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "notes.txt").write_text("the launch code is ORBIT-7\n")
        registry = build_registry(root)

        print("registered tools:", registry.names())

        demos = [
            ("list_files", {}),
            ("read_file", {"path": "notes.txt"}),
            ("read_file", {"path": "../etc/passwd"}),      # path containment!
            ("read_file", {}),                             # invalid arguments
            ("delete_everything", {}),                     # unknown tool
            ("write_file", {"path": "out.md", "content": "# written by a tool\n"}),
        ]
        for name, args in demos:
            print(f"\n> execute({name!r}, {args})")
            print(registry.execute(name, args))


if __name__ == "__main__":
    main()
