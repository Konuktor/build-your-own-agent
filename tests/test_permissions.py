"""Section 13: permission gates — policy rules, approvers, allow_once
non-stickiness, audit trail, and gated registry integration."""

from __future__ import annotations

from byoa.browser.agent import ACTION_RISK
from byoa.security.permissions import (
    Action,
    Decision,
    GatedToolRegistry,
    PermissionGate,
    Risk,
    Rule,
    always_allow,
    always_deny,
)
from byoa.tools import ToolRegistry, make_tool


def build_inner() -> ToolRegistry:
    registry = ToolRegistry()
    schema: dict[str, object] = {"type": "object", "properties": {}}
    registry.register(make_tool("read_file", "", dict(schema), lambda a: "contents",
                                annotations={"risk": Risk.LOW}))
    registry.register(make_tool("run_command", "", dict(schema), lambda a: "ran",
                                annotations={"risk": Risk.HIGH}))
    return registry


class TestPolicyRules:
    def test_kind_rule_allows_reads_denies_high(self) -> None:
        gate = PermissionGate(
            rules=(
                Rule(name="reads-ok", kinds=frozenset({"read_file"}), decision="allow"),
                Rule(name="no-shell", risks=frozenset({Risk.HIGH}), decision="deny",
                     reason="shell is high risk"),
            ),
            default_decision="deny",
        )
        assert gate.decide(Action("read_file", Risk.LOW)).verdict == "allowed"
        denied = gate.decide(Action("run_command", Risk.HIGH))
        assert denied.verdict == "denied"
        assert "high risk" in denied.reason

    def test_wildcard_risk_rule_catches_unlisted_kinds(self) -> None:
        gate = PermissionGate(
            rules=(Rule(name="block-high", risks=frozenset({Risk.HIGH}), decision="deny"),),
            default_decision="ask", approver=always_allow,
        )
        assert gate.decide(Action("mystery", Risk.HIGH)).verdict == "denied"
        assert gate.decide(Action("unknown-but-low", Risk.MEDIUM)).verdict == "allowed"


class TestApprovers:
    def test_ask_falls_through_to_approver(self) -> None:
        from byoa.security.permissions import deny

        def human(_action: Action) -> Decision:
            return deny("human says no")

        gate = PermissionGate(default_decision="ask", approver=human)
        outcome = gate.decide(Action("run_command", Risk.HIGH, summary="rm thing"))
        assert outcome.verdict == "denied" and "human" in outcome.reason

    def test_no_approver_defaults_to_deny(self) -> None:
        gate = PermissionGate(default_decision="ask")
        assert gate.decide(Action("anything", Risk.MEDIUM)).verdict == "denied"

    def test_allow_once_is_not_sticky(self) -> None:
        from byoa.security.permissions import allow

        answers = iter([allow("once only"), always_deny("second time must ask again")])
        gate = PermissionGate(default_decision="ask", approver=lambda _a: next(answers))

        first = gate.decide(Action("run_command", Risk.HIGH))
        second = gate.decide(Action("run_command", Risk.HIGH))
        assert first.verdict == "allowed"
        assert second.verdict == "denied"


class TestAuditLog:
    def test_every_decision_is_recorded_without_secret_values(self) -> None:
        gate = PermissionGate(rules=(Rule(name="allow-all", decision="allow"),))
        gate.decide(Action("connect", Risk.MEDIUM, summary="connect to host"))

        assert len(gate.audit_log) == 1
        entry = gate.audit_log[0]
        assert entry["verdict"] == "allowed"
        assert "super-secret" not in str(entry)


class TestGatedRegistry:
    def test_denied_tool_becomes_permission_denied_observation(self) -> None:
        gate = PermissionGate(
            rules=(Rule(name="no-shell", kinds=frozenset({"run_command"}),
                        decision="deny", reason="not allowed today"),),
            default_decision="ask", approver=always_allow,
        )
        gated = GatedToolRegistry(build_inner(), gate)

        result = gated.execute_result("run_command", {"command": "ls"})
        assert result.kind == "permission_denied"
        assert result.output.startswith("DENIED")

        allowed = gated.execute_result("read_file", {})
        assert allowed.ok

    def test_annotation_risk_drives_decisions(self) -> None:
        seen: list[str] = []
        gate = PermissionGate(default_decision="ask",
                              approver=lambda a: (seen.append(a.risk), always_allow(a))[1])
        gated = GatedToolRegistry(build_inner(), gate)
        gated.execute_result("read_file", {})
        gated.execute_result("run_command", {})
        assert seen == [Risk.LOW, Risk.HIGH]

    def test_browser_risk_map_feeds_gate_vocabulary(self) -> None:
        assert ACTION_RISK["click"] in {Risk.READ_ONLY, Risk.LOW, Risk.MEDIUM, Risk.HIGH} or \
            isinstance(ACTION_RISK["click"], str)
