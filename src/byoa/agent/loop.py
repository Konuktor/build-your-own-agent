"""The agent loop: observe -> reason -> act -> observe -> ...

This ~150-line class is the engine every later chapter builds on. The model
proposes tool calls; the *host application* validates and executes them and
returns results as new messages. Termination happens when the assistant
replies with plain text (no tool calls) or when a run limit trips:

    completed | max_turns | max_tool_calls | time_budget |
    error_budget | repetition_detected | cancelled

Every stop is observable: the reason lands on AgentResult.stop_reason and an
explanatory event lands on the trace.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from byoa.context import ContextManager
from byoa.llm import LLM, Message, ToolCall, system, user
from byoa.tools import ToolRegistry

from .limits import DEFAULT_MAX_TURNS, BudgetState, RunLimits, make_repetition_key

StopReason = Literal[
    "completed",
    "max_turns",
    "max_tool_calls",
    "time_budget",
    "error_budget",
    "repetition_detected",
    "cancelled",
    "budget_exceeded",
]


@dataclass
class AgentResult:
    output: str
    stop_reason: StopReason
    turns: int
    trace: Any = None
    messages: list[Message] = field(default_factory=list)


EventHook = Callable[[object], None]
CancelCheck = Callable[[], bool]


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
        limits: RunLimits | None = None,
        should_cancel: CancelCheck | None = None,
        clock: Callable[[], float] | None = None,
        tracer: Any | None = None,
        budget_tracker: Any | None = None,
    ) -> None:
        self.tracer = tracer
        self.budget_tracker = budget_tracker
        self.llm = llm
        self.tools = tools
        self.system_message = system(system_prompt)
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.context_manager = context_manager
        self.on_event = on_event
        self.limits = limits or RunLimits(max_turns=max_turns)
        self.should_cancel = should_cancel
        import time as _time

        self.clock = clock or _time.monotonic

    # -- public API ---------------------------------------------------------

    def run(self, task: str, *, history: Sequence[Message] | None = None) -> AgentResult:
        from byoa.agent.trace import Trace

        limits = self.limits
        budget = BudgetState(started_at=self.clock())
        trace = Trace()
        tracer_run = getattr(self, "tracer", None)
        agent_span = (
            tracer_run.start("agent-run", kind="agent", task=task[:120])
            if tracer_run is not None
            else None
        )
        messages: list[Message] = [self.system_message] + list(history or []) + [user(task)]
        schemas = self.tools.schemas()

        for turn in range(1, limits.max_turns + 1):
            if self.budget_tracker is not None:
                self.budget_tracker.record_turn()
                violation = self.budget_tracker.violation()
                if violation is not None and agent_span is not None:
                    pass
                cancel_reason: StopReason | None = (
                    "budget_exceeded" if violation is not None else None
                )
                if cancel_reason is not None and tracer_run is not None and agent_span is not None:
                    agent_span.set_attribute("stop_reason", cancel_reason)
                    agent_span.set_attribute("budget_axis", violation.axis)
                    agent_span.end()
                    tracer_run.pop_open(agent_span)
            else:
                cancel_reason = None
            if cancel_reason is None:
                cancel_reason = self._pre_turn_checks(budget)
            if cancel_reason is not None and tracer_run is not None and agent_span is not None:
                agent_span.set_attribute("stop_reason", cancel_reason)
                agent_span.end()
                (tracer_run or _NullTracer()).pop_open(agent_span)
            if cancel_reason is not None:
                return self._finish(
                    messages, trace, cancel_reason, turn, output="(stopped by runtime guard)"
                )

            request_messages = self._view(messages)
            trace.add("llm_request", turn, message_count=len(request_messages))
            if self.on_event:
                self.on_event(trace.events[-1])
            model_span = (
                tracer_run.start(f"model:{type(self.llm).__name__}", kind="model",
                                 turn=turn) if tracer_run else None
            )
            try:
                response = self.llm.complete(
                    request_messages,
                    tools=schemas,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
            except Exception as exc:
                if model_span is not None:
                    model_span.record_exception(exc)
                    model_span.end()
                    (tracer_run or _NullTracer()).pop_open(model_span)
                if tracer_run is not None and agent_span is not None:
                    agent_span.record_exception(exc)
                    agent_span.end()
                    tracer_run.pop_open(agent_span)
                raise
            if self.budget_tracker is not None:
                self.budget_tracker.record_model_call(getattr(response, "usage", None))
            if model_span is not None:
                usage = getattr(response, "usage", None)
                if usage is not None:
                    model_span.set_attribute("input_tokens", usage.input_tokens)
                    model_span.set_attribute("output_tokens", usage.output_tokens)
                model_span.set_status("ok")
                model_span.end()
                (tracer_run or _NullTracer()).pop_open(model_span)
            assistant_message = response.message
            messages.append(assistant_message)

            if not assistant_message.tool_calls:
                if tracer_run is not None and agent_span is not None:
                    agent_span.set_attribute("stop_reason", "completed")
                    agent_span.end()
                    (tracer_run or _NullTracer()).pop_open(agent_span)
                trace.add("final", turn, output=assistant_message.text())
                if self.on_event:
                    self.on_event(trace.events[-1])
                return AgentResult(
                    output=assistant_message.text(),
                    stop_reason="completed",
                    turns=turn,
                    trace=trace,
                    messages=messages,
                )

            stop_after_batch = self._execute_tool_calls(
                assistant_message.tool_calls, turn, budget, trace, messages,
                tracer=tracer_run,
            )
            if stop_after_batch is not None:
                return self._finish(messages, trace, stop_after_batch, turn)

        trace.add("final", limits.max_turns, output="(stopped at max_turns)")
        last_text = next(
            (m.text() for m in reversed(messages) if m.role == "assistant" and m.text()),
            "",
        )
        fallback = last_text or "(no final answer produced before max_turns)"
        if getattr(self, "tracer", None) is not None and agent_span is not None:
            agent_span.set_attribute("stop_reason", "max_turns")
            agent_span.end()
            (tracer_run or _NullTracer()).pop_open(agent_span)
        return self._finish(
            messages, trace, "max_turns", limits.max_turns, output_override=fallback
        )

    # -- internals ----------------------------------------------------------

    def _view(self, messages: list[Message]) -> list[Message]:
        """Context-fitted view; canonical history stays untouched."""
        if self.context_manager is None:
            return messages
        fitted, _stats = self.context_manager.fit(messages)
        leading_system = _leading_system(fitted)
        return [messages[0]] + fitted[leading_system:]

    def _pre_turn_checks(self, budget: BudgetState) -> StopReason | None:
        limits = self.limits
        if self.should_cancel is not None and self.should_cancel():
            return "cancelled"
        if limits.wall_time_s is not None:
            elapsed = self.clock() - budget.started_at
            if elapsed > limits.wall_time_s:
                return "time_budget"
        if limits.max_tool_calls is not None and budget.tool_calls_used >= limits.max_tool_calls:
            return "max_tool_calls"
        if (
            limits.max_consecutive_tool_errors is not None
            and budget.consecutive_tool_errors >= limits.max_consecutive_tool_errors
        ):
            return "error_budget"
        return None

    def _execute_tool_calls(
        self,
        tool_calls: list[ToolCall],
        turn: int,
        budget: BudgetState,
        trace: Any,
        messages: list[Message],
        *,
        tracer: Any | None = None,
    ) -> StopReason | None:
        """Run one batch of tool calls; returns a stop reason or None."""
        from byoa.tools.base import ToolResult

        remaining_limit = self._remaining_tool_call_allowance(budget)
        batch = tool_calls if remaining_limit is None else tool_calls[:remaining_limit]

        if len(batch) < len(tool_calls):
            truncated_note = (
                f"NOTICE: {len(tool_calls) - len(batch)} tool call(s) dropped: "
                "max_tool_calls reached."
            )
        else:
            truncated_note = ""

        if tracer is None:
            results: list[ToolResult] = self.tools.execute_many(
                [(c.name, c.arguments) for c in batch]
            )
        else:
            results = []
            for call in batch:
                tool_span = tracer.start(
                    f"tool:{call.name}", kind="tool",
                    arguments=repr(call.arguments)[:200],
                )
                single = self.tools.execute_many([(call.name, call.arguments)])
                outcome = single[0]
                tool_span.set_attribute("kind", outcome.kind)
                if not outcome.ok:
                    tool_span.set_status("error")
                elif call.name == "run_command" and outcome.output.startswith(
                    "exit_code="
                ) and not outcome.output.startswith("exit_code=0"):
                    # Non-zero shell exits are observable failures even though
                    # they arrive as ordinary observations.
                    tool_span.set_status("error")
                tool_span.end()
                tracer.pop_open(tool_span)
                results.append(outcome)
        for call, result in zip(batch, results, strict=True):
            budget.tool_calls_used += 1
            trace.add("tool_call", turn, name=call.name, arguments=call.arguments)
            trace.add("tool_result", turn, call_id=call.id, output=result.output)
            if self.on_event:
                self.on_event(trace.events[-2])
                self.on_event(trace.events[-1])
            messages.append(
                Message(role="tool", content=result.output, tool_call_id=call.id, name=call.name)
            )

            if result.ok:
                budget.consecutive_tool_errors = 0
            else:
                budget.consecutive_tool_errors += 1

            key = make_repetition_key(call.name, call.arguments, result.output)
            budget.recent_actions.append(key)

        if truncated_note:
            messages.append(Message(role="user", content=truncated_note))

        window = self.limits.repeat_window
        if window is not None and window >= 2 and len(budget.recent_actions) >= window:
            tail = list(budget.recent_actions)[-window:]
            if len(set(tail)) == 1:
                return "repetition_detected"
        return self._post_batch_error_check(budget)

    def _remaining_tool_call_allowance(self, budget: BudgetState) -> int | None:
        cap = self.limits.max_tool_calls
        if cap is None:
            return None
        return max(cap - budget.tool_calls_used, 0)

    def _post_batch_error_check(self, budget: BudgetState) -> StopReason | None:
        cap = self.limits.max_consecutive_tool_errors
        if cap is not None and budget.consecutive_tool_errors >= cap:
            return "error_budget"
        return None

    def _finish(
        self,
        messages: list[Message],
        trace: Any,
        reason: StopReason,
        turn: int,
        *,
        output: str | None = None,
        output_override: str | None = None,
    ) -> AgentResult:
        if output_override is not None:
            final_text = output_override
        else:
            final_text = output if output is not None else next(
                (m.text() for m in reversed(messages) if m.role == "assistant" and m.text()),
                "",
            )
        trace.add("final", turn, output=f"stop_reason={reason}")
        return AgentResult(
            output=final_text,
            stop_reason=reason,
            turns=turn,
            trace=trace,
            messages=messages,
        )


class _NullTracer:
    @staticmethod
    def pop_open(_handle: object) -> None:
        return None


def _leading_system(messages: Sequence[Message]) -> int:
    count = 0
    for message in messages:
        if message.role == "system":
            count += 1
        else:
            break
    return count
