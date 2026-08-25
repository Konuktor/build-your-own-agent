"""Step 4 — Structured results and parallel tool execution.

Run: python chapters/01-tool-calling/step_04_parallel_and_results.py

Two upgrades over the naive string-only registry:

1. ToolResult classifies every outcome (ok / validation_error /
   unknown_tool / permission_denied / timeout / tool_error / host_error)
   so hosts can reason without parsing strings.
2. Models may batch several independent calls in one turn. execute_many()
   runs them concurrently while preserving input order — the host decides
   what is safe to parallelize, never the model.
"""

from __future__ import annotations

import threading

from byoa.tools import ToolRegistry, make_tool


def build_registry() -> tuple[ToolRegistry, threading.Barrier]:
    registry = ToolRegistry(max_parallel_workers=3)
    # Barrier proves real overlap: all three handlers must be inside their
    # function at once, or wait() times out and the demo fails.
    barrier = threading.Barrier(3, timeout=5)

    def fetch(name: str) -> None:
        def handler(args: dict[str, object]) -> str:
            barrier.wait()
            return f"{name} data for {args['query']}"

        registry.register(
            make_tool(
                name,
                f"fetch from {name}",
                {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
                handler,
            )
        )

    fetch("weather")
    fetch("calendar")
    fetch("news")
    return registry, barrier


def demonstrate_structured_results() -> None:
    print("=== one call, classified outcome ===")
    registry = ToolRegistry()
    schema = {
        "type": "object",
        "properties": {"n": {"type": "integer", "minimum": 0}},
        "required": ["n"],
    }
    registry.register(make_tool("half", "divide by two", schema, lambda a: str(a["n"])))  # type: ignore[index]

    for label, args in [("valid", {"n": 10}), ("invalid", {"n": -4}), ("ghost", {})]:
        result = registry.execute_result(label if label == "ghost" else "half", args)
        print(f"  {label:<8} kind={result.kind:<17} output={result.output[:60]!r}")


def demonstrate_parallel_batch() -> None:
    registry, _barrier = build_registry()
    calls = [
        ("weather", {"query": "Tallinn"}),
        ("calendar", {"query": "today"}),
        ("news", {"query": "agents"}),
    ]
    results = registry.execute_many(calls)
    print("\n=== three independent calls, one turn, concurrent ===")
    for (name, args), result in zip(calls, results, strict=True):
        print(f"  [{result.kind}] {name}({args}) -> {result.output}")


def main() -> None:
    demonstrate_structured_results()
    demonstrate_parallel_batch()


if __name__ == "__main__":
    main()
