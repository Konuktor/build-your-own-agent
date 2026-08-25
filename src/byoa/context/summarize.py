"""LLM-backed conversation summarization for context compaction."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from byoa.llm.types import Message

Summarizer = Callable[[Sequence[Message]], str]


def make_llm_summarizer(llm: Any) -> Summarizer:
    """Turn an LLM into a summarizer function for ContextManager."""

    def summarize(messages: Sequence[Message]) -> str:
        transcript = "\n".join(
            f"{m.role}: {(m.content or '')[:800]}" for m in messages if m.role != "system"
        )
        prompt = (
            "Summarize this agent transcript excerpt in under 150 words. "
            "Preserve: the task, key decisions, file paths, commands run, "
            "and any errors encountered.\n\n" + transcript
        )
        response = llm.complete([Message(role="user", content=prompt)], temperature=0.0)
        return response.message.text()

    return summarize
