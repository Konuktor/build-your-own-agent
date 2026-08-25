from __future__ import annotations

from byoa.context import (
    ContextManager,
    estimate_tokens,
    make_llm_summarizer,
    truncate_middle,
)
from byoa.llm import FakeLLM, Message, scripted_tool_message


def msg(role: str, text: str) -> Message:
    return Message(role=role, content=text)  # type: ignore[arg-type]


def test_estimate_tokens_is_deterministic() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 401) == 101


def test_truncate_middle_keeps_head_and_tail() -> None:
    text = "HEAD" + "x" * 1000 + "TAIL"
    out = truncate_middle(text, 60)
    assert out.startswith("HEAD")
    assert out.endswith("TAIL")
    assert "truncated" in out


def test_fit_noop_under_budget() -> None:
    messages = [msg("system", "sys"), msg("user", "hello")]
    fitted, stats = ContextManager(max_context_tokens=10_000).fit(messages)
    assert fitted == messages
    assert stats.dropped_messages == 0 and not stats.summarized


def test_tool_results_truncated_first() -> None:
    big_output = "y" * 20_000
    messages = [
        msg("system", "sys"),
        msg("user", "task"),
        scripted_tool_message(("t", {}), content=None),
        msg("tool", big_output),
    ]
    cm = ContextManager(max_context_tokens=100_000, tool_output_char_limit=500)
    fitted, stats = cm.fit(messages)
    assert stats.truncated_tool_results >= 1
    tool_out = next(m for m in fitted if m.role == "tool").content or ""
    assert len(tool_out) < 700


def test_eviction_drops_oldest_keeps_recent() -> None:
    filler = "z" * 400  # ~100 tokens
    messages = [msg("system", "sys")] + [msg("user", filler) for _ in range(30)]
    cm = ContextManager(max_context_tokens=1200, keep_recent=4, reserve_for_response=0)
    fitted, stats = cm.fit(messages)

    assert fitted[0].role == "system"
    assert stats.dropped_messages > 0
    assert len(fitted) - 1 <= 10
    assert stats.estimated_input_tokens <= cm.budget()
    assert all(m.role != "system" or i == 0 for i, m in enumerate(fitted))


def test_summarizer_replaces_old_span_once() -> None:
    calls: list[list[Message]] = []

    def summarizer(messages: list[Message]) -> str:
        calls.append(list(messages))
        return f"summary of {len(messages)} messages"

    filler = "q" * 400
    messages = (
        [msg("system", "sys")]
        + [msg("assistant", filler) for _ in range(20)]
        + [msg("user", "latest question")]
    )
    cm = ContextManager(
        max_context_tokens=900, keep_recent=3, reserve_for_response=0, summarizer=summarizer
    )
    fitted, stats = cm.fit(messages)

    assert stats.summarized is True
    assert any("[context summary]" in (m.content or "") for m in fitted)
    assert fitted[-1].text() == "latest question"


def test_make_llm_summarizer_uses_llm() -> None:
    llm = FakeLLM(["THE SUMMARY"])
    summarizer = make_llm_summarizer(llm)
    result = summarizer([msg("user", "a"), msg("assistant", "b")])
    assert result == "THE SUMMARY"
    prompt = llm.requests[0].messages[0].content or ""
    assert "Summarize" in prompt
