from __future__ import annotations

import pytest

from byoa.llm import FakeLLM, Message, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool


def test_fake_llm_replays_script() -> None:
    llm = FakeLLM(["hello", ("calc", {"a": 1})])
    first = llm.complete([Message(role="user", content="hi")])
    assert first.message.text() == "hello"

    second = llm.complete([Message(role="user", content="do it")])
    assert second.message.tool_calls[0].name == "calc"
    assert second.message.tool_calls[0].arguments == {"a": 1}


def test_fake_llm_records_requests_and_exhausts() -> None:
    llm = FakeLLM(["only one"])
    tools = ToolRegistry()
    tools.register(make_tool("t", "", {"type": "object"}, lambda a: "ok"))
    llm.complete([Message(role="user", content="x")], tools=tools.schemas())

    assert len(llm.requests) == 1
    assert llm.requests[0].tools[0]["function"]["name"] == "t"
    with pytest.raises(RuntimeError, match="script exhausted"):
        llm.complete([Message(role="user", content="y")])


def test_fake_llm_stream_yields_words() -> None:
    llm = FakeLLM(["one two three"])
    chunks = list(llm.stream([Message(role="user", content="s")]))
    assert "".join(chunks).split() == ["one", "two", "three"]


def test_scripted_tool_message_has_stable_ids() -> None:
    msg = scripted_tool_message(("read_file", {"path": "a.txt"}), ("list_files", {}))
    assert [c.id for c in msg.tool_calls] == ["call_1", "call_2"]
    assert all(c.id for c in msg.tool_calls)


def test_message_roles_helpers() -> None:
    msg = Message(role="tool", tool_call_id="c1")
    assert msg.text() == ""
    from byoa.llm import assistant, system, user

    assert system("s").role == "system"
    assert user("u").role == "user"
    assert assistant("a").role == "assistant"
