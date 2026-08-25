"""Step 3 — A minimal chat loop: history lives in *your* process.

Run:
    python chapters/00-first-llm/step_03_mini_chat.py            # scripted demo
    python chapters/00-first-llm/step_03_mini_chat.py --live     # real chat

Watch the printed request size grow: every turn resends the whole
conversation because the model remembers nothing between calls.
"""

from __future__ import annotations

import argparse

from byoa.context import estimate_tokens
from byoa.llm import LLM, FakeLLM, Message


def chat(llm: LLM, turns: list[str], system_prompt: str) -> None:
    history: list[Message] = [Message(role="system", content=system_prompt)]
    for user_text in turns:
        history.append(Message(role="user", content=user_text))
        print(f"\nuser> {user_text}")
        response = llm.complete(history)
        assistant_text = response.message.text()
        history.append(Message(role="assistant", content=assistant_text))
        total = sum(estimate_tokens(m.content or "") for m in history)
        print(f"model> {assistant_text}")
        print(f"       (history now ~{total} estimated tokens across {len(history)} messages)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()

    if args.live:
        from byoa.llm import OpenAICompatLLM

        llm: LLM = OpenAICompatLLM()
        turns = ["My name is Ada.", "What's my name?", "Write a haiku about memory."]
    else:
        llm = FakeLLM(
            [
                "Nice to meet you, Ada.",
                "You said your name is Ada.",
                "Stateless machines, remembering all;\nevery turn I read it again.",
            ]
        )
        turns = [
            "My name is Ada.",
            "What's my name?",
            "Write a haiku about memory.",
        ]

    chat(llm, turns, system_prompt="You are a friendly teacher.")


if __name__ == "__main__":
    main()
