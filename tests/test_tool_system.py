from __future__ import annotations

import pytest

from byoa.tools import ToolError, ToolRegistry, make_tool, validate_arguments

CALC_SCHEMA = {
    "type": "object",
    "properties": {
        "a": {"type": "number"},
        "b": {"type": "number"},
        "op": {"type": "string", "enum": ["+", "-", "*", "/"]},
    },
    "required": ["a", "b", "op"],
    "additionalProperties": False,
}


class TestValidation:
    def test_valid_arguments_pass(self) -> None:
        assert validate_arguments({"a": 1, "b": 2, "op": "+"}, CALC_SCHEMA) == []

    def test_missing_required(self) -> None:
        errors = validate_arguments({"a": 1}, CALC_SCHEMA)
        assert any("op" in e for e in errors)
        assert any("b" in e for e in errors)

    def test_wrong_type(self) -> None:
        errors = validate_arguments({"a": "x", "b": 2, "op": "+"}, CALC_SCHEMA)
        assert any("expected number" in e for e in errors)

    def test_enum_rejection(self) -> None:
        errors = validate_arguments({"a": 1, "b": 2, "op": "^"}, CALC_SCHEMA)
        assert any("enum" in e for e in errors)

    def test_additional_properties_false(self) -> None:
        errors = validate_arguments({"a": 1, "b": 2, "op": "+", "extra": 1}, CALC_SCHEMA)
        assert any("unknown property" in e for e in errors)

    def test_bool_is_not_integer(self) -> None:
        schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
        assert validate_arguments({"n": True}, schema)

    def test_array_items(self) -> None:
        schema = {
            "type": "object",
            "properties": {"xs": {"type": "array", "items": {"type": "string"}}},
        }
        assert validate_arguments({"xs": ["ok"]}, schema) == []
        assert validate_arguments({"xs": [1]}, schema)


class TestRegistry:
    def _calc(self) -> ToolRegistry:
        registry = ToolRegistry()

        def run(args: dict[str, object]) -> str:
            op = args["op"]
            a, b = float(args["a"]), float(args["b"])
            if op == "/":
                if b == 0:
                    raise ToolError("division by zero")
                return str(a / b)
            return str({"+": a + b, "-": a - b, "*": a * b}[str(op)])

        registry.register(make_tool("calculator", "arithmetic", CALC_SCHEMA, run))
        return registry

    def test_register_and_lookup(self) -> None:
        registry = self._calc()
        assert registry.names() == ["calculator"]
        assert registry.get("calculator").name == "calculator"

    def test_duplicate_registration_rejected(self) -> None:
        registry = self._calc()
        with pytest.raises(ValueError, match="Duplicate"):
            registry.register(make_tool("calculator", "", {}, lambda a: ""))

    def test_execute_success(self) -> None:
        assert self._calc().execute("calculator", {"a": 2, "b": 3, "op": "+"}) == "5.0"

    def test_invalid_arguments_become_error_observation(self) -> None:
        output = self._calc().execute("calculator", {"a": 1})
        assert output.startswith("ERROR: invalid arguments")
        assert "Expected schema" in output

    def test_unknown_tool_is_error_observation(self) -> None:
        output = self._calc().execute("nope", {})
        assert output.startswith("ERROR: unknown tool")
        assert "calculator" in output

    def test_raised_toolerro_becomes_observation(self) -> None:
        output = self._calc().execute("calculator", {"a": 1, "b": 0, "op": "/"})
        assert output == "ERROR: division by zero"

    def test_unexpected_exception_is_contained(self) -> None:
        registry = ToolRegistry()
        registry.register(make_tool("boom", "", {"type": "object"}, lambda a: 1 / 0))  # type: ignore[arg-type,return-value]
        output = registry.execute("boom", {})
        assert output.startswith("ERROR: unexpected failure in boom")

    def test_openai_schema_shape(self) -> None:
        schemas = self._calc().schemas()
        assert schemas[0]["type"] == "function"
        fn = schemas[0]["function"]
        assert fn["name"] == "calculator"
        assert fn["parameters"]["required"] == ["a", "b", "op"]
