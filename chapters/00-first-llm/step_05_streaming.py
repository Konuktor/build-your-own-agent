"""Step 5 — Streaming: watch tokens arrive as typed events.

Run:
    python chapters/00-first-llm/step_05_streaming.py          # scripted model
    python chapters/00-first-llm/step_05_streaming.py --live   # real provider

stream_events() yields typed StreamEvents (text_delta / tool_call_delta /
finish). Tool-call arguments may arrive in FRAGMENTS across events — hosts
must concatenate per tool_call_index before parsing JSON.
"""

from __future__ import annotations

import argparse

from byoa.llm import FakeLLM, Message, ScriptedStream, StreamEvent


def render(events: list[StreamEvent]) -> None:
    text_parts: list[str] = []
    argument_buffers: dict[int, str] = {}
    for event in events:
        if event.type == "text_delta":
            text_parts.append(event.text or "")
            print(f"  text_delta  {event.text!r}")
        elif event.type == "tool_call_delta":
            index = event.tool_call_index or 0
            buffer = argument_buffers.get(index, "")
            argument_buffers[index] = buffer + (event.arguments_delta or "")
            print(f"  tool_delta  [{index}] += {event.arguments_delta!r}")
        elif event.type == "finish":
            print(f"  finish      reason={event.finish_reason}")
            for index, buffered in sorted(argument_buffers.items()):
                print(f"  -> assembled arguments[{index}]: {buffered}")
    print(f"  full text: {''.join(text_parts)!r}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()

    if args.live:
        from byoa.config import load_settings
        from byoa.llm import OpenAICompatLLM

        llm = OpenAICompatLLM(load_settings())
        messages = [Message(role="user", content="Count from 1 to 5 slowly.")]
        print("=== live stream ===")
        for chunk in llm.stream(messages):
            print(chunk, end="", flush=True)
        print()
        return

    llm = FakeLLM(
        [
            ScriptedStream(chunks=("Hel", "lo,", " wor", "ld!")),
            ScriptedStream(
                chunks=(),
                finish_reason="tool_calls",
            ),
        ]
    )
    messages = [Message(role="user", content="hi")]

    print("=== scripted text stream ===")
    render(list(llm.stream_events(messages)))

    # A provider can also finish with tool calls; here we show the shape the
    # wire protocol would produce (fragments assembled by the consumer).
    print("\n=== what fragmented tool arguments look like on providers ===")
    simulated: list[StreamEvent] = [
        StreamEvent(type="tool_call_delta", tool_call_index=0, arguments_delta='{"a"'),
        StreamEvent(type="tool_call_delta", tool_call_index=0, arguments_delta=": 1}"),
        StreamEvent(type="finish", finish_reason="tool_calls"),
    ]
    render(simulated)


if __name__ == "__main__":
    main()
