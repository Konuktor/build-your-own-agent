"""byoa-trace: render or inspect a trace JSON produced by byoa.trace.Tracer.

    byoa-trace show trace.json            # pretty span tree + summary
    byoa-trace summary trace.json         # counts only
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _load(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "spans" not in data:
        raise SystemExit(f"{path}: not a byoa trace export")
    return data


def render_tree(spans: list[dict[str, object]]) -> str:
    lines: list[str] = []

    def walk(parent: str | None, depth: int) -> None:
        for span in spans:
            if span.get("parent_id") != parent:
                continue
            indent = "  " * depth
            status = str(span.get("status", "ok"))
            marker = "" if status == "ok" else f" [{status}]"
            duration = span.get("duration_ms")
            duration_text = f"{duration:.1f}ms" if isinstance(duration, (int, float)) else "?"
            lines.append(
                f"{indent}{span.get('name')} ({span.get('kind')}) "
                f"{duration_text}{marker}"
            )
            walk(str(span["span_id"]), depth + 1)

    walk(None, 0)
    return "\n".join(lines)


def summarize(spans: list[dict[str, object]]) -> str:
    total = len(spans)
    errors = sum(1 for s in spans if s.get("status") == "error")
    by_kind: dict[str, int] = {}
    for span in spans:
        kind = str(span.get("kind"))
        by_kind[kind] = by_kind.get(kind, 0) + 1
    breakdown = ", ".join(f"{k}={v}" for k, v in sorted(by_kind.items()))
    return f"spans={total} errors={errors} | {breakdown}"


def main() -> None:
    parser = argparse.ArgumentParser(prog="byoa-trace", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("show", "summary"):
        command = sub.add_parser(name)
        command.add_argument("trace", type=Path)

    args = parser.parse_args()
    data = _load(args.trace)
    spans: list[dict[str, object]] = data["spans"]  # type: ignore[assignment]
    if args.command == "show":
        print(render_tree(spans))
        print()
    print(summarize(spans))
    sys.exit(0)


if __name__ == "__main__":
    main()
