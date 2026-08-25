"""Step 3 — The full round trip: model asks, host executes, model continues.

Run: python chapters/01-tool-calling/step_03_model_roundtrip.py

This is the exact conversation shape every agent framework produces. We do it
by hand once so the machinery in Chapter 02 holds no magic.
"""

from __future__ import annotations

import json

from byoa.llm import FakeLLM, Message
from byoa.tools import ToolRegistry, Workspace, file_tools


def main() -> None:
    import tempfile
    from pathlib import Path

    root = Path(tempfile.mkdtemp())
    (root / "secret.txt").write_text("The treasure is buried under the oak tree.\n")

    registry = ToolRegistry()
    registry.register_all(file_tools(Workspace(root)))

    # The "model" is scripted, but its outputs are exactly what a real LLM's
    # tool_calls look like on the wire.
    llm = FakeLLM(
        [
            [("read_file", {"path": "secret.txt"})],
            "The treasure is buried under the oak tree.",
        ]
    )

    tools_wire_format = registry.schemas()
    print(f"sending {len(tools_wire_format)} tool schemas to the model\n")

    messages: list[Message] = [
        Message(role="system", content="Use tools to answer. Be brief."),
        Message(role="user", content="Where is the treasure?"),
    ]

    response = llm.complete(messages, tools=tools_wire_format)
    messages.append(response.message)
    call = response.message.tool_calls[0]
    print(f"model> tool_call: {call.name}({json.dumps(call.arguments)}) id={call.id}")

    observation = registry.execute(call.name, call.arguments)
    print(f"host> observation: {observation!r}")

    messages.append(Message(role="tool", content=observation, tool_call_id=call.id))
    final = llm.complete(messages, tools=tools_wire_format)
    print(f"model> {final.message.text()}")


if __name__ == "__main__":
    main()
