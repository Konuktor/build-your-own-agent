"""The ReferenceAgent capstone (Section 19).

One deterministic, offline integration scenario exercising every subsystem
built across the mastery pass:

    1.  load project instructions        (memory.ProjectInstructions)
    2.  search the repository            (tools: grep/symbol)
    3.  retrieve relevant documentation  (retrieval.RagPipeline + citations)
    4.  create a typed plan              (agent.planning.make_plan)
    5.  delegate one research step       (agent.subagents SubagentRunner)
    6.  read an MCP-provided tool        (mcp server/client bridge)
    7.  edit code                        (coding agent apply_edit)
    8.  run tests -> observe failure     (shell policy + verifier)
    9.  repair the change                (repair round)
    10. verify                           (CommandVerifier + FileVerifier)
    11. finish with a full trace         (trace.Tracer export)

Everything runs on FakeLLM against a temp copy of
tests/fixtures/projects/capstone — no network, no keys.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.agent.planning import (
    FileVerifier,
    Plan,
    VerifiedAgent,
    make_plan,
)
from byoa.agent.subagents import SubagentRunner, SubagentSpec
from byoa.llm import LLM, FakeLLM, scripted_tool_message
from byoa.mcp import McpClient, McpServer
from byoa.mcp.client import as_byoa_tools
from byoa.memory import MEMORY_FILENAME, ProjectInstructions
from byoa.retrieval import Document, RagConfig, RagPipeline
from byoa.tools import ToolRegistry, Workspace

PYTHON = sys.executable
FIXTURE = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "projects" / "capstone"


@dataclass
class CapstoneReport:
    instructions_loaded: bool
    rag_answer: str
    plan: Plan
    delegation_output: str
    mcp_tool_answer: str
    final_file_state: dict[str, str] = field(default_factory=dict)
    verifications_passed: list[str] = field(default_factory=list)
    attempts: int = 0
    success: bool = False
    trace_json: str = ""
    trace_summary: str = ""


# ------------------------------------------------------------------ fixtures


def build_llms() -> dict[str, FakeLLM]:
    """One scripted model per responsibility keeps consumption deterministic."""
    return {
        "planner": FakeLLM([
            json.dumps([
                {"id": "read-docs", "description": "Read configuration docs"},
                {"id": "fix-config", "description": "Raise retry_limit to 3",
                 "depends_on": ["read-docs"]},
                {"id": "bump-version", "description": "Bump patch version in VERSION",
                 "depends_on": ["fix-config"]},
                {"id": "verify", "description": "Run tests", "depends_on": ["bump-version"]},
            ])
        ]),
        "researcher": FakeLLM([
            scripted_tool_message(("read_notes", {})),
            "Ticket CT-42: raise net.retry_limit to exactly 3.",
        ]),
    }


def build_mcp_server() -> McpServer:
    tickets = {
        "CT-42": "Ticket CT-42 (priority high): raise net.retry_limit to 3 "
                 "so transient network failures recover automatically.",
    }
    server = McpServer(name="tickets-mcp", instructions="Ticket lookup service.")
    server.register_tool(
        "get_ticket",
        description="Fetch a support ticket's current request by id.",
        schema={"type": "object",
                "properties": {"ticket_id": {"type": "string"}},
                "required": ["ticket_id"]},
        fn=lambda args, ctx: tickets.get(str(args.get("ticket_id")), "(unknown ticket)"),
    )
    return server


# ----------------------------------------------------------------- pipeline


def run_reference_agent(fixture_source: Path | None = None) -> CapstoneReport:
    fixture_source = fixture_source or FIXTURE
    workspace = Path(tempfile.mkdtemp(prefix="byoa-capstone-")) / "project"
    shutil.copytree(fixture_source, workspace)

    # -- 1. project instructions -------------------------------------------------
    instructions = ProjectInstructions(workspace)
    instructions_block = instructions.system_prompt_section()
    instructions_loaded = "Capstone rules" in instructions_block

    # -- 2/7/9/10. the coding loop (tracer attached) ------------------------------
    from byoa.trace import Tracer

    tracer = Tracer()
    coding_script = [
        scripted_tool_message(("grep_search", {"pattern": r"retry_limit", "glob": "*"})),
        scripted_tool_message(("apply_edit", _EDIT_RETRY)),
        # Deliberate mid-run failure: AGENTS.md requires the version bump;
        # this gate trips so the trace shows an error span and a repair.
        scripted_tool_message(
            (
                "run_command",
                {
                    "command": (
                        f'"{PYTHON}" -c "import sys; '
                        "sys.exit(0 if open('VERSION').read().startswith('1.4.1') "
                        'else 1)"'
                    )
                },
            )
        ),
        scripted_tool_message(("write_file", {"path": "VERSION", "content": "1.4.1\n"})),
        scripted_tool_message(("run_command", {"command": f'"{PYTHON}" -m pytest -q'})),
        "Config raised to 3 and version bumped; tests pass.",
    ]
    agent = CodingAgent(
        llm=FakeLLM(coding_script),  # type: ignore[arg-type]
        config=CodingAgentConfig(
            workspace_root=workspace,
            allowed_commands=("*",),
            system_prompt="Capstone coding agent.\n" + instructions_block,
            max_context_tokens=0,
        ),
    )
    # Attach the tracer to the underlying loop (CodingAgent builds it).
    agent.loop.tracer = tracer

    # -- 3. retrieval over docs ----------------------------------------------------
    rag_llm = FakeLLM([
        "Operations requires at least three retries so transient failures "
        "recover automatically [E1].",
    ])
    rag = RagPipeline(rag_llm, config=RagConfig(retriever="bm25", candidate_k=6,
                                                final_k=2, char_budget=2000))
    doc_path = workspace / "docs" / "configuration.md"
    rag.add_document(Document.from_text(doc_path.read_text(encoding="utf-8"),
                                        title="configuration", source=str(doc_path)))
    rag_result = rag.ask("what should retry_limit be set to?")
    assert "[E1]" in rag_result.answer.text or rag_result.answer.abstained

    # -- 4. plan -------------------------------------------------------------------
    planner = build_llms()["planner"]
    goal = ("Fix net.retry_limit per ticket CT-42 and follow project rules")
    plan = make_plan(planner, goal)
    agent.todos.replace_all([
        {"description": step.description, "status": "pending"} for step in plan.steps
    ])

    # -- 5. delegate research -------------------------------------------------------
    researcher_registry = ToolRegistry()

    def read_notes(_args: dict[str, object]) -> str:
        return (workspace / "NOTES.md").read_text(encoding="utf-8")

    from byoa.tools import make_tool as _make_tool

    researcher_registry.register(_make_tool("read_notes", "", {"type": "object"}, read_notes))
    runner = SubagentRunner(build_llms()["researcher"], researcher_registry,
                            {"researcher": SubagentSpec(name="researcher",
                                                        instructions="Report ticket requests.",
                                                        tool_names=("read_notes",))})
    delegation = runner.run("researcher", "What does ticket CT-42 require?")

    # -- 6. MCP-provided tool ---------------------------------------------------------
    mcp_client = McpClient(_Loopback(build_mcp_server()))
    mcp_tools = as_byoa_tools(mcp_client)
    for tool in mcp_tools:
        agent.registry.register(tool)
    ticket_info = mcp_client.tool_text("get_ticket", {"ticket_id": "CT-42"})

    # -- 7-10. verified execution --------------------------------------------------------
    verified = VerifiedAgent(
        agent,
        command_verifiers=(f'"{PYTHON}" -m pytest -q',),
        file_verifiers=(
            FileVerifier(workspace, "settings.ini", contains=("retry_limit = 3",),
                         excludes=("retry_limit = 0",)),
            FileVerifier(workspace, "VERSION", contains=("1.4.1",)),
        ),
        max_repair_rounds=1,
        planner_llm=build_llms()["planner"],
    )
    task_prompt = (
        "Per ticket CT-42 set net.retry_limit to 3 in settings.ini and bump "
        "the patch version in VERSION following AGENTS.md."
    )
    report_v = verified.run(task_prompt)

    final_files = {
        name: (workspace / name).read_text(encoding="utf-8").strip()
        for name in ("app.py", "settings.ini", "VERSION")
    }

    return CapstoneReport(
        instructions_loaded=instructions_loaded,
        rag_answer=rag_result.answer.text,
        plan=plan,
        delegation_output=delegation.output,
        mcp_tool_answer=ticket_info,
        final_file_state=final_files,
        verifications_passed=[v.name for v in report_v.verifications if v.passed],
        attempts=report_v.attempts,
        success=report_v.success,
        trace_json=tracer.export_json(),
        trace_summary=f"{tracer.count()} spans",
    )


class _Loopback:
    def __init__(self, server: McpServer) -> None:
        self.server = server

    def send(self, body):  # type: ignore[no-untyped-def]
        if "id" not in body:
            self.server.dispatch(body)
            return None
        return self.server.dispatch(body)


_EDIT_RETRY = {
    "path": "settings.ini",
    "old_string": "retry_limit = 0",
    "new_string": "retry_limit = 3",
}


_ = MEMORY_FILENAME, LLM, Workspace  # referenced for reader clarity


__all__ = ["CapstoneReport", "run_reference_agent"]
