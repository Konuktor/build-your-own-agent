"""Step 3 — Fitting a conversation into a budget, deterministically.

Run: python chapters/03-context-engineering/step_03_fit_budget.py

ContextManager.fit() never mutates your history; it returns a *view* plus
stats about what it did. Run this twice — identical output every time.
"""

from __future__ import annotations

from byoa.context import ContextManager
from byoa.llm import Message, scripted_tool_message


def build_history(turns: int) -> list[Message]:
    messages: list[Message] = [Message(role="system", content="You are an agent.")]
    for i in range(turns):
        messages.append(scripted_tool_message(("read_file", {"path": f"f{i}.txt"})))
        messages.append(Message(role="tool", content=f"contents of file {i}: " + "x" * 300))
        messages.append(Message(role="assistant", content=f"Read file {i}."))
    messages.append(Message(role="user", content="Summarize everything you read."))
    return messages


def main() -> None:
    history = build_history(turns=12)

    small_cm = ContextManager(max_context_tokens=1200, keep_recent=4, reserve_for_response=200)
    fitted, stats = small_cm.fit(history)

    def total(msgs: list[Message]) -> int:
        from byoa.context import estimate_message_tokens

        return sum(estimate_message_tokens(m) for m in msgs)

    print(f"history: {len(history)} messages, ~{total(history)} tokens")
    print(f"budget : {small_cm.budget()} tokens")
    print(f"fitted : {len(fitted)} messages, ~{stats.estimated_input_tokens} tokens")
    print(
        f"stats  : dropped={stats.dropped_messages}, "
        f"truncated_tool_results={stats.truncated_tool_results}, summarized={stats.summarized}"
    )

    print("\nfitted message roles:")
    print("  " + " -> ".join(m.role for m in fitted))

    # Generous budget: nothing should change.
    big_cm = ContextManager(max_context_tokens=100_000)
    same, no_stats = big_cm.fit(history)
    print(f"\nwith a huge budget: {len(same)} messages kept, dropped={no_stats.dropped_messages}")


if __name__ == "__main__":
    main()
