"""Step 1 — Token math: making size measurable.

Run: python chapters/03-context-engineering/step_01_token_math.py

We use a chars/4 estimate on purpose: the lesson is the *budgeting*, and a
deterministic estimate makes tests reproducible. Swap in a real tokenizer in
production — nothing else changes.
"""

from __future__ import annotations

from byoa.context import estimate_message_tokens, estimate_tokens
from byoa.llm import Message, scripted_tool_message


def main() -> None:
    samples = [
        "",
        "four",
        "a" * 400,
        ("word " * 250).strip(),  # ~1250 chars
    ]
    print("text -> estimated tokens")
    for text in samples:
        print(f"  {len(text):>5} chars -> {estimate_tokens(text)}")

    print("\nper-message accounting:")
    plain = Message(role="user", content="hello world")
    with_calls = scripted_tool_message(("read_file", {"path": "src/app.py"}))
    print(f"  plain user msg   = {estimate_message_tokens(plain)}")
    print(f"  tool_call msg    = {estimate_message_tokens(with_calls)}")


if __name__ == "__main__":
    main()
