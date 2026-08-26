"""Hierarchical tracing for agents (Section 14).

Model::

    Trace
     └── Span agent-run
          ├── Span model (turn 1)
          ├── Span tool calculator
          ├── Span model (turn 2)
          └── Span verifier

Spans record wall-clock start/end (epoch), monotonic duration, status
(ok | error | cancelled), arbitrary attributes, and parent linkage.
Attribute SCRUBBING is built in: keys matching secret-ish patterns have
their values replaced — traces must be shareable.

The legacy flat `byoa.agent.trace.Trace` remains for compatibility; this
module is the reference system new code should use.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

SECRET_KEY_PATTERN = re.compile(
    r"(key|token|secret|password|authorization|credential)", re.IGNORECASE
)


def _scrub(attributes: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in attributes.items():
        if SECRET_KEY_PATTERN.search(str(key)) and isinstance(value, str):
            cleaned[str(key)] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[str(key)] = _scrub(value)
        else:
            cleaned[str(key)] = value
    return cleaned


@dataclass
class Span:
    span_id: str
    parent_id: str | None
    name: str
    kind: str  # agent | model | tool | handoff | guardrail | custom
    started_at_wall: float = field(default_factory=time.time)
    started_at_mono: float = field(default_factory=time.monotonic)
    ended_at_wall: float | None = None
    duration_ms: float | None = None
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "started_at": self.started_at_wall,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "attributes": self.attributes,
        }


@dataclass
class SpanHandle:
    span: Span
    tracer: Tracer

    def set_attribute(self, key: str, value: Any) -> None:
        self.span.attributes[key] = value

    def set_status(self, status: str) -> None:
        self.span.status = status

    def record_exception(self, exc: BaseException) -> None:
        self.span.status = "error"
        self.span.attributes["error"] = f"{type(exc).__name__}: {exc}"

    def end(self) -> None:
        if self.span.duration_ms is None:
            now_mono = self.tracer._clock()
            self.span.duration_ms = round((now_mono - self.span.started_at_mono) * 1000, 3)
            self.span.ended_at_wall = time.time()

    def __enter__(self) -> SpanHandle:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if exc is not None:
            if isinstance(exc, BaseException):
                self.record_exception(exc)
            else:
                self.set_status("error")
        self.end()
        self.tracer.pop_open(self)


class Tracer:
    """Collects a forest of spans; one instance per traced run."""

    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        import time as _time

        self._clock = clock or _time.monotonic
        self.spans: list[Span] = []
        self._open: list[SpanHandle] = []

    @property
    def current_parent(self) -> str | None:
        return self._open[-1].span.span_id if self._open else None

    def start(self, name: str, *, kind: str = "custom",
              **attributes: Any) -> SpanHandle:
        span = Span(
            span_id=uuid.uuid4().hex[:12],
            parent_id=self.current_parent,
            name=name,
            kind=kind,
            started_at_mono=self._clock(),
            attributes=_scrub(dict(attributes)),
        )
        self.spans.append(span)
        handle = SpanHandle(span=span, tracer=self)
        self._open.append(handle)
        return handle

    def pop_open(self, handle: SpanHandle) -> None:
        if self._open and self._open[-1] is handle:
            self._open.pop()

    # -- views -----------------------------------------------------------------

    def roots(self) -> list[Span]:
        ids = {s.span_id for s in self.spans}
        parents = {s.parent_id for s in self.spans}
        return [s for s in self.spans if s.parent_id not in ids or s.parent_id not in parents]

    def children(self, span_id: str | None) -> list[Span]:
        return [s for s in self.spans if s.parent_id == span_id]

    def walk(self, parent_id: str | None = None, *, depth: int = 0) -> Iterator[tuple[Span, int]]:
        for span in self.children(parent_id):
            yield span, depth
            yield from self.walk(span.span_id, depth=depth + 1)

    def render(self) -> str:
        lines: list[str] = []
        for span, depth in self.walk(None):
            indent = "  " * depth
            duration = f"{span.duration_ms:.1f}ms" if span.duration_ms is not None else "…"
            marker = "" if span.status == "ok" else f" [{span.status}]"
            lines.append(f"{indent}{span.name} ({span.kind}) {duration}{marker}")
        return "\n".join(lines)

    def export_json(self) -> str:
        return json.dumps({"spans": [s.to_dict() for s in self.spans]}, indent=2)

    @classmethod
    def from_json(cls, payload: str) -> Tracer:
        tracer = cls(clock=lambda: 0.0)
        data = json.loads(payload)
        for raw in data.get("spans", []):
            tracer.spans.append(
                Span(
                    span_id=raw["span_id"],
                    parent_id=raw["parent_id"],
                    name=raw["name"],
                    kind=raw["kind"],
                    started_at_wall=float(raw["started_at"]),
                    duration_ms=raw.get("duration_ms"),
                    status=raw.get("status", "ok"),
                    attributes=raw.get("attributes", {}),
                )
            )
        return tracer

    def count(self, kind: str | None = None, *, status: str | None = None) -> int:
        return sum(
            1
            for s in self.spans
            if (kind is None or s.kind == kind) and (status is None or s.status == status)
        )


__all__ = ["Span", "SpanHandle", "Tracer"]
