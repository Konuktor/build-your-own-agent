"""Task-list (todo) tools: making an agent's plan observable.

The list lives in session state, not in the model's head, so humans can read
it at any time and every update is part of the execution trace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import Tool

VALID_STATUSES = ("pending", "in_progress", "done")


@dataclass
class TodoItem:
    description: str
    status: str = "pending"


@dataclass
class TodoStore:
    items: list[TodoItem] = field(default_factory=list)

    def replace_all(self, specs: list[dict[str, Any]]) -> None:
        new_items = []
        for spec in specs:
            status = spec.get("status", "pending")
            if status not in VALID_STATUSES:
                raise ValueError(f"invalid status {status!r}; expected one of {VALID_STATUSES}")
            new_items.append(TodoItem(description=str(spec["description"]), status=status))
        self.items = new_items

    def render(self) -> str:
        if not self.items:
            return "(no tasks)"
        icons = {"pending": "[ ]", "in_progress": "[~]", "done": "[x]"}
        return "\n".join(f"{icons[item.status]} {item.description}" for item in self.items)


def todo_tools(store: TodoStore) -> list[Tool]:
    def write(args: dict[str, Any]) -> str:
        store.replace_all(args["items"])
        return "task list updated:\n" + store.render()

    def read(args: dict[str, Any]) -> str:
        return store.render()

    write_tool = Tool(
        name="todo_write",
        description="Replace the whole task list with `items` (each: description, status).",
        parameters={
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "status": {"type": "string", "enum": list(VALID_STATUSES)},
                        },
                        "required": ["description"],
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        },
        func=write,
    )
    read_tool = Tool(
        name="todo_read",
        description="Show the current task list with statuses.",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        func=read,
    )
    return [write_tool, read_tool]
