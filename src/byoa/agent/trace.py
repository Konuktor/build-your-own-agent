"""Execution trace: an agent run you can read after the fact."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TraceEvent:
    kind: str  # "llm_request" | "tool_call" | "tool_result" | "final"
    turn: int
    detail: dict[str, Any] = field(default_factory=dict)

    def render(self) -> str:
        if self.kind == "llm_request":
            return f"[turn {self.turn}] -> LLM ({self.detail.get('message_count', '?')} messages)"
        if self.kind == "tool_call":
            args = json.dumps(self.detail.get("arguments", {}))
            return f"[turn {self.turn}] tool_call {self.detail['name']}({args})"
        if self.kind == "tool_result":
            output = str(self.detail.get("output", ""))
            preview = output if len(output) <= 160 else output[:160] + "..."
            return f"[turn {self.turn}] tool_result: {preview}"
        if self.kind == "final":
            return f"[turn {self.turn}] final answer: {str(self.detail.get('output', ''))[:200]}"
        return f"[turn {self.turn}] {self.kind}"


@dataclass
class Trace:
    events: list[TraceEvent] = field(default_factory=list)

    def add(self, kind: str, turn: int, **detail: Any) -> TraceEvent:
        event = TraceEvent(kind=kind, turn=turn, detail=detail)
        self.events.append(event)
        return event

    def render(self) -> str:
        return "\n".join(event.render() for event in self.events)

    def tool_errors(self) -> int:
        outputs = (str(e.detail.get("output", "")) for e in self.events if e.kind == "tool_result")
        return sum(1 for o in outputs if o.startswith(("ERROR", "DENIED")))

    def tool_calls(self) -> int:
        return sum(1 for e in self.events if e.kind == "tool_call")
