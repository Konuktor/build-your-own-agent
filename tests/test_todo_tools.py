from __future__ import annotations

import pytest

from byoa.tools import TodoStore, todo_tools


def test_todo_store_replace_and_render() -> None:
    store = TodoStore()
    store.replace_all(
        [
            {"description": "write code", "status": "done"},
            {"description": "run tests", "status": "in_progress"},
            {"description": "review diff"},
        ]
    )
    rendered = store.render()
    assert "[x] write code" in rendered
    assert "[~] run tests" in rendered
    assert "[ ] review diff" in rendered


def test_todo_store_rejects_bad_status() -> None:
    store = TodoStore()
    with pytest.raises(ValueError, match="invalid status"):
        store.replace_all([{"description": "x", "status": "finished"}])


def test_todo_tools_registry_roundtrip() -> None:
    from byoa.tools import ToolRegistry

    store = TodoStore()
    registry = ToolRegistry()
    registry.register_all(todo_tools(store))

    out = registry.execute(
        "todo_write",
        {"items": [{"description": "step one", "status": "in_progress"}]},
    )
    assert "task list updated" in out and "[~] step one" in out
    assert registry.execute("todo_read", {}) == "[~] step one"


def test_empty_store_renders_placeholder() -> None:
    assert TodoStore().render() == "(no tasks)"
