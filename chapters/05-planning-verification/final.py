"""Chapter 05 final — VerifiedAgent end-to-end (offline).

Run: python chapters/05-planning-verification/final.py

Watch the report: attempt 1 makes the wrong edit, the command gate FAILS,
the failure detail is fed back, attempt 2 fixes it, gates pass -> SUCCESS.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.agent.planning import VerifiedAgent
from byoa.llm import FakeLLM, scripted_tool_message

EDIT_WRONG = {"path": "app.py", "old_string": "value = 1", "new_string": "value = 999"}
EDIT_FIX = {"path": "app.py", "old_string": "value = 999", "new_string": "value = 2"}


def main() -> None:
    python = sys.executable
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "app.py").write_text("value = 1\n")

        script: list[object] = [
            '["Edit app.py so that value equals 2", "Run the verification command"]',
            # Attempt 1: wrong edit.
            scripted_tool_message(("apply_edit", EDIT_WRONG)),

            "Done! value is now 999.",
            # Attempt 2: repair round after verification failure.
            scripted_tool_message(("apply_edit", EDIT_FIX)),

            "Fixed. value is now 2.",
        ]

        agent = CodingAgent(
            llm=FakeLLM(script),  # type: ignore[arg-type]
            config=CodingAgentConfig(workspace_root=root, allowed_commands=("*",)),
        )
        gate = f'"{python}" -c "import app; assert app.value == 2"'
        verified = VerifiedAgent(agent, command_verifiers=(gate,))

        report = verified.run("Set value to 2 in app.py")
        print("=" * 60)
        print(report.render())
        print("=" * 60)
        print("final file content:", (root / "app.py").read_text().strip())
        print("attempts used:", report.attempts)


if __name__ == "__main__":
    main()
