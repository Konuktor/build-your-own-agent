"""Chapter 03 final — before/after report of context fitting.

Run: python chapters/03-context-engineering/final.py

A realistic agent transcript goes in; a measurable, deterministic compacted
view comes out.
"""

from __future__ import annotations

from byoa.context import ContextManager, estimate_message_tokens
from byoa.llm import Message, scripted_tool_message


def build_transcript() -> list[Message]:
    messages: list[Message] = [
        Message(role="system", content="You are a coding agent. Follow the checklist."),
    ]
    messages.append(Message(role="user", content="Fix the failing tests in src/."))
    for i in range(8):
        header = "$ grep -r TODO src/\n"
        lines = "\n".join(f"src/m{i}.py:{j}: ..." for j in range(120))
        big_output = header + lines
        messages.append(scripted_tool_message(("grep_search", {"pattern": "TODO"})))
        messages.append(Message(role="tool", content=f"{big_output} FINAL LINE: done scan {i}"))
        messages.append(Message(role="assistant", content=f"Scan {i} complete; moving on."))
    messages.append(Message(role="user", content="Now summarize what you found and fix file m7."))
    return messages


def total(msgs: list[Message]) -> int:
    return sum(estimate_message_tokens(m) for m in msgs)


def main() -> None:
    transcript = build_transcript()

    def report(max_tokens: int) -> None:
        cm = ContextManager(
            max_context_tokens=max_tokens,
            reserve_for_response=500,
            keep_recent=6,
            tool_output_char_limit=1500,
        )
        fitted, stats = cm.fit(transcript)
        print(f"\n=== budget {cm.budget()} tokens ===")
        print(f"{'':16}{'before':>10}{'after':>10}")
        print(f"{'messages':>16}{len(transcript):>10}{len(fitted):>10}")
        print(f"{'est. tokens':>16}{total(transcript):>10}{stats.estimated_input_tokens:>10}")
        print(f"truncated tool results : {stats.truncated_tool_results}")
        print(f"dropped messages       : {stats.dropped_messages}")
        print(f"summarized             : {stats.summarized}")
        print("role sequence:")
        print("  " + " -> ".join(m.role for m in fitted))
        print(
            "system first:",
            fitted[0].content == transcript[0].content,
            "| final task present:",
            fitted[-1].text().startswith("Now summarize"),
        )

    # Tight budget: tool-output truncation alone gets us under.
    report(max_tokens=4000)
    # Very tight budget: eviction of the oldest span is required as well.
    report(max_tokens=1400)


if __name__ == "__main__":
    main()
