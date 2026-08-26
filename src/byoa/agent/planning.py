"""Chapter 05 flagship: explicit plans and verification gates.

The naive pattern::

    generate -> done

fails quietly. The stronger pattern implemented here is::

    understand -> plan -> execute -> inspect -> test -> verify -> finish

Plans are ordinary data (a readable list of steps), and verification is
*observable code* — commands that must exit 0, a workspace-diff check, or an
LLM self-check whose PASS/FAIL verdict is parsed mechanically — never a
hidden prompt trick.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from byoa.agent.coding import CodingAgent
from byoa.llm import LLM, Message
from byoa.tools import ShellPolicy, shell_tool
from byoa.tools.fs import IGNORED_DIRS

# ---------------------------------------------------------------- planning


@dataclass(frozen=True)
class PlanStep:
    description: str


@dataclass(frozen=True)
class PlanTask:
    """A plan node: data, not prose. Dependencies form a DAG."""

    id: str
    description: str
    depends_on: tuple[str, ...] = ()


@dataclass
class Plan:
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    tasks: list[PlanTask] = field(default_factory=list)

    def execution_order(self) -> list[PlanTask]:
        """Topological order; raises PlanParseError on unknown deps/cycles."""
        by_id = {t.id for t in self.tasks}
        for task in self.tasks:
            for dep in task.depends_on:
                if dep not in by_id:
                    raise PlanParseError(
                        f"task {task.id!r} depends on unknown task {dep!r}"
                    )
        ordered: list[PlanTask] = []
        done: set[str] = set()
        remaining = list(self.tasks)
        guard = 0
        while remaining:
            guard += 1
            if guard > len(self.tasks) + 1:
                raise PlanParseError("dependency cycle detected in plan")
            progressed = False
            for task in list(remaining):
                if all(dep in done for dep in task.depends_on):
                    ordered.append(task)
                    done.add(task.id)
                    remaining.remove(task)
                    progressed = True
            if not progressed and remaining:
                raise PlanParseError("dependency cycle detected in plan")
        return ordered

    def render(self) -> str:
        if self.tasks:
            lines = []
            for i, task in enumerate(self.execution_order(), start=1):
                deps = f" (after {', '.join(task.depends_on)})" if task.depends_on else ""
                lines.append(f"{i}. [{task.id}] {task.description}{deps}")
            return "\n".join(lines)
        lines = [f"{i}. {s.description}" for i, s in enumerate(self.steps, start=1)]
        return "\n".join(lines) if lines else "(empty plan)"


class PlanParseError(Exception):
    pass


def extract_json_array(text: str) -> str:
    """Pull the first JSON array out of an model reply, tolerating prose/fences."""
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    bare = re.search(r"\[[\s\S]*\]", text)
    if bare:
        return bare.group(0)
    raise PlanParseError("no JSON array found in planner output")


def parse_plan(goal: str, text: str) -> Plan:
    raw = json.loads(extract_json_array(text))
    if not isinstance(raw, list):
        raise PlanParseError("planner output is not a list")
    steps: list[PlanStep] = []
    tasks: list[PlanTask] = []
    for position, item in enumerate(raw, start=1):
        depends_on: tuple[str, ...] = ()
        task_id = f"t{position}"
        if isinstance(item, dict):
            description = str(item.get("description") or item.get("step") or "").strip()
            task_id = str(item.get("id") or task_id)
            deps = item.get("depends_on") or []
            depends_on = tuple(str(d) for d in deps)
        else:
            description = str(item).strip()
        if description:
            steps.append(PlanStep(description=description))
            tasks.append(PlanTask(id=task_id, description=description, depends_on=depends_on))
    if not steps:
        raise PlanParseError("plan has no usable steps")
    plan = Plan(goal=goal, steps=steps, tasks=tasks)
    plan.execution_order()  # validate DAG eagerly
    return plan


PLAN_PROMPT = """\
You are a software planning assistant. Decompose the goal into {max_steps} or \
fewer concrete steps for a coding agent working inside a repository. Each \
step must be one actionable instruction.

