"""Human-in-the-loop permissions: a generic approval mechanism.

Model:

    action (risk-classified) ──▶ Policy ──▶ decision
                                    │ no rule matched
                                    ▼
                                 Approver (human / CLI / test double)

- Decisions: ALLOW, DENY, ALLOW_ONCE (not sticky — the next identical action
  asks again).
- Policy rules are data: match by tool/action kind and/or risk level.
- Every check appends to an audit log (action metadata only — never secret
  values such as command strings that may embed credentials? commands ARE
  logged truncated; secrets never are because shell env is sanitized and
  .env reads are blocked at the workspace layer).

Browser actions reuse Chapter 09's risk classes via `risk_from_action`.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from byoa.tools import ToolRegistry, ToolResult

DecisionName = Literal["allow", "deny", "allow_once", "ask"]
RiskLevel = str  # "read_only" | "low" | "medium" | "high"


@dataclass(frozen=True)
class Risk:
    READ_ONLY = "read_only"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class Action:
    kind: str  # tool name or browser action verb
    risk: RiskLevel
    summary: str = ""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    verdict: Literal["allowed", "denied"]
    reason: str
    rule: str  # which policy rule / approver produced it


ALLOW = Decision("allowed", "", "explicit")
DENY = Decision("denied", "", "explicit")


def allow(reason: str = "") -> Decision:
    return Decision("allowed", reason, "explicit")


def deny(reason: str = "") -> Decision:
    return Decision("denied", reason, "explicit")


@dataclass(frozen=True)
class Rule:
    """A single policy rule; ``None`` fields act as wildcards."""

    name: str
    kinds: frozenset[str] | None = None
    risks: frozenset[str] | None = None
    decision: DecisionName = "deny"
    reason: str = ""

    def matches(self, action: Action) -> bool:
        if self.kinds is not None and action.kind not in self.kinds:
            return False
        if self.risks is not None and action.risk not in self.risks:
            return False
        return True


Approver = Callable[[Action], Decision]


def cli_approver(prompt_prefix: str = "approve") -> Approver:
    """Reference human approver reading stdin. For real usage, not CI."""

    def approve(action: Action) -> Decision:
        answer = input(
            f"{prompt_prefix} [{action.risk}] {action.kind}: {action.summary}? [y/N/a(llow once)] "
        )
        normalized = answer.strip().lower()
        if normalized == "y":
            return allow("human approved")
        if normalized == "a":
            return Decision("allowed", "human approved (once)", "allow_once")
        return deny("human declined")

    return approve


def always_allow(_action: Action) -> Decision:
    return allow("test double")


def always_deny(_action: Action) -> Decision:
    return deny("test double")


@dataclass
class PermissionGate:
    rules: tuple[Rule, ...] = ()
    default_decision: DecisionName = "ask"
    approver: Approver | None = None
    audit_log: list[dict[str, Any]] = field(default_factory=list)

    def decide(self, action: Action) -> Decision:
        decision = self._decide_inner(action)
        self.audit_log.append(
            {
                "time": time.time(),
                "kind": action.kind,
                "risk": action.risk,
                "verdict": decision.verdict,
                "rule": decision.rule,
                "summary": action.summary[:200],
            }
        )
        return decision

    def _decide_inner(self, action: Action) -> Decision:
        for rule in self.rules:
            if rule.matches(action):
                if rule.decision in {"allow", "deny"}:
                    verdict: Literal["allowed", "denied"] = (
                        "allowed" if rule.decision == "allow" else "denied"
                    )
                    return Decision(verdict, rule.reason or rule.name, rule.name)
                if rule.decision == "allow_once":
                    # Not sticky: treat as a one-shot approval recorded in the
                    # audit trail; the next identical action re-asks.
                    return Decision(
                        "allowed",
                        rule.reason or f"{rule.name} (one-shot)",
                        rule.name,
                    )
                break  # 'ask' falls through to approver
        if self.default_decision == "allow":
            return Decision("allowed", "default allow", "default")
        if self.default_decision == "deny":
            return Decision("denied", "default deny", "default")
        if self.approver is None:
            return Decision("denied", "no approver configured", "default")
        return self.approver(action)


class GatedToolRegistry(ToolRegistry):
    """Registry wrapper consulting a PermissionGate before every execution."""

    def __init__(self, inner: ToolRegistry, gate: PermissionGate,
                 *, risk_for: Callable[[str], RiskLevel] | None = None) -> None:
        super().__init__(max_parallel_workers=inner.max_parallel_workers)
        self._inner = inner
        self.gate = gate
        self._risk_for = risk_for or (lambda name: _risk_from_annotations(inner, name))

    def get(self, name: str) -> Any:
        return self._inner.get(name)

    def names(self) -> list[str]:
        return self._inner.names()

    def schemas(self) -> list[dict[str, Any]]:
        return self._inner.schemas()

    def execute_result(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        action = Action(kind=name,
                        risk=self._risk_for(name),
                        summary=_summarize(arguments),
                        params=dict(arguments))
        decision = self.gate.decide(action)
        if decision.verdict == "denied":
            return ToolResult(
                kind="permission_denied",
                output=f"DENIED by permission policy: {decision.reason}",
            )
        return self._inner.execute_result(name, arguments)


def _risk_from_annotations(registry: ToolRegistry, name: str) -> RiskLevel:
    try:
        annotations = registry.get(name).annotations
    except KeyError:
        return Risk.HIGH
    return annotations.get("risk", Risk.MEDIUM)


def _summarize(arguments: Mapping[str, Any]) -> str:
    parts = []
    for key, value in list(arguments.items())[:3]:
        rendered = str(value)
        parts.append(f"{key}={rendered[:40]}")
    return ", ".join(parts)


__all__ = [
    "Action",
    "Decision",
    "GatedToolRegistry",
    "PermissionGate",
    "Rule",
    "always_allow",
    "always_deny",
    "cli_approver",
]
