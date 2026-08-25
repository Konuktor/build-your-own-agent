"""Step 1 — Messages and configuration.

Run: python chapters/00-first-llm/step_01_messages_and_config.py

The wire format of every OpenAI-compatible chat API is a list of role-tagged
messages. Here we build one by hand and print the exact JSON body our client
sends.
"""

from __future__ import annotations

import json

from byoa.config import load_settings
from byoa.llm import Message, serialize_messages


def main() -> None:
    messages = [
        Message(role="system", content="You are a terse coding assistant."),
        Message(role="user", content="Explain what an LLM API call is."),
        Message(role="assistant", content="It's HTTP POST with a list of messages."),
        Message(role="user", content="Now summarize that in five words."),
    ]

    print("=== Request body (what gets sent to the provider) ===")
    print(json.dumps(serialize_messages(messages), indent=2))

    print("\n=== Environment configuration ===")
    try:
        settings = load_settings()
        print(f"base_url = {settings.base_url}")
        print(f"model    = {settings.model}")
        print(f"api_key  = {'set (hidden)' if settings.api_key != 'unset' else 'unset'}")
    except Exception as exc:  # ConfigurationError with friendly guidance
        print(f"no live configuration: {exc}")
        print("That's fine — every step in this course also runs on FakeLLM.")


if __name__ == "__main__":
    main()