Reply with ONLY a JSON array of strings, e.g.:
["Read src/app.py", "Edit ...", "Run tests"]

Goal: {goal}
"""


def make_plan(llm: LLM, goal: str, *, max_steps: int = 8) -> Plan:
    prompt = PLAN_PROMPT.format(max_steps=max_steps, goal=goal)
    response = llm.complete([Message(role="user", content=prompt)], temperature=0.0)
    return parse_plan(goal, response.message.text())


# ------------------------------------------------------------- verification


@dataclass
class VerificationResult:
    name: str
    passed: bool
    detail: str


class Verifier(Protocol):
    name: str

    def verify(self) -> VerificationResult: ...


class CommandVerifier:
    """Passes iff a shell command exits 0. The classic 'tests must pass' gate."""

    def __init__(self, command: str, policy: ShellPolicy, cwd: Path | None = None) -> None:
        self.name = f"command:{command}"
        self.command = command
        self.policy = policy
        self.cwd = cwd

    def verify(self) -> VerificationResult:
        tool = shell_tool(self.policy, cwd=str(self.cwd) if self.cwd else None)
        output = str(tool.func({"command": self.command}))
        first_line = output.splitlines()[0] if output else ""
        passed = first_line.strip() == "exit_code=0"
        return VerificationResult(name=self.name, passed=passed, detail=output[:2000])


class SelfCheckVerifier:
    """Asks the model to judge evidence against a yes/no question.

    The final verdict line ('VERDICT: PASS' / 'VERDICT: FAIL') is parsed
    mechanically, so the gate is observable and testable.
    """

    def __init__(self, llm: LLM, question: str, evidence: str) -> None:
        self.name = f"self_check:{question[:40]}"
        self.llm = llm
        self.question = question
        self.evidence = evidence

    def verify(self) -> VerificationResult:
        prompt = (
            "Answer the verification question using ONLY the evidence.\n"
            "End your reply with exactly one line: VERDICT: PASS or VERDICT: FAIL\n\n"
            f"Question: {self.question}\n\nEvidence:\n{self.evidence[:6000]}"
        )
        reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()
        passed = "VERDICT: PASS" in reply.upper()
        return VerificationResult(
            name=self.name,
            passed=passed,
            detail=f"question: {self.question}\nreply tail: {reply[-800:]}",
        )


class DiffVerifier:
    """Passes iff at least one tracked workspace file changed."""

    def __init__(self, root: Path, snapshot: dict[str, bytes]) -> None:
        self.name = "workspace_changed"
        self.root = root
        self.snapshot = snapshot

    @classmethod
    def take(cls, root: Path) -> DiffVerifier:
        return cls(root=root.resolve(), snapshot=_snapshot(root.resolve()))

    def changed_files(self) -> list[str]:
        current = _snapshot(self.root)
        changed = [key for key, data in current.items() if self.snapshot.get(key) != data]
        removed = sorted(set(self.snapshot) - set(current))
        return changed + [f"(deleted) {name}" for name in removed]

    def verify(self) -> VerificationResult:
        names = self.changed_files()
        detail = "changed: " + ", ".join(names[:20]) if names else "no files changed"
        return VerificationResult(name=self.name, passed=bool(names), detail=detail)


def _snapshot(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        try:
            files[rel.as_posix()] = path.read_bytes()
        except OSError:
            continue
    return files


# ------------------------------------------------------- verified execution


@dataclass
class AttemptRecord:
    attempt: int
    failed_gates: list[str]
    output_tail: str


@dataclass
class VerifiedRunReport:
    goal: str
    plan: Plan
    attempts: int
    verifications: list[VerificationResult]
    success: bool
    final_output: str
    attempt_records: list[AttemptRecord] = field(default_factory=list)

    def render(self) -> str:
        lines = [f"Goal: {self.goal}", "", "Plan:", self.plan.render(), ""]
        for v in self.verifications:
            status = "PASS" if v.passed else "FAIL"
            lines.append(f"  [{status}] {v.name}")
            if not v.passed:
                lines.append(f"         {v.detail[:300]}")
        lines.append("")
        lines.append("SUCCESS" if self.success else "FAILED")
        return "\n".join(lines)


class VerifiedAgent:
    """Plan -> execute -> verify, with bounded repair rounds.

    Repair rounds feed *failed verification details* back into the loop —
    the same signal a human reviewer would give.
    """

    def __init__(
        self,
        agent: CodingAgent,
        *,
        command_verifiers: tuple[str, ...] = (),
        file_verifiers: tuple[FileVerifier, ...] = (),
        structured_verifiers: tuple[StructuredOutputVerifier, ...] = (),
        custom_verifiers: tuple[Verifier, ...] = (),
        self_check_questions: tuple[str, ...] = (),
        require_diff: bool = True,
        max_repair_rounds: int = 2,
        planner_llm: LLM | None = None,
    ) -> None:
        if not (command_verifiers or file_verifiers or structured_verifiers
                or custom_verifiers or require_diff):
            raise ValueError(
                "VerifiedAgent requires at least one OBJECTIVE verifier "
                "(command/file/structured/custom/diff). An LLM self-check alone "
                "is a claim, not verification."
            )
        self.agent = agent
        self.command_verifiers = command_verifiers
        self.file_verifiers = file_verifiers
        self.structured_verifiers = structured_verifiers
        self.custom_verifiers = custom_verifiers
        self.self_check_questions = self_check_questions
        self.require_diff = require_diff
        self.max_repair_rounds = max_repair_rounds
        self.planner_llm = planner_llm
        # Planning may use a dedicated (cheaper/deterministic) model instead of
        # the executor's model.
        self.planner_llm = planner_llm

    def run(self, task: str) -> VerifiedRunReport:
        llm = self.planner_llm or self.agent.llm
        try:
            plan = make_plan(llm, task)
        except PlanParseError:
            plan = Plan(goal=task, steps=[PlanStep(description=task)])

        self.agent.todos.replace_all(
            [{"description": s.description, "status": "pending"} for s in plan.steps]
        )

        before = DiffVerifier.take(self.agent.workspace.root)
        verifications: list[VerificationResult] = []
        attempt_records: list[AttemptRecord] = []
        attempts = 0
        success = False
        final_output = ""
        repair_note = ""

        for _round in range(1 + self.max_repair_rounds):
            attempts += 1
            prompt = task
            if repair_note:
                prompt = (
                    f"{task}\n\nA previous attempt failed verification:\n{repair_note}\n"
                    "Fix these problems now."
                )
            result = self.agent.loop.run(prompt)

            round_results = self._collect_verifications(before, evidence=result.output)
            verifications.extend(round_results)
            failed = [v for v in round_results if not v.passed]
            attempt_records.append(
                AttemptRecord(
                    attempt=attempts,
                    failed_gates=[v.name for v in failed],
                    output_tail=result.output[-400:],
                )
            )
            if not failed:
                success = True
                final_output = result.output
                break
            repair_note = "\n".join(f"- {v.name}: {v.detail[:400]}" for v in failed)
            final_output = result.output

        return VerifiedRunReport(
            goal=task,
            plan=plan,
            attempts=attempts,
            verifications=verifications,
            success=success,
            final_output=final_output,
            attempt_records=attempt_records,
        )

    def _collect_verifications(
        self, before: DiffVerifier, *, evidence: str
    ) -> list[VerificationResult]:
        results: list[VerificationResult] = []
        for command in self.command_verifiers:
            results.append(
                CommandVerifier(
                    command, self.agent.shell_policy, cwd=self.agent.workspace.root
                ).verify()
            )
        for file_gate in self.file_verifiers:
            results.append(file_gate.verify())
        for structured_gate in self.structured_verifiers:
            results.append(structured_gate.verify())
        for custom_gate in self.custom_verifiers:
            results.append(custom_gate.verify())
        if self.require_diff:
            results.append(before.verify())
        full_evidence = evidence + "\n" + self.agent.todos.render()
        for question in self.self_check_questions:
            results.append(SelfCheckVerifier(self.agent.llm, question, full_evidence).verify())
        return results


__all__ = [
    "CommandVerifier",
    "DiffVerifier",
    "Plan",
    "PlanParseError",
    "PlanStep",
    "SelfCheckVerifier",
    "VerificationResult",
    "Verifier",
    "VerifiedAgent",
    "VerifiedRunReport",
    "extract_json_array",
    "make_plan",
    "parse_plan",
]


TASK_STATUSES = ("pending", "running", "done", "failed", "blocked")


class FileVerifier:
    """Objective gate: a file must exist / contain / exclude given strings."""

    def __init__(
        self,
        root: Path,
        path: str,
        *,
        contains: tuple[str, ...] = (),
        excludes: tuple[str, ...] = (),
    ) -> None:
        self.name = f"file:{path}"
        self.root = root
        self.path = path
        self.contains = contains
        self.excludes = excludes

    def verify(self) -> VerificationResult:
        target = self.root / self.path
        if not target.is_file():
            return VerificationResult(self.name, False, f"{self.path} does not exist")
        text = target.read_text(encoding="utf-8", errors="replace")
        missing = [needle for needle in self.contains if needle not in text]
        forbidden = [needle for needle in self.excludes if needle in text]
        passed = not missing and not forbidden
        detail_parts = []
        if missing:
            detail_parts.append(f"missing: {missing}")
        if forbidden:
            detail_parts.append(f"forbidden content present: {forbidden}")
        return VerificationResult(
            self.name, passed, "; ".join(detail_parts) or "file satisfies constraints"
        )


class StructuredOutputVerifier:
    """Ask the model for JSON evidence; validate keys/types mechanically.

    Types use our validator vocabulary: string/number/boolean/array/object.
    """

    def __init__(
        self,
        llm: LLM,
        question: str,
        schema_types: dict[str, str],
        *,
        evidence: str = "",
    ) -> None:
        self.name = f"structured:{question[:36]}"
        self.llm = llm
        self.question = question
        self.schema_types = schema_types
        self.evidence = evidence

    def verify(self) -> VerificationResult:
        prompt = (
            "Answer as ONLY a JSON object with these keys and types:\n"
            f"{json.dumps(self.schema_types)}\nQuestion: {self.question}\n"
            + (f"\nEvidence:\n{self.evidence[:4000]}" if self.evidence else "")
        )
        reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()
        try:
            start, end = reply.index("{"), reply.rindex("}") + 1
            data = json.loads(reply[start:end])
        except (ValueError, json.JSONDecodeError) as exc:
            return VerificationResult(self.name, False, f"reply is not JSON object: {exc}")
        if not isinstance(data, dict):
            return VerificationResult(self.name, False, "reply is not an object")
        problems = []
        for key, expected in self.schema_types.items():
            if key not in data:
                problems.append(f"missing key {key!r}")
                continue
            actual = data[key]
            ok_type = {
                "string": lambda v: isinstance(v, str),
                "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
                "boolean": lambda v: isinstance(v, bool),
                "array": lambda v: isinstance(v, list),
                "object": lambda v: isinstance(v, dict),
            }.get(expected, lambda v: True)(actual)
            if not ok_type:
                problems.append(f"{key!r} should be {expected}")
        return VerificationResult(
            self.name, not problems, "; ".join(problems) or json.dumps(data)[:300]
        )


class CallbackVerifier:
    """Wrap any callable as a gate. Callable returns bool or VerificationResult."""

    def __init__(self, name: str, fn: Callable[[], VerificationResult | bool]) -> None:
        self.name = name
        self.fn = fn

    def verify(self) -> VerificationResult:
        outcome = self.fn()
        if isinstance(outcome, VerificationResult):
            return outcome
        return VerificationResult(self.name, bool(outcome), "")


# Extend VerifiedAgent below via subclassing to keep v0.1 API stable.
