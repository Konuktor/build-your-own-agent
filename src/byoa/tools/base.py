"""Tools: the model's hands.

A tool is just a name + description + JSON-Schema-ish parameter spec +
a Python callable. The registry validates arguments before executing and
converts *every* outcome (success or failure) into a string observation the
model can read. Nothing here needs a framework.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

Schema = dict[str, Any]

_JSON_TYPES: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}


class ToolError(Exception):
    """Raised by tool implementations; the loop converts it into a readable
    error observation instead of crashing the agent."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: Schema
    func: Callable[[dict[str, Any]], str]


def validate_arguments(arguments: Mapping[str, Any], schema: Mapping[str, Any]) -> list[str]:
    """Validate ``arguments`` against our supported JSON-Schema subset.

    Supported keywords: type, properties, required, items, enum,
    additionalProperties. Deliberately small — big validators are a solved
    problem, understanding validation is not.
    """
    return _validate_value(arguments, schema, path="")


def _validate_value(value: Any, schema: Mapping[str, Any], path: str) -> list[str]:
    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type and not _matches_type(value, expected_type):
        errors.append(
            f"{path or 'arguments'}: expected {expected_type}, got {type(value).__name__}"
        )
        return errors

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path or 'arguments'}: {value!r} not in enum {schema['enum']!r}")

    if isinstance(value, dict) and schema.get("type") == "object":
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                label = f"{path}.{key}" if path else str(key)
                errors.append(f"{label}: required property missing")
        additional = schema.get("additionalProperties", True)
        if additional is False:
            for key in value:
                if key not in properties:
                    errors.append(f"unknown property {key!r}")
        for key, sub_value in value.items():
            if key in properties:
                child_path = f"{path}.{key}" if path else str(key)
                errors.extend(_validate_value(sub_value, properties[key], child_path))

    if isinstance(value, list) and schema.get("type") == "array":
        items_schema = schema.get("items")
        if items_schema:
            for index, item in enumerate(value):
                errors.extend(_validate_value(item, items_schema, f"{path}[{index}]"))
    return errors


def _matches_type(value: Any, expected: str | Sequence[str]) -> bool:
    if isinstance(expected, str):
        python_type = _JSON_TYPES.get(expected)
        if python_type is None:
            return True
        # bool is a subclass of int in Python; guard the integer case.
        if expected == "integer" and isinstance(value, bool):
            return False
        if expected == "number" and isinstance(value, bool):
            return False
        return isinstance(value, python_type)
    return any(_matches_type(value, part) for part in expected)


def to_openai_schema(tool: Tool) -> dict[str, Any]:
    """Wire format used by OpenAI-compatible providers."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


class ToolRegistry:
    """Named collection of tools with validated execution."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool name: {tool.name!r}")
        self._tools[tool.name] = tool

    def register_all(self, tools: Sequence[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError:
            raise KeyError(f"Unknown tool {name!r}. Available: {sorted(self._tools)}") from None

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [to_openai_schema(tool) for tool in self._tools.values()]

    def execute(self, name: str, arguments: Mapping[str, Any]) -> str:
        """Validate, run, and stringify. Never raises to callers.

        Errors become observations prefixed with ``ERROR:`` so the model can
        read what went wrong and self-correct — this is how agents recover.
        """
        try:
            tool = self._tools[name]
        except KeyError:
            return (
                f"ERROR: unknown tool {name!r}. "
                f"Available tools: {', '.join(sorted(self._tools))}"
            )
        errors = validate_arguments(dict(arguments), tool.parameters)
        if errors:
            return (
                "ERROR: invalid arguments for "
                + f"{name}({json.dumps(arguments)}): {'; '.join(errors)}. "
                + f"Expected schema: {json.dumps(tool.parameters)}"
            )
        try:
            return tool.func(dict(arguments))
        except ToolError as exc:
            return f"ERROR: {exc}"
        except Exception as exc:  # noqa: BLE001 - boundary must never crash the loop
            return f"ERROR: unexpected failure in {name}: {type(exc).__name__}: {exc}"


def make_tool(
    name: str, description: str, parameters: Schema, func: Callable[[dict[str, Any]], str]
) -> Tool:
    return Tool(name=name, description=description, parameters=parameters, func=func)
