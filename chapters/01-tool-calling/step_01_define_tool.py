"""Step 1 — Define a tool by hand: schema + function.

Run: python chapters/01-tool-calling/step_01_define_tool.py

A tool is three things glued together:
  1. a name the model will use,
  2. a description + JSON schema that teach the model when/how to call it,
  3. a Python function that does the actual work.
"""

from __future__ import annotations

from byoa.tools import Tool, to_openai_schema, validate_arguments

CALCULATOR_SCHEMA = {
    "type": "object",
    "properties": {
        "a": {"type": "number"},
        "b": {"type": "number"},
        "op": {"type": "string", "enum": ["+", "-", "*", "/"]},
    },
    "required": ["a", "b", "op"],
    "additionalProperties": False,
}


def calculator(args: dict[str, object]) -> str:
    op = str(args["op"])
    a, b = float(args["a"]), float(args["b"])  # type: ignore[arg-type]
    if op == "/" and b == 0:
        return "ERROR: division by zero"  # errors are observations, not crashes
    result = {"+": a + b, "-": a - b, "*": a * b, "/": a / b}[op]
    return f"{a} {op} {b} = {result}"


calculator_tool = Tool(
    name="calculator",
    description="Evaluate simple arithmetic on two numbers.",
    parameters=CALCULATOR_SCHEMA,
    func=calculator,
)


def main() -> None:
    print("=== What the model is told (wire format) ===")
    import json

    print(json.dumps(to_openai_schema(calculator_tool), indent=2))

    print("\n=== Validation happens BEFORE execution ===")
    for args in (
        {"a": 2, "b": 3, "op": "+"},
        {"a": 2},                       # missing fields
        {"a": "two", "b": 3, "op": "+"},  # wrong type
        {"a": 1, "b": 0, "op": "/", "memo": "hi"},  # extra key rejected
    ):
        errors = validate_arguments(args, CALCULATOR_SCHEMA)
        status = "OK " if not errors else "BAD"
        print(f"[{status}] calculator({args}) -> {errors or calculator(args)}")


if __name__ == "__main__":
    main()
