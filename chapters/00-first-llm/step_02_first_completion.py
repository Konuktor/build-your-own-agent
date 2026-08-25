"""Step 2 — Your first completion, offline and live.

Run:
    python chapters/00-first-llm/step_02_first_completion.py          # offline
    python chapters/00-first-llm/step_02_first_completion.py --live   # real API

The same three lines of business logic work with either provider — that is
the point of the LLM abstraction.
"""

from __future__ import annotations

import argparse

from byoa.llm import LLM, FakeLLM, Message


def ask(llm: LLM, question: str) -> str:
    response = llm.complete([Message(role="user", content=question)])
    usage = ""
    if response.usage:
        usage = f" (usage: {response.usage.input_tokens}+{response.usage.output_tokens} tok)"
    return response.message.text() + usage


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="use a real provider")
    args = parser.parse_args()

    if args.live:
        from byoa.llm import OpenAICompatLLM

        llm: LLM = OpenAICompatLLM()
    else:
        llm = FakeLLM(["Tokens in, tokens out. That's all an LLM call is."])

    print(ask(llm, "What is an LLM API call, in one sentence?"))


if __name__ == "__main__":
    main()
