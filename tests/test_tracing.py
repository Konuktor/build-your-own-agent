"""Section 14: hierarchical spans, statuses, scrubbing, JSON round-trip,
and AgentLoop integration."""

from __future__ import annotations

import json

from byoa.agent import AgentLoop
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool
from byoa.trace import Tracer


class TestTracer:
    def test_nesting_parent_child(self) -> None:
        tracer = Tracer(clock=lambda: 0.0)
        with tracer.start("run", kind="agent") as run_span:
            with tracer.start("call-model", kind="model") as model_span:
                model_span.set_attribute("turn", 1)
            with tracer.start("tool", kind="tool"):
                pass
        assert run_span.span.span_id == tracer.spans[0].span_id
        children = tracer.children(run_span.span.span_id)
        assert [c.name for c in children] == ["call-model", "tool"]
        assert all(c.parent_id == run_span.span.span_id for c in children)

    def test_durations_measured_with_injected_clock(self) -> None:
        ticks = iter([10.0, 10.5])
        tracer = Tracer(clock=lambda: next(ticks))
        handle = tracer.start("op")
        handle.end()
        span = tracer.spans[0]
        assert span.duration_ms == 500.0

    def test_error_status_recorded_from_exception(self) -> None:
        tracer = Tracer()
        try:
            with tracer.start("risky", kind="tool"):
                raise ValueError("boom")
        except ValueError:
            pass
        assert tracer.spans[0].status == "error"
        assert "boom" in str(tracer.spans[0].attributes.get("error"))

    def test_secret_scrubbing(self) -> None:
        tracer = Tracer()
        handle = tracer.start(
            "call",
            api_key="super-secret",
            token_count=5,
            path="src/app.py",
        )
        handle.end()
        attrs = tracer.spans[0].attributes
        assert attrs["api_key"] == "[REDACTED]"
        assert attrs["token_count"] == 5  # count is not a secret value
        assert attrs["path"] == "src/app.py"

    def test_json_roundtrip_preserves_spans(self) -> None:
        tracer = Tracer(clock=lambda: 0.0)
        root = tracer.start("root", kind="agent")
        child = tracer.start("leaf", kind="tool", label="calc")
        child.end()
        root.end()

        restored = Tracer.from_json(tracer.export_json())
        assert [s.name for s in restored.spans] == ["root", "leaf"]
        first_child = restored.children(restored.spans[0].span_id)[0]
        assert first_child.name == "leaf"
        assert first_child.attributes.get("label") == "calc"

    def test_counts_by_kind_and_status(self) -> None:
        tracer = Tracer()
        for _ in range(3):
            h = tracer.start("t", kind="tool")
            h.set_status("error")
            h.end()
        ok = tracer.start("m", kind="model")
        ok.end()
        assert tracer.count(kind="tool") == 3
        assert tracer.count(kind="tool", status="error") == 3
        assert tracer.count(kind="model") == 1


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    schema: dict[str, object] = {"type": "object", "properties": {}}
    registry.register(make_tool("echo", "", dict(schema), lambda a: "hi"))
    return registry


class TestAgentLoopIntegration:
    def test_run_produces_agent_model_tool_spans(self) -> None:
        tracer = Tracer(clock=lambda: 0.0)
        llm = FakeLLM([scripted_tool_message(("echo", {"x": 1})), "all done"])
        agent = AgentLoop(llm, make_registry(), system_prompt="", tracer=tracer)
        result = agent.run("say hi")

        assert result.stop_reason == "completed"
        kinds = [(s.kind, s.status) for s in tracer.spans]
        assert ("agent", "ok") in kinds
        assert ("model", "ok") in kinds
        assert ("tool", "ok") in kinds

        roots = tracer.roots()
        assert len(roots) == 1 and roots[0].attributes["task"] == "say hi"

        # usage attributes recorded on the model spans
        model_attrs = [s.attributes for s in tracer.spans if s.kind == "model"]
        assert all("input_tokens" in a for a in model_attrs)

    def test_llm_failure_marks_spans_error(self) -> None:
        from byoa.llm.errors import RateLimitError

        tracer = Tracer(clock=lambda: 0.0)
        llm = FakeLLM([RateLimitError("429")])
        agent = AgentLoop(llm, make_registry(), system_prompt="", tracer=tracer)
        try:
            agent.run("will fail")
        except RateLimitError:
            pass
        statuses = {s.name: s.status for s in tracer.spans}
        assert statuses["agent-run"] == "error"
        assert any(s.kind == "model" and s.status == "error" for s in tracer.spans)

    def test_export_is_valid_json_with_all_spans(self) -> None:
        tracer = Tracer(clock=lambda: 0.0)
        llm = FakeLLM(["answer"])
        AgentLoop(llm, make_registry(), system_prompt="", tracer=tracer).run("x")
        payload = json.loads(tracer.export_json())
        assert len(payload["spans"]) == 2  # agent-run + model
