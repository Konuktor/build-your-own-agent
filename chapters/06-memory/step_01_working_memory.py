"""Step 1 — Working memory: the session scratchpad.

Run: python chapters/06-memory/step_01_working_memory.py
"""

from __future__ import annotations

from byoa.memory import WorkingMemory


def main() -> None:
    wm = WorkingMemory()
    wm.set("target_file", "src/auth/login.py")
    wm.set("test_command", "pytest tests/test_login.py")
    wm.set("target_file", "src/auth/session.py")  # update, order preserved

    print(wm.render())
    print("\nlookup:", wm.get("test_command"))
    print("missing:", wm.get("deploy_host"))


if __name__ == "__main__":
    main()
