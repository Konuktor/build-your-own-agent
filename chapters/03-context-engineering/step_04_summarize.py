"""Step 4 — Summarization: replacing an evicted span with one message.

Run: python chapters/03-context-engineering/step_04_summarize.py

Instead of silently forgetting old turns, a summarizer compresses them into
a single "[context summary]" message. The summary itself comes from the LLM
(here: FakeLLM, so it's deterministic).
"""

from __future__ import annotations

from byoa.context import ContextManager, make_llm_summarizer
from byoa.llm import FakeLLM, Message


def main() -> None:
    llm = FakeLLM(["Earlier the agent read alpha.txt and beta.txt; no errors occurred."])

    history = [Message(role="system", content="You are an agent.")]
    for name in ("alpha", "beta", "gamma"):
        history.append(Message(role="assistant", content=f"Reading {name}.txt now."))
        history.append(Message(role="user", content="continue " + "filler " * 60))
    history.append(Message(role="user", content="What files did you read?"))

    cm = ContextManager(
        max_context_tokens=700,
        keep_recent=2,
        reserve_for_response=100,
        summarizer=make_llm_summarizer(llm),
    )
    fitted, stats = cm.fit(history)

    print(f"dropped={stats.dropped_messages} summarized={stats.summarized}")
    print("\nfitted roles:", " -> ".join(m.role for m in fitted))
    for message in fitted:
        if (message.content or "").startswith("[context summary]"):
            print("\nsummary message inserted:")
            print("  " + message.content.replace("\n", "\n  "))
    print("\nfinal user task preserved:", fitted[-1].text().startswith("What files"))


if __name__ == "__main__":
    main()
