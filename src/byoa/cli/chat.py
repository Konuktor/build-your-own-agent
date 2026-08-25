"""The interactive chat CLI (Chapter 00 final).

Usage:
    byoa-chat                 # chat with a real OpenAI-compatible provider
    byoa-chat --scripted      # offline demo with a scripted FakeLLM
"""

from __future__ import annotations

import argparse
import sys

from byoa.context import estimate_tokens
from byoa.llm import LLM, FakeLLM, Message


def _scripted_llm() -> LLM:
    return FakeLLM(
        [
            "Greetings! I'm a scripted stand-in for a real model.",
            "A tool call is when a model asks your code to run a function.",
            "Roses are red, contexts are full,\nsend me the history, that is the rule.",
        ]
    )


def _live_llm() -> LLM:
    from byoa.llm import OpenAICompatLLM

    try:
        return OpenAICompatLLM()
    except Exception as exc:
        hint = "Run 'byoa-chat --scripted' for an offline demo."
        sys.exit(f"Cannot start live provider: {exc}\n{hint}")


def repl(llm: LLM) -> None:
    system_prompt = "You are Build-Your-Own-Agent's demo assistant. Be concise."
    history: list[Message] = [Message(role="system", content=system_prompt)]
    print("Chat ready. Type 'exit' to quit, '/tokens' for context size.")
    while True:
        try:
            user_text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_text:
            continue
        if user_text == "exit":
            break
        if user_text == "/tokens":
            total = sum(estimate_tokens(m.content or "") for m in history)
            print(f"history: {len(history)} messages, ~{total} estimated tokens")
            continue

        history.append(Message(role="user", content=user_text))
        response = llm.complete(history)
        reply = response.message.text()
        history.append(Message(role="assistant", content=reply))
        print(f"model> {reply}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Minimal LLM chat from first principles")
    parser.add_argument("--scripted", action="store_true", help="offline scripted model (no key)")
    args = parser.parse_args()

    llm = _scripted_llm() if args.scripted else _live_llm()
    repl(llm)


if __name__ == "__main__":
    main()
