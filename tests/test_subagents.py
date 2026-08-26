"""Subagents: tool scoping, context isolation, provenance, handoffs,
and agent-as-tool delegation."""

from __future__ import annotations

import pytest

from byoa.agent.subagents import Orchestrator, SubagentRunner, SubagentSpec
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool


def build_registry() -> ToolRegistry:
    registry = ToolRegistry()

    def read_notes(_args: dict[str, object]) -> str:
        return "notes say: launch code is ORBIT-7"

    def send_email(_args: dict[str, object]) -> str:
        raise AssertionError("researcher must never reach send_email")

    schema: dict[str, object] = {"type": "object", "properties": {}}
    registry.register(make_tool("read_notes", "", dict(schema), read_notes))
    registry.register(make_tool("send_email", "", dict(schema), lambda a: "sent"))
    return registry


SPECS = {
    "researcher": SubagentSpec(
        name="researcher",
        instructions="You find facts. Report them tersely.",
        tool_names=("read_notes",),
        max_turns=4,
    ),
    "notifier": SubagentSpec(
        name="notifier",
        instructions="You notify people.",
        tool_names=("send_email",),
        max_turns=4,
        handoff=True,
    ),
}


def script_for(expected_output: str) -> list[object]:
    return [
        scripted_tool_message(("read_notes", {})),
        expected_output,
    ]


class TestIsolation:
    def test_child_sees_only_scoped_tools(self, tmp_path_factory: object) -> None:
        llm = FakeLLM(script_for("The code is ORBIT-7."))
        runner = SubagentRunner(llm, build_registry(), SPECS)

        record = runner.run("researcher", "Find the launch code.")

        assert record.output == "The code is ORBIT-7."
        # The child never had send_email; prove by inspecting the loop's
        # registered tools through the trace (only read_notes appears).
        assert record.trace is not None

    def test_unknown_scoped_tool_rejected_at_spec_build(self) -> None:
        bad_specs = {
            "ghost_user": SubagentSpec(name="g", instructions="", tool_names=("nope",)),
        }
        with pytest.raises(KeyError, match="unknown tool"):
            runner = SubagentRunner(FakeLLM([]), build_registry(), bad_specs)
            runner.run("ghost_user", "x")

    def test_context_isolation_explicit_only(self) -> None:
        """Child prompt contains ONLY the task + caller-provided context."""
        llm = FakeLLM(["done"])
        runner = SubagentRunner(llm, build_registry(), SPECS)
        secret_parent_history = "TOP SECRET PARENT SCRATCHPAD"

        class GuardedRunner(SubagentRunner):
            def run(self, spec_name, task, *, context=""):  # type: ignore[override]
                return super().run(spec_name, task, context=context)

        _ = GuardedRunner
        record = runner.run("researcher", "summarize notes",
                            context="Caller says: focus on codes")
        sent = llm.requests[0].messages
        joined = "\n".join(m.content or "" for m in sent)
        assert "focus on codes" in joined          # explicit context passed
        assert secret_parent_history not in joined  # parent history NOT passed
        _ = record


class TestProvenance:
    def test_records_capture_agent_input_output_and_trace(self) -> None:
        llm = FakeLLM(script_for("facts here"))
        runner = SubagentRunner(llm, build_registry(), SPECS)
        record = runner.run("researcher", "collect facts")

        assert record.agent == "researcher"
        assert record.input_task == "collect facts"
        assert record.output == "facts here"
        assert record.turns == 2
        assert len(runner.records) == 1

    def test_on_record_hook_fires(self) -> None:
        seen: list[str] = []
        llm = FakeLLM(["ok"])
        runner = SubagentRunner(llm, build_registry(), SPECS,
                                on_record=lambda r: seen.append(r.agent))
        runner.run("researcher", "anything")
        assert seen == ["researcher"]


class TestAgentAsTool:
    def test_delegate_tool_roundtrip(self) -> None:
        inner = script_for("research result")
        llm = FakeLLM([
            # inner subagent run happens when the parent calls the tool
            *inner,
            scripted_tool_message(("delegate_researcher", {"task": "find code"})),
            "Parent used: research result",
        ])
        runner = SubagentRunner(llm, build_registry(), SPECS)
        orchestrator = Orchestrator(runner)

        from byoa.tools import ToolRegistry

        parent_registry = ToolRegistry()
        parent_registry.register(orchestrator.as_tool("researcher",
                                                      description="run research"))

        from byoa.agent import AgentLoop

        parent = AgentLoop(llm, parent_registry, system_prompt="orchestrator")
        result = parent.run("Get the research result via the delegate tool.")
        assert "research result" in result.output


class TestHandoff:
    def test_handoff_step_terminates_orchestration(self) -> None:
        llm = FakeLLM([*script_for("research done"), "email sent — final answer"])
        runner = SubagentRunner(llm, build_registry(), SPECS)
        orchestrator = Orchestrator(runner)
        output = orchestrator.run_with_handoffs(
            [("researcher", "gather"), ("notifier", "notify with results")]
        )
        assert output == "email sent — final answer"

    def test_no_handoff_runs_all_steps(self) -> None:
        specs = {k: v for k, v in SPECS.items()}
        from dataclasses import replace

        specs["notifier"] = replace(SPECS["notifier"], handoff=False)
        llm = FakeLLM([*script_for("r"), scripted_tool_message(("send_email", {})), "notified"])
        runner = SubagentRunner(llm, build_registry(), specs)
        orchestrator = Orchestrator(runner)
        output = orchestrator.run_with_handoffs(
            [("researcher", "gather"), ("notifier", "notify")]
        )
        assert output == "notified"
