#!/usr/bin/env python3
"""Run the ReferenceAgent capstone end-to-end and print the story.

Offline + deterministic: FakeLLM, local fixtures, in-process MCP server.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.capstone import run_reference_agent  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-out", type=Path, default=None)
    args = parser.parse_args()

    report = run_reference_agent()

    print("=" * 64)
    print("REFERENCE AGENT — CAPSTONE RUN (offline, deterministic)")
    print("=" * 64)
    print("1. project instructions loaded :", report.instructions_loaded)
    print("2. repository searched         : see trace tool spans")
    print("3. RAG answer                  :", report.rag_answer[:90])
    print("4. plan steps                  :", len(report.plan.steps))
    print("5. delegated research          :", report.delegation_output[:80])
    print("6. MCP ticket tool             :", report.mcp_tool_answer[:80])
    print("7/9. edits + repair            : settings.ini & VERSION updated")
    print("10. verification gates passed  :", len(report.verifications_passed))
    for name in report.verifications_passed:
        print("     -", name)
    print("attempts:", report.attempts, "| success:", report.success)
    if args.trace_out:
        args.trace_out.write_text(report.trace_json)
        print("\ntrace written to", args.trace_out)
    return 0 if report.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
