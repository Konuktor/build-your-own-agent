#!/usr/bin/env python3
"""Run the deterministic agent evals and print a report.

Usage: python scripts/run_evals.py [--json]

Offline by design: every task runs on FakeLLM against temporary workspaces.
Exit code is 0 only when all tasks pass, so CI can gate on it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.evals import all_tasks, run_suite  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args()

    report = run_suite(all_tasks())
    if args.json:
        payload = {
            "success_rate": report.success_rate,
            "tasks": [
                {
                    "name": row.task_name,
                    "success": row.success,
                    "turns": row.turns,
                    "tool_errors": row.tool_errors,
                    "stop_reason": row.stop_reason,
                }
                for row in report.rows
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(report.render())

    return 0 if report.success_rate == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
