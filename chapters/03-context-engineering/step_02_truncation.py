"""Step 2 — Truncating oversized tool outputs (head + tail).

Run: python chapters/03-context-engineering/step_02_truncation.py

Why middle truncation? Stack traces put the error at the END; file listings
put the interesting entries at the START. Keep both, cut the middle.
"""

from __future__ import annotations

from byoa.context import truncate_middle


def fake_tool_output(lines: int = 400) -> str:
    head = ["$ pytest --verbose"]
    head += [f"tests/test_{i:03}.py::test_case PASSED" for i in range(lines - 3)]
    head.append("FAILED tests/test_payment.py::test_charge - AssertionError")
    return "\n".join(head)


def main() -> None:
    output = fake_tool_output()
    print(f"original: {len(output)} chars\n")

    kept = truncate_middle(output, 600)
    print(f"truncated to {len(kept)} chars:\n")
    print(kept)
    print("\n...notice the FAILED line at the end survived — that's the point.")


if __name__ == "__main__":
    main()
