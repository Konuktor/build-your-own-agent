#!/usr/bin/env python3
"""Compare two eval result files (produced with --json) for regressions.

Usage:
    python scripts/compare_evals.py baseline.json candidate.json

Exit codes: 0 = no regression, 1 = regression detected, 2 = usage error.
A task regresses when baseline.success is true but candidate.success is false.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_rows(path: Path) -> dict[str, dict[str, object]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(rows, dict):  # allow wrapper payloads
        rows = rows.get("tasks", [])
    return {str(row["task_name"]): row for row in rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()

    try:
        base = load_rows(args.baseline)
        cand = load_rows(args.candidate)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return 2

    regressions: list[str] = []
    improvements: list[str] = []
    new_tasks = sorted(set(cand) - set(base))
    removed_tasks = sorted(set(base) - set(cand))

    for name in sorted(set(base) & set(cand)):
        was_ok = bool(base[name].get("success"))
        now_ok = bool(cand[name].get("success"))
        if was_ok and not now_ok:
            regressions.append(name)
        elif not was_ok and now_ok:
            improvements.append(name)

    print(f"baseline : {args.baseline} ({len(base)} tasks)")
    print(f"candidate: {args.candidate} ({len(cand)} tasks)")
    print()
    if regressions:
        print("REGRESSIONS:")
        for name in regressions:
            detail = str(cand[name].get("detail", ""))[:160]
            print(f"  ✗ {name}: {detail}")
    else:
        print("no regressions")
    if improvements:
        print("improvements:", ", ".join(improvements))
    if new_tasks:
        print("new tasks:", ", ".join(new_tasks))
    if removed_tasks:
        print("removed tasks:", ", ".join(removed_tasks))

    return 1 if regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())
