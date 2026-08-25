"""Step 2 — Verification gates are ordinary code with boolean verdicts.

Run:
    python chapters/05-planning-verification/step_02_verifiers.py --demo
    python chapters/05-planning-verification/step_02_verifiers.py --workspace PATH

Three gate types:
  CommandVerifier  — a command must exit 0 (the "tests must pass" gate)
  DiffVerifier     — the workspace must actually change
  SelfCheckVerifier— an LLM answers a yes/no question; the final
                     "VERDICT: PASS" line is parsed mechanically
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from byoa.agent.planning import CommandVerifier, DiffVerifier, SelfCheckVerifier
from byoa.llm import FakeLLM
from byoa.tools import ShellPolicy


def demo(root: Path) -> None:
    (root / "app.py").write_text("value = 1\n")

    before = DiffVerifier.take(root)
    print("diff gate before edit:", before.verify())

    python = sys.executable
    failing_cmd = f'"{python}" -c "raise SystemExit(1)"'
    cmd = CommandVerifier(failing_cmd, ShellPolicy(allowed_patterns=("*",)), cwd=root)
    print("command gate (deliberate failure):", cmd.verify().passed)

    llm = FakeLLM(["The evidence mentions value = 1.\nVERDICT: PASS"])
    check = SelfCheckVerifier(llm, "Does evidence mention value = 1?", evidence="value = 1")
    result = check.verify()
    print("self-check gate:", result.passed)

    (root / "app.py").write_text("value = 2\n")
    print("diff gate after edit:", before.verify())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=None)
    args = parser.parse_args()
    if args.workspace:
        demo(args.workspace)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            demo(Path(tmp))


if __name__ == "__main__":
    main()
