"""Composable graders for the eval framework.

A grader inspects a :class:`GradeContext` (final output, message history,
trace, optional workspace path) and returns a :class:`GraderResult`.
Tasks declare a list of graders; ALL must pass unless ``any_of`` wraps them.

Deterministic only — no model-as-judge in CI.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from byoa.agent.trace import Trace


@dataclass
class GradeContext:
    output: str
    messages: Sequence[Any]
    trace: Trace | None
    workspace: Path | None = None


@dataclass
class GraderResult:
    name: str
    passed: bool
    detail: str = ""


class Grader:
    name: str = "grader"

    def grade(self, context: GradeContext) -> GraderResult:
        raise NotImplementedError


@dataclass
class ExactMatch(Grader):
    expected: str
    case_sensitive: bool = False
    name: str = "exact-match"

    def grade(self, context: GradeContext) -> GraderResult:
        actual, expected = context.output.strip(), self.expected.strip()
        if not self.case_sensitive:
            actual, expected = actual.lower(), expected.lower()
        passed = actual == expected
        return GraderResult(self.name, passed,
                            "" if passed else f"got {actual[:80]!r}")


@dataclass
class Contains(Grader):
    all_of: tuple[str, ...] = ()
    any_of: tuple[str, ...] = ()
    case_sensitive: bool = False
    name: str = "contains"

    def grade(self, context: GradeContext) -> GraderResult:
        haystack = context.output if self.case_sensitive else context.output.lower()
        missing: list[str] = []
        for needle in self.all_of:
            probe = needle if self.case_sensitive else needle.lower()
            if probe not in haystack:
                missing.append(needle)
        if self.any_of:
            found_any = any(
                (n if self.case_sensitive else n.lower()) in haystack for n in self.any_of
            )
            if not found_any:
                missing.append(f"any_of({self.any_of!r})")
        return GraderResult(
            self.name, not missing,
            "" if not missing else f"missing: {missing}",
        )


@dataclass
class RegexMatch(Grader):
    pattern: str
    flags: int = 0
    name: str = "regex"

    def grade(self, context: GradeContext) -> GraderResult:
        matched = re.search(self.pattern, context.output, self.flags) is not None
        return GraderResult(self.name, matched,
                            "" if matched else f"pattern /{self.pattern}/ not found")


@dataclass
class NumericClose(Grader):
    expected: float
    tolerance: float = 1e-6
    name: str = "numeric"

    def grade(self, context: GradeContext) -> GraderResult:
        numbers = [float(m.replace(",", "")) for m in
                   re.findall(r"-?\d[\d,]*\.?\d*", context.output)]
        passed = any(abs(n - self.expected) <= self.tolerance for n in numbers)
        return GraderResult(
            self.name, passed,
            "" if passed else f"no number within {self.tolerance} of {self.expected}"
        )


@dataclass
class StructuredOutput(Grader):
    """Final output (or a chosen substring) must parse as JSON with required
    keys and simple types."""

    required_types: dict[str, str]
    extract_json: bool = True
    name: str = "structured"

    _TYPE_CHECKS = {
        "string": lambda v: isinstance(v, str),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "array": lambda v: isinstance(v, list),
        "object": lambda v: isinstance(v, dict),
    }

    def grade(self, context: GradeContext) -> GraderResult:
        payload_text = context.output
        if self.extract_json:
            match = re.search(r"[{[][\s\S]*[}\]]", context.output)
            if not match:
                return GraderResult(self.name, False, "no JSON found in output")
            payload_text = match.group(0)
        try:
            parsed = json.loads(payload_text)
        except json.JSONDecodeError as exc:
            return GraderResult(self.name, False, f"invalid JSON: {exc}")
        problems: list[str] = []
        for key, expected_type in self.required_types.items():
            value = parsed.get(key) if isinstance(parsed, dict) else None
            check = self._TYPE_CHECKS.get(expected_type, lambda v: True)
            if key not in (parsed if isinstance(parsed, dict) else {}):
                problems.append(f"missing key {key!r}")
            elif not check(value):
                problems.append(f"{key!r} should be {expected_type}")
        return GraderResult(self.name, not problems, "; ".join(problems))


@dataclass
class ToolSequence(Grader):
    """Trace must contain the given tool calls in order (subsequence match)."""

    expected_order: tuple[str, ...]
    name: str = "tool-sequence"

    def grade(self, context: GradeContext) -> GraderResult:
        if context.trace is None:
            return GraderResult(self.name, False, "no trace available")
        called = [
            str(event.detail.get("name"))
            for event in context.trace.events
            if event.kind == "tool_call"
        ]
        position = 0
        for expected in self.expected_order:
            while position < len(called) and called[position] != expected:
                position += 1
            if position == len(called):
                return GraderResult(self.name, False,
                                    f"{expected!r} out of order or missing; saw {called}")
            position += 1
        return GraderResult(self.name, True)


@dataclass
class NoToolErrors(Grader):
    allowed_errors: int = 0
    name: str = "no-tool-errors"

    def grade(self, context: GradeContext) -> GraderResult:
        errors = context.trace.tool_errors() if context.trace is not None else 0
        passed = errors <= self.allowed_errors
        return GraderResult(self.name, passed,
                            "" if passed else f"{errors} tool errors observed")


@dataclass
class CitationValidity(Grader):
    valid_ids: frozenset[str]
    require_at_least_one: bool = True
    name: str = "citation-validity"

    def grade(self, context: GradeContext) -> GraderResult:
        cited = set(re.findall(r"\[(E\d+)\]", context.output))
        invalid = sorted(cited - set(self.valid_ids))
        problems: list[str] = []
        if invalid:
            problems.append(f"invalid citations: {invalid}")
        if self.require_at_least_one and not (cited & set(self.valid_ids)):
            problems.append("no valid citations present")
        return GraderResult(self.name, not problems, "; ".join(problems))


@dataclass
class FileState(Grader):
    """Workspace file must contain/exclude strings after the run."""

    relative_path: str
    contains: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    name: str = "file-state"

    def grade(self, context: GradeContext) -> GraderResult:
        if context.workspace is None:
            return GraderResult(self.name, False, "no workspace configured")
        target = context.workspace / self.relative_path
        if not target.is_file():
            return GraderResult(self.name, False, f"{self.relative_path} missing")
        text = target.read_text(encoding="utf-8", errors="replace")
        problems = [f"missing {needle!r}" for needle in self.contains if needle not in text]
        problems += [f"forbidden {needle!r}" for needle in self.excludes if needle in text]
        return GraderResult(self.name, not problems, "; ".join(problems))


@dataclass
class Custom(Grader):
    fn: Callable[[GradeContext], bool | GraderResult]
    label: str = "custom"
    name: str = "custom"

    def grade(self, context: GradeContext) -> GraderResult:
        outcome = self.fn(context)
        if isinstance(outcome, GraderResult):
            outcome.name = outcome.name or self.label
            return outcome
        return GraderResult(self.name, bool(outcome))


def run_graders(graders: Sequence[Grader], context: GradeContext) -> list[GraderResult]:
    return [grader.grade(context) for grader in graders]


__all__ = [
    "CitationValidity",
    "Contains",
    "Custom",
    "ExactMatch",
    "FileState",
    "GradeContext",
    "Grader",
    "GraderResult",
    "NoToolErrors",
    "NumericClose",
    "RegexMatch",
    "StructuredOutput",
    "ToolSequence",
    "run_graders",
]
