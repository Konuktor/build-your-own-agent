"""Tools: the model's hands.

A tool is just a name + description + parameter schema + a Python callable.
The registry validates arguments before executing and converts *every*
outcome into an observation the model can read.

Supported JSON-Schema subset (deliberately small — big validators are a
solved problem; understanding validation is not):

    object : properties, required, additionalProperties
    string : enum, maxLength
    number/integer : minimum, maximum
    array  : items, minItems, maxItems
    boolean, null

Anything outside this subset is ignored by validation — never assume a
keyword is enforced unless it appears here.

SECURITY: tool *descriptions* come from tool authors, but model-generated
ARGUMENTS are untrusted input. Validate before executing; treat execution
results as untrusted data too (they may contain attacker-controlled text).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Literal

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

ResultKind = Literal[
    "ok",
    "validation_error",
    "unknown_tool",
    "permission_denied",
    "timeout",
    "tool_error",
    "host_error",
]


@dataclass(frozen=True)
class ToolResult:
    """Structured outcome of one tool invocation.

    ``output`` is always the observation string fed back to the model;
    ``kind`` lets hosts/tests reason about what happened without parsing.
    """

    kind: ResultKind
    output: str

    @property
    def ok(self) -> bool:
        return self.kind == "ok"

    def is_failure(self) -> bool:
        return self.kind != "ok"


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: Schema
    func: Callable[[dict[str, Any]], str]
    annotations: dict[str, Any] = field(default_factory=dict)


class ToolError(Exception):
    """Raised by tool implementations; the registry converts it into a
    readable error observation instead of crashing the agent."""


# --------------------------------------------------------------- validation


def _check_bounds(value: Any, schema: Mapping[str, Any], path: str, errors: list[str]) -> None:
    if "maxLength" in schema and isinstance(value, str) and len(value) > schema["maxLength"]:
        errors.append(f"{path}: length {len(value)} exceeds maxLength {schema['maxLength']}")
    if "minimum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema["minimum"]:
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
    if "maximum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool):
        if value > schema["maximum"]:
            errors.append(f"{path}: {value} > maximum {schema['maximum']}")

    if isinstance(value, list):
        count = len(value)
        if "minItems" in schema and count < schema["minItems"]:
            errors.append(f"{path}: needs at least {schema['minItems']} items")
        if "maxItems" in schema and count > schema["maxItems"]:
            errors.append(f"{path}: allows at most {schema['maxItems']} items")


def validate_arguments(arguments: Mapping[str, Any], schema: Mapping[str, Any]) -> list[str]:
    """Validate ``arguments`` against our supported subset. Returns errors."""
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

    _check_bounds(value, schema, path or "arguments", errors)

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
        # bool is a subclass of int in Python; guard numeric cases.
        if expected in ("integer", "number") and isinstance(value, bool):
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


_VALID_NAME = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class ToolRegistry:
    """Named collection of tools with validated execution."""

    def __init__(self, *, max_parallel_workers: int = 4) -> None:
        self._tools: dict[str, Tool] = {}
        self.max_parallel_workers = max_parallel_workers

    def register(self, tool: Tool) -> None:
        if not _VALID_NAME.match(tool.name):
            raise ValueError(
                f"invalid tool name {tool.name!r}: providers require "
                "[a-zA-Z0-9_-]{1,64}"
            )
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
            raise KeyError(
                f"Unknown tool {name!r}. Available: {sorted(self._tools)}"
            ) from None

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [to_openai_schema(tool) for tool in self._tools.values()]

    def describe(self, name: str) -> dict[str, Any]:
        """Human/wire-neutral description incl. annotations."""
        tool = self.get(name)
        return {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
            "annotations": dict(tool.annotations),
        }

    # -- execution ---------------------------------------------------------

    def execute_result(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        """Validate, run, classify. Never raises to callers."""
        try:
            tool = self._tools[name]
        except KeyError:
            return ToolResult(
                kind="unknown_tool",
                output=(
                    f"ERROR: unknown tool {name!r}. "
                    f"Available tools: {', '.join(sorted(self._tools))}"
                ),
            )

        errors = validate_arguments(dict(arguments), tool.parameters)
        if errors:
            return ToolResult(
                kind="validation_error",
                output=(
                    f"ERROR: invalid arguments for {name}({json.dumps(arguments)}): "
                    f"{'; '.join(errors)}. Expected schema: {json.dumps(tool.parameters)}"
                ),
            )
        try:
            return ToolResult(kind="ok", output=tool.func(dict(arguments)))
        except ToolError as exc:
            return ToolResult(kind="tool_error", output=f"ERROR: {exc}")
        except TimeoutError:
            return ToolResult(kind="timeout", output=f"ERROR: {name} timed out")
        except Exception as exc:  # noqa: BLE001 - boundary must never crash loop
            return ToolResult(
                kind="host_error",
                output=f"ERROR: unexpected failure in {name}: {type(exc).__name__}: {exc}",
            )

    def execute(self, name: str, arguments: Mapping[str, Any]) -> str:
        return self.execute_result(name, arguments).output

    def execute_many(
        self,
        calls: Sequence[tuple[str, Mapping[str, Any]]],
        *,
        max_workers: int | None = None,
    ) -> list[ToolResult]:
        """Execute independent calls concurrently; results stay in input order.

        Teaching point: models may batch several tool calls per turn. They are
        independent *only* if neither reads what the other writes — the host,
        not the model, decides. Ordering is preserved so observation i maps to
        call i regardless of completion order.
        """
        if not calls:
            return []
        workers = min(max_workers or self.max_parallel_workers, len(calls))
        if workers <= 1:
            return [self.execute_result(name, args) for name, args in calls]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(self.execute_result, n, a) for n, a in calls]
            return [future.result() for future in futures]


def make_tool(
    name: str,
    description: str,
    parameters: Schema,
    func: Callable[[dict[str, Any]], str],
    annotations: dict[str, Any] | None = None,
) -> Tool:
    return Tool(
        name=name,
        description=description,
        parameters=parameters,
        func=func,
        annotations=annotations or {},
    )


__all__ = [
    "ResultKind",
    "Schema",
    "Tool",
    "ToolError",
    "ToolRegistry",
    "ToolResult",
    "make_tool",
    "to_openai_schema",
    "validate_arguments",
]
