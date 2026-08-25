"""The agent loop: observe -> reason -> act -> observe -> ...

This ~100-line class is the engine every later chapter builds on. The model
proposes tool calls; the *host application* validates and executes them and
returns results as new messages. Termination happens when the assistant
replies with plain text (no tool calls) or when ``max_turns`` is hit.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from byoa.context import ContextManager
from byoa.llm import LLM, Message, ToolCall, system, user
from byoa.tools import ToolRegistry

StopReason = Literal["completed", "max_turns"]

DEFAULT_MAX_TURNS = 25


@dataclass
class AgentResult:
    output: str
    stop_reason: StopReason
    turns: int
    trace: Any = None
    messages: list[Message] = field(default_factory=list)


EventHook = Callable[[object], None]


class AgentLoop:
    def __init__(
        self,
        llm: LLM,
        tools: ToolRegistry,
        *,
        system_prompt: str,
        max_turns: int = DEFAULT_MAX_TURNS,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        context_manager: ContextManager | None = None,
        on_event: EventHook | None = None,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.system_message = system(system_prompt)
        self.max_turns = max_turns
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.context_manager = context_manager
        self.on_event = on_event

    def run(self, task: str, *, history: Sequence[Message] | None = None) -> AgentResult:
        from byoa.agent.trace import Trace

        trace = Trace()
        messages: list[Message] = (
            [self.system_message] + list(history or []) + [user(task)]
        )
        schemas = self.tools.schemas()
        stop_reason: StopReason | None = None

        for turn in range(1, self.max_turns + 1):
            request_messages = messages
            if self.context_manager is not None:
                fitted, _stats = self.context_manager.fit(messages)
                # Keep our canonical history intact; only the view sent to the
                # model is compacted. fitted already preserves system messages.
                request_messages = [messages[0]] + fitted[_leading_system(fitted) :]

            trace.add("llm_request", turn, message_count=len(request_messages))
            if self.on_event:
                self.on_event(trace.events[-1])
            response = self.llm.complete(
                request_messages,
                tools=schemas,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            assistant_message = response.message
            messages.append(assistant_message)

            if not assistant_message.tool_calls:
                stop_reason = "completed"
                trace.add("final", turn, output=assistant_message.text())
                if self.on_event:
                    self.on_event(trace.events[-1])
                return AgentResult(
                    output=assistant_message.text(),
                    stop_reason=stop_reason,
                    turns=turn,
                    trace=trace,
                    messages=messages,
                )

            tool_calls = assistant_message.tool_calls
            if len(tool_calls) == 1:
                call = tool_calls[0]
                trace.add("tool_call", turn, name=call.name, arguments=call.arguments)
                output = self._execute(call)
                trace.add("tool_result", turn, call_id=call.id, output=output)
                if self.on_event:
                    self.on_event(trace.events[-2])
                    self.on_event(trace.events[-1])
                messages.append(
                    Message(role="tool", content=output, tool_call_id=call.id, name=call.name)
                )
            else:
                # Independent calls may run concurrently; observations stay in
                # request order so they map back to their calls.
                from byoa.tools.base import ToolResult  # local: avoid cycle at import

                results: list[ToolResult] = self.tools.execute_many(
                    [(c.name, c.arguments) for c in tool_calls]
                )
                for call, result in zip(tool_calls, results, strict=True):
                    trace.add("tool_call", turn, name=call.name, arguments=call.arguments)
                    trace.add("tool_result", turn, call_id=call.id, output=result.output)
                    if self.on_event:
                        self.on_event(trace.events[-2])
                        self.on_event(trace.events[-1])
                    messages.append(
                        Message(
                            role="tool",
                            content=result.output,
                            tool_call_id=call.id,
                            name=call.name,
                        )
                    )

        trace.add("final", self.max_turns, output="(stopped at max_turns)")
        last_text = next(
            (m.text() for m in reversed(messages) if m.role == "assistant" and m.text()),
            "",
        )
        return AgentResult(
            output=last_text or "(no final answer produced before max_turns)",
            stop_reason="max_turns",
            turns=self.max_turns,
            trace=trace,
            messages=messages,
        )

    def _execute(self, call: ToolCall) -> str:
        try:
            return self.tools.execute(call.name, call.arguments)
        except Exception as exc:  # noqa: BLE001 - defensive: registry already catches
            return f"ERROR: {type(exc).__name__}: {exc}"


def _leading_system(messages: Sequence[Message]) -> int:
    count = 0
    for message in messages:
        if message.role == "system":
            count += 1
        else:
            break
    return count
