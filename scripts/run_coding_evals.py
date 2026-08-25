#!/usr/bin/env python3
"""Run deterministic coding-agent evals on fixture repositories.

Usage: python scripts/run_coding_evals.py [--json]
Exit 0 only when every task succeeds.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.evals.coding_tasks import run_coding_suite  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = run_coding_suite()
    if args.json:
        print(json.dumps([vars(row) for row in report.rows], indent=2))
    else:
        print(report.render())
    return 0 if report.success_rate == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
