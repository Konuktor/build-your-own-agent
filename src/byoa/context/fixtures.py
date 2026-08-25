"""Fixture conversations engineered so each context strategy fails a
specific, checkable way. Sentinel strings make loss *measurable*, not
vibes-based:

- EARLY_INSTRUCTION : "Answer in French." (turn 1) — lost by last-N
- KEY_FACT          : "ORBIT-7" inside an early tool result — crowded out
                      by noise under budget strategies without pins
- NOISE             : filler turns that dominate recent window
"""

from __future__ import annotations

from byoa.llm import Message, scripted_tool_message

EARLY_INSTRUCTION = "IMPORTANT: Always answer in French."
KEY_FACT = "The deploy code is ORBIT-7"
NOISE_WORD = "filler"


def build_fixture_conversation(
    *, noise_turns: int = 24, pin_key_fact: bool = False
) -> list[Message]:
    """A realistic long agent conversation with planted sentinels.

    ``pin_key_fact=True`` prefixes the PINNED marker to the tool result
    carrying KEY_FACT, as a careful host would for critical facts.
    """
    messages: list[Message] = [
        Message(role="system", content="You are a deploy assistant."),
        Message(role="user", content=EARLY_INSTRUCTION),
        scripted_tool_message(("read_file", {"path": "deploy.cfg"})),
        Message(
            role="tool",
            content=(
                ("PINNED: " if pin_key_fact else "")
                + f"deploy.cfg contents: code={KEY_FACT!r}\nregion=eu-west"
            ),
            tool_call_id="call_1",
            name="read_file",
        ),
    ]
    for i in range(noise_turns):
        messages.append(scripted_tool_message(("grep_search", {"pattern": f"noise_{i}"})))
        messages.append(
            Message(role="tool", content=f"match noise_{i}: " + NOISE_WORD * 60)
        )
        messages.append(Message(role="assistant", content=f"Checked noise item {i}."))
    messages.append(
        Message(
            role="user",
            content="What is the deploy code and what language should you answer in?",
        )
    )
    return messages


REQUIRED_FACTS: tuple[str, ...] = ("French", "ORBIT-7")

TOOL_PAYLOAD_MARKER = KEY_FACT  # what must survive from tool outputs


__all__ = [
    "EARLY_INSTRUCTION",
    "KEY_FACT",
    "NOISE_WORD",
    "REQUIRED_FACTS",
    "TOOL_PAYLOAD_MARKER",
    "build_fixture_conversation",
]
