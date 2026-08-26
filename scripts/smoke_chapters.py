#!/usr/bin/env python3
"""Smoke-run every chapter's documented entrypoints.

Executes every chapters/**/*.py offline (stdin closed) and reports a table.
Exits non-zero on any failure so CI and release checks can gate on it.

Usage:
    python scripts/smoke_chapters.py [--json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PER_SCRIPT_TIMEOUT_S = 90


def chapter_scripts() -> list[Path]:
    return sorted((REPO_ROOT / "chapters").glob("*/*.py"))


def run_one(script: Path) -> tuple[bool, float, str]:
    start = time.monotonic()
    try:
        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=REPO_ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=PER_SCRIPT_TIMEOUT_S,
            env={**__import__("os").environ,
                 "PYTHONPATH": str(REPO_ROOT / "src")},
        )
        elapsed = time.monotonic() - start
        ok = completed.returncode == 0
        detail = "" if ok else completed.stderr.strip().splitlines()[-1][:160]
        return ok, elapsed, detail
    except subprocess.TimeoutExpired:
        return False, time.monotonic() - start, f"timeout after {PER_SCRIPT_TIMEOUT_S}s"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    failures = 0
    for script in chapter_scripts():
        rel = script.relative_to(REPO_ROOT).as_posix()
        chapter = rel.split("/")[1]
        ok, seconds, detail = run_one(script)
        rows.append({"script": rel, "chapter": chapter,
                     "pass": ok, "seconds": round(seconds, 2),
                     "detail": detail})
        if not ok:
            failures += 1
            print(f"FAIL {rel}: {detail}", file=sys.stderr)

    by_chapter: dict[str, bool] = {}
    for row in rows:
        key = str(row["chapter"])
        by_chapter[key] = by_chapter.get(key, True) and bool(row["pass"])

    if args.json:
        print(json.dumps({"scripts": rows, "chapters": by_chapter}, indent=2))
    else:
        print(f"{'chapter':<28} {'result':>7}")
        print("-" * 36)
        for chapter in sorted(by_chapter):
            mark = "PASS" if by_chapter[chapter] else "FAIL"
            print(f"{chapter:<28} {mark:>7}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
