"""CAPSTONE — the integrated ReferenceAgent scenario.

Thirteen observable steps across every subsystem; runs fully offline.
"""

from __future__ import annotations

import json

from byoa.capstone import run_reference_agent


def test_capstone_full_scenario() -> None:
    report = run_reference_agent()

    # 1. project instructions were read into the system prompt
    assert report.instructions_loaded

    # 2/3. retrieval answered from project docs with a valid citation
    assert "three retries" in report.rag_answer
    assert "[E1]" in report.rag_answer

    # 4. plan is typed data with dependencies
    order = [t.id for t in report.plan.execution_order()]
    assert order[0] == "read-docs"
    assert order[-1] == "verify"
    assert len(report.plan.steps) == 4

    # 5. delegated research step produced the ticket requirement
    assert "CT-42" in report.delegation_output
    assert "retry_limit to exactly 3" in report.delegation_output.replace("\n", " ")

    # 6. MCP-provided tool answered
    assert "CT-42" in report.mcp_tool_answer
    assert "retry_limit" in report.mcp_tool_answer or "raise net" in report.mcp_tool_answer

    # 7/9. code and config edits landed
    assert "retry_limit = 3" in report.final_file_state["settings.ini"]
    assert "retry_limit = 0" not in report.final_file_state["settings.ini"]

    # AGENTS.md rule honored: version bumped
    assert report.final_file_state["VERSION"].startswith("1.4.1")

    # 10. objective verification gates passed
    assert len(report.verifications_passed) >= 3
    assert any("command:" in name for name in report.verifications_passed)
    assert any("file:" in name for name in report.verifications_passed)

    # 11. success with bounded attempts
    assert report.success and report.attempts == 1


def test_capstone_trace_is_complete_and_exportable() -> None:
    report = run_reference_agent()
    payload = json.loads(report.trace_json)
    kinds = {span["kind"] for span in payload["spans"]}
    assert {"agent", "model", "tool"} <= kinds

    tool_names = [s["name"] for s in payload["spans"] if s["kind"] == "tool"]
    assert any("grep_search" in n for n in tool_names)
    assert any("apply_edit" in n for n in tool_names)
    assert sum("run_command" in n for n in tool_names) >= 2  # failing + passing

    statuses = [s["status"] for s in payload["spans"] if s["kind"] == "tool"]
    assert "error" in statuses, "the deliberate first failure must be visible"


def test_capstone_is_deterministic() -> None:
    a = run_reference_agent()
    b = run_reference_agent()
    assert a.final_file_state == b.final_file_state
    assert a.rag_answer == b.rag_answer
    assert a.success == b.success == True  # noqa: E712
